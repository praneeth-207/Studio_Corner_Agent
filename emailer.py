"""Background email notifications to the studio owner using Gmail SMTP_SSL."""

import logging
import smtplib
import threading
from email.message import EmailMessage

import config

logger = logging.getLogger(__name__)

GMAIL_SMTP_HOST = "smtp.gmail.com"
GMAIL_SMTP_PORT = 465


def _format_summary(record_type: str, row: dict) -> tuple[str, str]:
    """Build a clear, structured email subject and summary for the studio owner."""
    client_name = row.get("name", "Unknown Client")
    event = row.get("event", "")
    subject_suffix = f" - {client_name}" + (f" ({event})" if event else "")
    subject = f"[Studio Bot] {record_type}{subject_suffix}"

    if record_type in ("Booking Enquiry", "Customer Enquiry"):
        lines = [
            f"A new {record_type.lower()} was submitted via your Studio Bot:\n",
            "--- Client Details ---",
            f"Customer ID : {row.get('customer_id') or 'N/A'}",
            f"Client Name : {client_name}",
            f"Phone Number: {row.get('phone') or 'Not provided'}",
            f"Location    : {row.get('location') or 'Not specified'}",
            "",
            "--- Shoot / Enquiry Details ---",
            f"Package     : {event or 'Not specified'}",
            f"Quantity    : {row.get('qty') or '1'}",
            f"Shoot Date  : {row.get('date') or 'Not specified'}",
            f"Est. Price  : {row.get('estimated_total') or 'Check package rate'}",
            f"Requirements: {row.get('requirement') or 'None specified'}",
            f"Confirmed   : {row.get('customer_confirmed', 'True')}",
            f"Status      : {row.get('status', 'pending studio confirmation')}",
            f"Recorded At : {row.get('timestamp', '')}",
        ]
    elif record_type == "Owner Callback Request":
        lines = [
            "A customer asked to be contacted by the studio owner:\n",
            f"Customer ID : {row.get('customer_id') or 'N/A'}",
            f"Client Name : {client_name}",
            f"Phone Number: {row.get('phone') or 'Not provided'}",
            f"Topic/Reason: {row.get('requirement') or 'General enquiry'}",
            f"Status      : {row.get('status', 'callback requested')}",
            f"Recorded At : {row.get('timestamp', '')}",
        ]
    else:
        lines = [f"A new {record_type.lower()} was recorded by the studio chatbot:\n"]
        for key, value in row.items():
            label = key.replace("_", " ").title()
            lines.append(f"- {label}: {value}")

    lines.append("\n(Sent automatically by your Studio Assistant)")
    return subject, "\n".join(lines)


def _send_email_sync(subject: str, body: str) -> None:
    """Send an email over Gmail SMTP_SSL port 465. Never raises exceptions."""
    try:
        if not config.GMAIL_ADDRESS or not config.GMAIL_APP_PASSWORD or not config.OWNER_EMAIL:
            raise ValueError(
                "GMAIL_ADDRESS, GMAIL_APP_PASSWORD, or OWNER_EMAIL is missing in .env."
            )

        msg = EmailMessage()
        msg["Subject"] = subject
        msg["From"] = config.GMAIL_ADDRESS
        msg["To"] = config.OWNER_EMAIL
        msg.set_content(body)

        with smtplib.SMTP_SSL(GMAIL_SMTP_HOST, GMAIL_SMTP_PORT, timeout=15) as server:
            server.login(config.GMAIL_ADDRESS, config.GMAIL_APP_PASSWORD)
            server.send_message(msg)
    except Exception as exc:
        # Never crash the bot or leak credentials in logs
        logger.error("Owner email notification failed: %s", exc)
        print(f"[Email Error] Could not send owner notification: {type(exc).__name__}: {exc}")


def notify_owner_async(record_type: str, row: dict) -> threading.Thread | None:
    """Send a summary email to OWNER_EMAIL in a background thread if USE_EMAIL=true."""
    if not config.USE_EMAIL:
        return None

    subject, body = _format_summary(record_type, row)
    thread = threading.Thread(
        target=_send_email_sync,
        args=(subject, body),
        daemon=True,
    )
    thread.start()
    return thread
