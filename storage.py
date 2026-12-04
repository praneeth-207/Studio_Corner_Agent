"""Local CSV storage and optional Google Sheets sync with duplicate protection."""

import csv
import logging
import os
import uuid
from datetime import datetime, timedelta

import gspread

import config
import emailer

logger = logging.getLogger(__name__)

# Column headers (new fields appended at the end to stay compatible with existing sheets)
BOOKING_HEADERS = [
    "timestamp",
    "name",
    "event",
    "qty",
    "date",
    "location",
    "status",
    "phone",
    "requirement",
    "estimated_total",
    "customer_id",
]
CUSTOMER_HEADERS = [
    "timestamp",
    "customer_id",
    "name",
    "phone",
    "event",
    "requirement",
    "customer_confirmed",
    "status",
    "qty",
    "date",
    "location",
    "estimated_total",
]
FEEDBACK_HEADERS = ["timestamp", "name", "rating", "comment"]

DUPLICATE_WINDOW_SECONDS = 120  # 2 minutes

_save_listener = None


def set_save_listener(callback) -> None:
    """Register an optional callback(record_type, row) called after each new save."""
    global _save_listener
    _save_listener = callback


def _notify_owner(record_type: str, row: dict):
    """Trigger background email and any registered real-time listener (e.g., Telegram)."""
    email_thread = emailer.notify_owner_async(record_type, row)
    if _save_listener is not None:
        try:
            _save_listener(record_type, row)
        except Exception as exc:
            logger.error("Save listener failed (%s): %s", record_type, exc)
    return email_thread


def _now_str() -> str:
    """Return the current local timestamp in a readable format."""
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def _generate_customer_id() -> str:
    """Generate a short unique customer ID like ST-A1B2C3D4."""
    return f"ST-{uuid.uuid4().hex[:8].upper()}"


def _estimate_total(event: str, qty: int) -> str:
    """Compute formatted INR estimate for a package and quantity."""
    unit_price = config.PACKAGES.get(event.strip().lower())
    if unit_price is None:
        return ""
    return f"Rs. {unit_price * qty:,}"


def sanitize_sheet_cell(value: object) -> str:
    """Prefix text starting with =, +, -, or @ with an apostrophe to prevent formula injection."""
    text = str(value) if value is not None else ""
    if text.lstrip().startswith(("=", "+", "-", "@")):
        return "'" + text
    return text


def _is_recent_duplicate(
    csv_path: str,
    new_data: dict,
    compare_fields: list[str],
) -> dict | None:
    """Return the existing row if an identical entry by the same person was saved
    within the last 2 minutes; otherwise return None.
    """
    if not os.path.exists(csv_path):
        return None

    cutoff = datetime.now() - timedelta(seconds=DUPLICATE_WINDOW_SECONDS)

    with open(csv_path, mode="r", newline="", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        for row in reader:
            ts_str = row.get("timestamp", "")
            try:
                row_time = datetime.strptime(ts_str, "%Y-%m-%d %H:%M:%S")
            except ValueError:
                continue

            if row_time < cutoff:
                continue

            matches = all(
                str(row.get(field, "")).strip().lower()
                == str(new_data.get(field, "")).strip().lower()
                for field in compare_fields
            )
            if matches:
                return row

    return None


def _append_csv_row(csv_path: str, headers: list[str], row: dict) -> None:
    """Append one row to a CSV file, upgrading headers safely if new columns were added."""
    file_exists = os.path.exists(csv_path) and os.path.getsize(csv_path) > 0
    if file_exists:
        with open(csv_path, mode="r", newline="", encoding="utf-8") as f:
            reader = csv.DictReader(f)
            existing_headers = reader.fieldnames or []
            existing_rows = list(reader) if existing_headers != headers else None

        if existing_rows is not None:
            with open(csv_path, mode="w", newline="", encoding="utf-8") as f:
                writer = csv.DictWriter(f, fieldnames=headers, extrasaction="ignore")
                writer.writeheader()
                for old_row in existing_rows:
                    writer.writerow(old_row)

    with open(csv_path, mode="a", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=headers, extrasaction="ignore")
        if not file_exists:
            writer.writeheader()
        writer.writerow(row)


def _append_to_google_sheet(
    worksheet_name: str,
    headers: list[str],
    row: dict,
) -> bool:
    """Append one sanitized row to Google Sheets if USE_SHEETS is enabled.

    Creates missing worksheets and expands/adds header rows automatically.
    Returns True if saved to Sheets, False otherwise (never raises).
    """
    if not config.USE_SHEETS:
        return False

    try:
        if not config.GOOGLE_CREDENTIALS_FILE or not config.GOOGLE_SHEET_NAME:
            raise ValueError(
                "GOOGLE_CREDENTIALS_FILE or GOOGLE_SHEET_NAME is missing in .env."
            )
        if not os.path.exists(config.GOOGLE_CREDENTIALS_FILE):
            raise FileNotFoundError(
                f"Credentials file not found: {config.GOOGLE_CREDENTIALS_FILE}"
            )

        client = gspread.service_account(filename=config.GOOGLE_CREDENTIALS_FILE)
        spreadsheet = client.open(config.GOOGLE_SHEET_NAME)

        try:
            worksheet = spreadsheet.worksheet(worksheet_name)
        except gspread.WorksheetNotFound:
            worksheet = spreadsheet.add_worksheet(
                title=worksheet_name,
                rows=100,
                cols=len(headers),
            )

        if worksheet.col_count < len(headers):
            worksheet.add_cols(len(headers) - worksheet.col_count)

        first_row = worksheet.row_values(1)
        if not first_row:
            worksheet.append_row(headers, value_input_option="RAW")
        elif len(first_row) < len(headers):
            worksheet.update(values=[headers], range_name="A1")

        safe_values = [sanitize_sheet_cell(row.get(col, "")) for col in headers]
        worksheet.append_row(safe_values, value_input_option="RAW")
        return True
    except Exception as exc:
        logger.error("Google Sheets save failed (%s): %s", worksheet_name, exc)
        print(f"[Sheets Error] Could not save to '{worksheet_name}': {exc}")
        return False


def save_booking(
    name: str,
    event: str,
    qty: int,
    date: str,
    location: str,
    phone: str = "",
    requirement: str = "",
    customer_confirmed: bool = True,
) -> dict:
    """Save a booking enquiry to bookings.csv, Google Sheets, and Customers if phone is given."""
    customer_id = _generate_customer_id()
    estimated_total = _estimate_total(event, qty)

    row = {
        "timestamp": _now_str(),
        "name": name.strip(),
        "event": event.strip(),
        "qty": str(qty),
        "date": date.strip(),
        "location": location.strip(),
        "status": "pending studio confirmation",
        "phone": phone.strip(),
        "requirement": requirement.strip(),
        "estimated_total": estimated_total,
        "customer_id": customer_id,
        "customer_confirmed": str(customer_confirmed),
    }
    compare_fields = ["name", "event", "qty", "date", "location"]

    existing = _is_recent_duplicate(config.BOOKINGS_CSV, row, compare_fields)
    if existing:
        return {
            "saved": False,
            "duplicate": True,
            "sheets_saved": False,
            "customer_id": existing.get("customer_id", ""),
            "row": existing,
            "message": "Duplicate booking ignored (already recorded within 2 minutes).",
        }

    _append_csv_row(config.BOOKINGS_CSV, BOOKING_HEADERS, row)
    sheets_saved = _append_to_google_sheet("Bookings", BOOKING_HEADERS, row)

    # Also store the client contact in Customers sheet/CSV (without sending a second email)
    if phone.strip():
        customer_row = {
            "timestamp": row["timestamp"],
            "customer_id": customer_id,
            "name": row["name"],
            "phone": row["phone"],
            "event": row["event"],
            "requirement": row["requirement"] or f"{row['date']} at {row['location']}",
            "customer_confirmed": str(customer_confirmed),
            "status": row["status"],
            "qty": row["qty"],
            "date": row["date"],
            "location": row["location"],
            "estimated_total": estimated_total,
        }
        if not _is_recent_duplicate(
            config.CUSTOMERS_CSV,
            customer_row,
            ["name", "phone", "event", "date"],
        ):
            _append_csv_row(config.CUSTOMERS_CSV, CUSTOMER_HEADERS, customer_row)
            _append_to_google_sheet("Customers", CUSTOMER_HEADERS, customer_row)

    email_thread = _notify_owner("Booking Enquiry", row)
    return {
        "saved": True,
        "duplicate": False,
        "sheets_saved": sheets_saved,
        "email_thread": email_thread,
        "customer_id": customer_id,
        "row": row,
        "message": "Booking saved.",
    }


def save_customer_enquiry(
    name: str,
    phone: str,
    event: str,
    requirement: str,
    customer_confirmed: bool,
    qty: int = 1,
    date: str = "",
    location: str = "",
) -> dict:
    """Save a customer enquiry to customers.csv and Google Sheets (Customers)."""
    estimated_total = _estimate_total(event, qty)
    row = {
        "timestamp": _now_str(),
        "customer_id": _generate_customer_id(),
        "name": name.strip(),
        "phone": phone.strip(),
        "event": event.strip(),
        "requirement": requirement.strip(),
        "customer_confirmed": str(customer_confirmed),
        "status": "pending studio confirmation",
        "qty": str(qty),
        "date": date.strip(),
        "location": location.strip(),
        "estimated_total": estimated_total,
    }
    compare_fields = ["name", "phone", "event", "requirement"]

    existing = _is_recent_duplicate(config.CUSTOMERS_CSV, row, compare_fields)
    if existing:
        return {
            "saved": False,
            "duplicate": True,
            "sheets_saved": False,
            "customer_id": existing.get("customer_id", ""),
            "row": existing,
            "message": "Duplicate customer enquiry ignored (already recorded within 2 minutes).",
        }

    _append_csv_row(config.CUSTOMERS_CSV, CUSTOMER_HEADERS, row)
    sheets_saved = _append_to_google_sheet("Customers", CUSTOMER_HEADERS, row)
    email_thread = _notify_owner("Customer Enquiry", row)
    return {
        "saved": True,
        "duplicate": False,
        "sheets_saved": sheets_saved,
        "email_thread": email_thread,
        "customer_id": row["customer_id"],
        "row": row,
        "message": "Customer enquiry saved.",
    }


def save_callback_request(
    name: str,
    phone: str,
    topic: str,
    customer_confirmed: bool,
) -> dict:
    """Save an owner callback request to customers.csv, Google Sheets, and email owner."""
    row = {
        "timestamp": _now_str(),
        "customer_id": _generate_customer_id(),
        "name": name.strip(),
        "phone": phone.strip(),
        "event": "owner callback",
        "requirement": topic.strip(),
        "customer_confirmed": str(customer_confirmed),
        "status": "callback requested",
        "qty": "",
        "date": "",
        "location": "",
        "estimated_total": "",
    }
    compare_fields = ["name", "phone", "event", "requirement"]

    existing = _is_recent_duplicate(config.CUSTOMERS_CSV, row, compare_fields)
    if existing:
        return {
            "saved": False,
            "duplicate": True,
            "sheets_saved": False,
            "customer_id": existing.get("customer_id", ""),
            "row": existing,
            "message": "Duplicate callback request ignored (already recorded within 2 minutes).",
        }

    _append_csv_row(config.CUSTOMERS_CSV, CUSTOMER_HEADERS, row)
    sheets_saved = _append_to_google_sheet("Customers", CUSTOMER_HEADERS, row)
    email_thread = _notify_owner("Owner Callback Request", row)
    return {
        "saved": True,
        "duplicate": False,
        "sheets_saved": sheets_saved,
        "email_thread": email_thread,
        "customer_id": row["customer_id"],
        "row": row,
        "message": "Callback request saved.",
    }


def save_feedback(name: str, rating: int, comment: str) -> dict:
    """Save customer feedback to feedback.csv and Google Sheets (Feedback)."""
    row = {
        "timestamp": _now_str(),
        "name": name.strip(),
        "rating": str(rating),
        "comment": comment.strip(),
    }
    compare_fields = ["name", "rating", "comment"]

    existing = _is_recent_duplicate(config.FEEDBACK_CSV, row, compare_fields)
    if existing:
        return {
            "saved": False,
            "duplicate": True,
            "sheets_saved": False,
            "row": existing,
            "message": "Duplicate feedback ignored (already recorded within 2 minutes).",
        }

    _append_csv_row(config.FEEDBACK_CSV, FEEDBACK_HEADERS, row)
    sheets_saved = _append_to_google_sheet("Feedback", FEEDBACK_HEADERS, row)
    email_thread = _notify_owner("Feedback", row)
    return {
        "saved": True,
        "duplicate": False,
        "sheets_saved": sheets_saved,
        "email_thread": email_thread,
        "row": row,
        "message": "Feedback saved.",
    }
