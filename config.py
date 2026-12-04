"""Configuration, environment validation, and sample studio data."""

import os
from dotenv import load_dotenv

# Load variables from .env in the project folder (does not override existing OS env vars)
load_dotenv()

# ---------------------------------------------------------------------------
# Secrets & Feature Flags (loaded from .env, never hardcoded or printed)
# ---------------------------------------------------------------------------
TELEGRAM_BOT_TOKEN = os.getenv("TELEGRAM_BOT_TOKEN", "").strip()
GROQ_API_KEY = os.getenv("GROQ_API_KEY", "").strip()

GOOGLE_CREDENTIALS_FILE = os.getenv("GOOGLE_CREDENTIALS_FILE", "").strip()
GOOGLE_SHEET_NAME = os.getenv("GOOGLE_SHEET_NAME", "").strip()

GMAIL_ADDRESS = os.getenv("GMAIL_ADDRESS", "").strip()
GMAIL_APP_PASSWORD = os.getenv("GMAIL_APP_PASSWORD", "").strip()
OWNER_EMAIL = os.getenv("OWNER_EMAIL", "").strip()

# Public Studio Contact Info shared with customers when they ask for the owner
STUDIO_OWNER_NAME = os.getenv("STUDIO_OWNER_NAME", "").strip() or "Studio Owner"
STUDIO_CONTACT_PHONE = os.getenv("STUDIO_CONTACT_PHONE", "").strip()
STUDIO_CONTACT_EMAIL = (
    os.getenv("STUDIO_CONTACT_EMAIL", "").strip() or OWNER_EMAIL
)
STUDIO_LOCATION = os.getenv("STUDIO_LOCATION", "").strip() or "India"
OWNER_TELEGRAM_ID = os.getenv("OWNER_TELEGRAM_ID", "").strip()

USE_SHEETS = os.getenv("USE_SHEETS", "false").strip().lower() == "true"
USE_EMAIL = os.getenv("USE_EMAIL", "false").strip().lower() == "true"

# ---------------------------------------------------------------------------
# LLM & Conversation Settings
# ---------------------------------------------------------------------------
LLM_MODEL = "openai/gpt-oss-120b"
LLM_TEMPERATURE = 0.2
MAX_HISTORY_MESSAGES = 6  # Keep chat history short for Groq free-tier TPM limits

# ---------------------------------------------------------------------------
# Local Storage Paths
# ---------------------------------------------------------------------------
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
BOOKINGS_CSV = os.path.join(BASE_DIR, "bookings.csv")
CUSTOMERS_CSV = os.path.join(BASE_DIR, "customers.csv")
FEEDBACK_CSV = os.path.join(BASE_DIR, "feedback.csv")

# ---------------------------------------------------------------------------
# Sample Studio Data (easy to edit)
# ---------------------------------------------------------------------------
STUDIO_DESCRIPTION = "a photography and videography studio in India"

# Packages and base prices in Indian Rupees (INR)
PACKAGES = {
    "wedding shoot": 60000,
    "pre-wedding shoot": 25000,
    "birthday shoot": 8000,
    "baby shoot": 6000,
    "corporate event": 15000,
    "product shoot": 5000,
    "drone shots": 4000,
}

MIN_NOTICE_DAYS = 7
DELIVERY_METHOD = "online gallery"

STUDIO_HOURS = {
    "monday": "10:00 AM to 7:00 PM",
    "tuesday": "10:00 AM to 7:00 PM",
    "wednesday": "10:00 AM to 7:00 PM",
    "thursday": "10:00 AM to 7:00 PM",
    "friday": "10:00 AM to 7:00 PM",
    "saturday": "10:00 AM to 7:00 PM",
    "sunday": "11:00 AM to 5:00 PM",
}

# Short FAQ chunks indexed into ChromaDB for semantic search
FAQ_CHUNKS = {
    "preparation_tips": (
        "Preparation tips: Wear comfortable, well-ironed outfits in matching or "
        "complementary colours. Arrive 15 minutes early, stay hydrated, and let "
        "us know any must-have shots before the session starts."
    ),
    "delivery": (
        "Delivery policy: All edited photos are delivered digitally through a "
        "private online gallery link. Exact delivery timelines depend on the "
        "shoot size and will be confirmed by the studio owner."
    ),
    "payment": (
        "Payment policy: Package prices are listed in Indian Rupees. Advance "
        "booking amount and payment mode details are shared by the studio owner "
        "once your enquiry is reviewed and availability is confirmed."
    ),
    "weather": (
        "Weather policy: For outdoor shoots such as pre-wedding or drone sessions, "
        "if rain or bad weather affects the shoot, we can discuss rescheduling "
        "to another suitable date with the studio owner."
    ),
    "cancellation": (
        "Cancellation policy: Bookings require at least 7 days' notice. For "
        "cancellations or date changes, please inform us as early as possible so "
        "the studio owner can confirm available options."
    ),
    "hours_and_booking": (
        "Studio hours and booking notice: We are open Monday to Saturday from "
        "10:00 AM to 7:00 PM, and Sunday from 11:00 AM to 5:00 PM. Bookings need "
        "at least 7 days' notice and remain pending studio confirmation."
    ),
}


def check_secrets(require_groq: bool = False, require_telegram: bool = False) -> list[str]:
    """Check that all needed secrets are present in .env without printing values.

    Returns a list of missing or invalid configuration variable names.
    """
    missing = []

    if require_telegram and not TELEGRAM_BOT_TOKEN:
        missing.append("TELEGRAM_BOT_TOKEN")

    if require_groq and not GROQ_API_KEY:
        missing.append("GROQ_API_KEY")

    if USE_SHEETS:
        if not GOOGLE_CREDENTIALS_FILE:
            missing.append("GOOGLE_CREDENTIALS_FILE")
        elif not os.path.exists(GOOGLE_CREDENTIALS_FILE):
            print(
                f"[Config Error] GOOGLE_CREDENTIALS_FILE path not found: "
                f"{GOOGLE_CREDENTIALS_FILE}"
            )
            missing.append("GOOGLE_CREDENTIALS_FILE (file missing)")
        if not GOOGLE_SHEET_NAME:
            missing.append("GOOGLE_SHEET_NAME")

    if USE_EMAIL:
        if not GMAIL_ADDRESS:
            missing.append("GMAIL_ADDRESS")
        if not GMAIL_APP_PASSWORD:
            missing.append("GMAIL_APP_PASSWORD")
        if not OWNER_EMAIL:
            missing.append("OWNER_EMAIL")

    if missing:
        print(
            "[Config Warning] Missing required .env setting(s): "
            + ", ".join(missing)
        )
    return missing
