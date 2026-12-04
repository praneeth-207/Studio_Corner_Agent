"""Phase 1 test script: tests config, ChromaDB FAQ search, tools, Pydantic validation, and CSV duplicate checks (no AI)."""

import time
import config
from tools import (
    get_price,
    is_open,
    log_booking,
    log_customer_enquiry,
    log_feedback,
    search_studio_knowledge,
)


def main() -> None:
    print("=== Phase 1: Config Check ===")
    config.check_secrets()
    print(f"USE_SHEETS={config.USE_SHEETS}, USE_EMAIL={config.USE_EMAIL}")

    print("\n=== 1. Price & Hours Tools ===")
    print("get_price('wedding shoot', 1):", get_price.invoke({"package": "wedding shoot", "qty": 1}))
    print("get_price('drone shots', 2):", get_price.invoke({"package": "drone shots", "qty": 2}))
    print("get_price('unknown', 1):", get_price.invoke({"package": "unknown", "qty": 1}))
    print("is_open('Monday'):", is_open.invoke({"day": "Monday"}))
    print("is_open('sun'):", is_open.invoke({"day": "sun"}))

    print("\n=== 2. ChromaDB FAQ Search ===")
    print(
        "Delivery question:",
        search_studio_knowledge.invoke({"question": "How will I receive my photos?"}),
    )
    print(
        "Weather question:",
        search_studio_knowledge.invoke({"question": "What happens if it rains during outdoor shoot?"}),
    )

    # Use a unique tag so repeated runs still test both fresh save and 2-min duplicate block
    tag = str(int(time.time()))[-4:]
    customer_name = f"Aarav {tag}"

    print("\n=== 3. Validation Error Checks ===")
    print(
        "Invalid phone:",
        log_customer_enquiry.invoke(
            {
                "name": customer_name,
                "phone": "12345",
                "event": "wedding shoot",
                "requirement": "Full day coverage",
                "customer_confirmed": True,
            }
        ),
    )
    print(
        "Unconfirmed enquiry:",
        log_customer_enquiry.invoke(
            {
                "name": customer_name,
                "phone": "9876543210",
                "event": "wedding shoot",
                "requirement": "Full day coverage",
                "customer_confirmed": False,
            }
        ),
    )
    print(
        "Invalid rating (6):",
        log_feedback.invoke({"name": customer_name, "rating": 6, "comment": "Great!"}),
    )
    print(
        "Invalid package:",
        log_booking.invoke(
            {
                "name": customer_name,
                "event": "fashion shoot",
                "qty": 1,
                "date": "2026-12-25",
                "location": "Hyderabad",
            }
        ),
    )

    print("\n=== 4. Save + 2-Minute Duplicate Check ===")
    print(
        "Save booking #1:",
        log_booking.invoke(
            {
                "name": customer_name,
                "event": "pre-wedding shoot",
                "qty": 1,
                "date": "2026-12-25",
                "location": "Hyderabad",
            }
        ),
    )
    print(
        "Save booking #2 (duplicate):",
        log_booking.invoke(
            {
                "name": customer_name,
                "event": "pre-wedding shoot",
                "qty": 1,
                "date": "2026-12-25",
                "location": "Hyderabad",
            }
        ),
    )

    print(
        "Save enquiry #1:",
        log_customer_enquiry.invoke(
            {
                "name": customer_name,
                "phone": "+91 98765-43210",
                "event": "wedding shoot",
                "requirement": "2-day wedding photography and candid video",
                "customer_confirmed": True,
            }
        ),
    )
    print(
        "Save enquiry #2 (duplicate):",
        log_customer_enquiry.invoke(
            {
                "name": customer_name,
                "phone": "9876543210",
                "event": "wedding shoot",
                "requirement": "2-day wedding photography and candid video",
                "customer_confirmed": True,
            }
        ),
    )

    print(
        "Save feedback #1:",
        log_feedback.invoke(
            {
                "name": customer_name,
                "rating": 5,
                "comment": "Wonderful team and fast online gallery!",
            }
        ),
    )
    print(
        "Save feedback #2 (duplicate):",
        log_feedback.invoke(
            {
                "name": customer_name,
                "rating": 5,
                "comment": "Wonderful team and fast online gallery!",
            }
        ),
    )


if __name__ == "__main__":
    main()
