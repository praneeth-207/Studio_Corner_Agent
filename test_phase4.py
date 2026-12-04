"""Phase 4 test script: tests background Gmail notifications and failure safety."""

import time

import config
import storage
from tools import log_booking, log_customer_enquiry, log_feedback


def main() -> None:
    print("=== Phase 4: Config Check ===")
    missing = config.check_secrets()
    print(f"USE_EMAIL={config.USE_EMAIL}, USE_SHEETS={config.USE_SHEETS}, missing={missing}")

    tag = str(int(time.time()))[-4:]
    name = f"Kiran {tag}"

    print("\n=== 1. Tool Saves (triggers background email if USE_EMAIL=true) ===")
    print(
        "Booking:",
        log_booking.invoke(
            {
                "name": name,
                "event": "corporate event",
                "qty": 1,
                "date": "2026-12-30",
                "location": "Hyderabad",
            }
        ),
    )
    print(
        "Customer Enquiry:",
        log_customer_enquiry.invoke(
            {
                "name": name,
                "phone": "9876543210",
                "event": "corporate event",
                "requirement": "Full-day conference photography and highlight video",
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
                "comment": "Punctual crew and great lighting!",
            }
        ),
    )

    # Give background daemon threads a moment to finish sending before script exits
    if config.USE_EMAIL:
        print("\nWaiting 5 seconds for background email threads to finish...")
        time.sleep(5)

    print("\n=== 2. Failure-Safety Test (bad email config must not crash) ===")
    orig_use_email = config.USE_EMAIL
    orig_password = config.GMAIL_APP_PASSWORD
    try:
        config.USE_EMAIL = True
        config.GMAIL_APP_PASSWORD = ""
        res = storage.save_feedback(
            name=f"EmailFailTest {tag}",
            rating=4,
            comment="Testing email failure does not crash save",
        )
        if res.get("email_thread"):
            res["email_thread"].join(timeout=5)
        print("Save succeeded despite email failure:", res["saved"])
    finally:
        config.USE_EMAIL = orig_use_email
        config.GMAIL_APP_PASSWORD = orig_password


if __name__ == "__main__":
    main()
