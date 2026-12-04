"""Phase 3 test script: tests formula sanitization, CSV fallback, and Google Sheets sync."""

import time

import config
import storage
from tools import log_booking, log_customer_enquiry, log_feedback


def main() -> None:
    print("=== Phase 3: Config Check ===")
    missing = config.check_secrets()
    print(f"USE_SHEETS={config.USE_SHEETS}, missing={missing}")

    print("\n=== 1. Formula Injection Sanitization Check ===")
    samples = ["=SUM(A1:A2)", "+919876543210", "-100", "@cmd", "Normal comment"]
    for s in samples:
        print(f"  {s!r} -> {storage.sanitize_sheet_cell(s)!r}")

    tag = str(int(time.time()))[-4:]
    name = f"Sneha {tag}"

    print("\n=== 2. Save Booking, Customer Enquiry, Feedback ===")
    print(
        "Booking:",
        log_booking.invoke(
            {
                "name": name,
                "event": "birthday shoot",
                "qty": 1,
                "date": "2026-12-28",
                "location": "Vijayawada",
            }
        ),
    )
    print(
        "Customer Enquiry:",
        log_customer_enquiry.invoke(
            {
                "name": name,
                "phone": "9876543210",
                "event": "birthday shoot",
                "requirement": "=HYPERLINK(\"http://bad\") need candid coverage",
                "customer_confirmed": True,
            }
        ),
    )
    print(
        "Feedback:",
        log_feedback.invoke(
            {
                "name": name,
                "rating": 5,
                "comment": "@studio Great service and friendly team!",
            }
        ),
    )

    print("\n=== 3. Fallback Test (Simulated Sheets Failure) ===")
    orig_use_sheets = config.USE_SHEETS
    orig_sheet_name = config.GOOGLE_SHEET_NAME
    try:
        config.USE_SHEETS = True
        config.GOOGLE_SHEET_NAME = "__NonExistentSheetForFallbackTest__"
        res = storage.save_feedback(
            name=f"Fallback {tag}",
            rating=4,
            comment="Testing CSV fallback when Sheets fails",
        )
        print("Fallback result:", res)
    finally:
        config.USE_SHEETS = orig_use_sheets
        config.GOOGLE_SHEET_NAME = orig_sheet_name


if __name__ == "__main__":
    main()
