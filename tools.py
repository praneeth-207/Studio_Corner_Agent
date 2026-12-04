"""LangChain tools with Pydantic validation for the studio chatbot."""

import re
from datetime import date as dt_date, datetime, timedelta

from dateutil import parser as date_parser
from langchain_core.tools import tool
from pydantic import BaseModel, Field, ValidationError, field_validator

import config
import knowledge
import storage

VALID_PACKAGES_TEXT = ", ".join(config.PACKAGES.keys())

DAY_ALIASES = {
    "mon": "monday",
    "tue": "tuesday",
    "tues": "tuesday",
    "wed": "wednesday",
    "thu": "thursday",
    "thur": "thursday",
    "thurs": "thursday",
    "fri": "friday",
    "sat": "saturday",
    "sun": "sunday",
}


def _normalize_package(value: str) -> str:
    """Validate and normalize a package name against config.PACKAGES."""
    pkg = value.strip().lower()
    if pkg not in config.PACKAGES:
        raise ValueError(
            f"Unknown package '{value}'. Available packages: {VALID_PACKAGES_TEXT}."
        )
    return pkg


def _validate_indian_phone(value: str) -> str:
    """Validate and normalize a 10-digit Indian mobile number."""
    digits = re.sub(r"[\s\-()]+", "", value.strip())
    if digits.startswith("+91"):
        digits = digits[3:]
    elif digits.startswith("91") and len(digits) == 12:
        digits = digits[2:]
    elif digits.startswith("0") and len(digits) == 11:
        digits = digits[1:]

    if not re.fullmatch(r"[6-9]\d{9}", digits):
        raise ValueError(
            "Must be a valid 10-digit Indian mobile number starting with 6-9."
        )
    return digits


def _validate_notice_date(value: str) -> str:
    """Check past dates and 7-day advance notice when a calendar date can be parsed."""
    cleaned = value.strip()
    if len(cleaned) < 3:
        raise ValueError("Must not be blank or too short.")

    parsed_dt = None
    try:
        # Handle ISO YYYY-MM-DD unambiguously before day-first Indian formats
        if re.fullmatch(r"\d{4}-\d{1,2}-\d{1,2}", cleaned):
            parsed_dt = datetime.strptime(cleaned, "%Y-%m-%d")
        else:
            parsed_dt = date_parser.parse(cleaned, dayfirst=True, fuzzy=False)
    except (ValueError, OverflowError):
        parsed_dt = None

    if parsed_dt is not None:
        chosen = parsed_dt.date()
        today = dt_date.today()
        if chosen < today:
            raise ValueError("Shoot date cannot be in the past.")
        min_date = today + timedelta(days=config.MIN_NOTICE_DAYS)
        if chosen < min_date:
            raise ValueError(
                f"Bookings require at least {config.MIN_NOTICE_DAYS} days' notice "
                f"(earliest standard date is {min_date.strftime('%Y-%m-%d')})."
            )
    return cleaned


def _format_validation_error(err: ValidationError) -> str:
    """Convert a Pydantic ValidationError into a short, helpful message."""
    messages = []
    for item in err.errors():
        field = ".".join(str(loc) for loc in item.get("loc", []))
        msg = item.get("msg", "Invalid value")
        if msg.startswith("Value error, "):
            msg = msg[len("Value error, ") :]
        messages.append(f"{field}: {msg}" if field else msg)
    return "Validation error - " + "; ".join(messages)


# ---------------------------------------------------------------------------
# Pydantic Input Schemas for Save Operations
# ---------------------------------------------------------------------------
class BookingInput(BaseModel):
    name: str = Field(..., min_length=2, description="Customer full name")
    event: str = Field(..., description="Package/event name from PACKAGES")
    qty: int = Field(..., ge=1, description="Quantity (must be 1 or more)")
    date: str = Field(..., min_length=3, description="Requested shoot/event date")
    location: str = Field(..., min_length=2, description="City or venue location")
    phone: str = Field(default="", description="10-digit Indian mobile number")
    requirement: str = Field(default="", description="Specific shoot notes or requirements")
    customer_confirmed: bool = Field(
        default=True, description="True only after explicit customer confirmation"
    )

    @field_validator("name", "location")
    @classmethod
    def must_not_be_blank(cls, value: str) -> str:
        cleaned = value.strip()
        if len(cleaned) < 2:
            raise ValueError("Must not be blank or too short.")
        return cleaned

    @field_validator("date")
    @classmethod
    def valid_date(cls, value: str) -> str:
        return _validate_notice_date(value)

    @field_validator("event")
    @classmethod
    def valid_package(cls, value: str) -> str:
        return _normalize_package(value)

    @field_validator("phone")
    @classmethod
    def valid_optional_phone(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            return ""
        return _validate_indian_phone(cleaned)

    @field_validator("requirement")
    @classmethod
    def clean_requirement(cls, value: str) -> str:
        return value.strip()

    @field_validator("customer_confirmed")
    @classmethod
    def must_be_confirmed(cls, value: bool) -> bool:
        if not value:
            raise ValueError(
                "Customer must explicitly confirm the details before saving."
            )
        return value


class CustomerEnquiryInput(BaseModel):
    name: str = Field(..., min_length=2, description="Customer full name")
    phone: str = Field(..., description="10-digit Indian mobile number")
    event: str = Field(..., description="Package/event name from PACKAGES")
    requirement: str = Field(..., min_length=2, description="Summary of requirements")
    customer_confirmed: bool = Field(
        ..., description="True only after customer explicitly confirms details"
    )
    qty: int = Field(default=1, ge=1, description="Quantity (1 or more)")
    date: str = Field(default="", description="Optional preferred shoot date")
    location: str = Field(default="", description="Optional city or venue location")

    @field_validator("name", "requirement")
    @classmethod
    def must_not_be_blank(cls, value: str) -> str:
        cleaned = value.strip()
        if len(cleaned) < 2:
            raise ValueError("Must not be blank or too short.")
        return cleaned

    @field_validator("phone")
    @classmethod
    def valid_indian_phone(cls, value: str) -> str:
        return _validate_indian_phone(value)

    @field_validator("event")
    @classmethod
    def valid_package(cls, value: str) -> str:
        return _normalize_package(value)

    @field_validator("date")
    @classmethod
    def valid_optional_date(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            return ""
        return _validate_notice_date(cleaned)

    @field_validator("location")
    @classmethod
    def clean_location(cls, value: str) -> str:
        return value.strip()

    @field_validator("customer_confirmed")
    @classmethod
    def must_be_confirmed(cls, value: bool) -> bool:
        if not value:
            raise ValueError(
                "Customer must explicitly confirm the details before saving."
            )
        return value


class CallbackInput(BaseModel):
    name: str = Field(..., min_length=2, description="Customer full name")
    phone: str = Field(..., description="10-digit Indian mobile number")
    topic: str = Field(..., min_length=2, description="Reason for contacting the owner")
    customer_confirmed: bool = Field(
        ..., description="True only after explicit customer confirmation"
    )

    @field_validator("name", "topic")
    @classmethod
    def must_not_be_blank(cls, value: str) -> str:
        cleaned = value.strip()
        if len(cleaned) < 2:
            raise ValueError("Must not be blank or too short.")
        return cleaned

    @field_validator("phone")
    @classmethod
    def valid_indian_phone(cls, value: str) -> str:
        return _validate_indian_phone(value)

    @field_validator("customer_confirmed")
    @classmethod
    def must_be_confirmed(cls, value: bool) -> bool:
        if not value:
            raise ValueError(
                "Customer must explicitly confirm the details before saving."
            )
        return value


class FeedbackInput(BaseModel):
    name: str = Field(..., min_length=2, description="Customer name")
    rating: int = Field(..., ge=1, le=5, description="Rating from 1 to 5")
    comment: str = Field(..., min_length=2, description="Feedback comment")

    @field_validator("name", "comment")
    @classmethod
    def must_not_be_blank(cls, value: str) -> str:
        cleaned = value.strip()
        if len(cleaned) < 2:
            raise ValueError("Must not be blank or too short.")
        return cleaned


# ---------------------------------------------------------------------------
# LangChain Tools
# ---------------------------------------------------------------------------
@tool
def get_price(package: str, qty: int = 1) -> str:
    """Get the studio price in Indian Rupees for a given package and quantity."""
    try:
        pkg = _normalize_package(package)
    except ValueError as exc:
        return str(exc)

    if qty < 1:
        return "Quantity must be at least 1."

    unit_price = config.PACKAGES[pkg]
    total = unit_price * qty
    return (
        f"Package: {pkg} | Price per unit: Rs. {unit_price:,} | "
        f"Quantity: {qty} | Total: Rs. {total:,}."
    )


@tool
def is_open(day: str) -> str:
    """Check studio opening hours for a given day of the week (e.g., Monday, Sunday)."""
    cleaned = day.strip().lower()
    normalized_day = DAY_ALIASES.get(cleaned, cleaned)

    if normalized_day not in config.STUDIO_HOURS:
        return (
            f"Unknown day '{day}'. Please pass a weekday name like Monday through Sunday."
        )

    hours = config.STUDIO_HOURS[normalized_day]
    return f"On {normalized_day.title()}, the studio is open from {hours}."


@tool
def get_owner_contact() -> str:
    """Get the studio owner's contact details (phone, email, location, and hours) for customers who want to reach the owner directly."""
    parts = [f"Contact: {config.STUDIO_OWNER_NAME}"]
    if config.STUDIO_CONTACT_PHONE:
        parts.append(f"Phone/WhatsApp: {config.STUDIO_CONTACT_PHONE}")
    if config.STUDIO_CONTACT_EMAIL:
        parts.append(f"Email: {config.STUDIO_CONTACT_EMAIL}")
    if config.STUDIO_LOCATION:
        parts.append(f"Location: {config.STUDIO_LOCATION}")
    parts.append("Hours: Mon-Sat 10 AM - 7 PM, Sun 11 AM - 5 PM")

    if not config.STUDIO_CONTACT_PHONE and not config.STUDIO_CONTACT_EMAIL:
        parts.append(
            "Direct phone/email is not configured yet; share your name and 10-digit phone number so I can request a callback."
        )
    return " | ".join(parts)


@tool
def search_studio_knowledge(question: str) -> str:
    """Search the studio FAQ knowledge base for policies, delivery, payment, weather, cancellation, and preparation tips."""
    return knowledge.search_faq(question)


@tool
def log_booking(
    name: str,
    event: str,
    qty: int,
    date: str,
    location: str,
    phone: str = "",
    requirement: str = "",
    customer_confirmed: bool = True,
) -> str:
    """Validate and save a complete studio booking enquiry (including phone and requirements) as pending studio confirmation."""
    try:
        data = BookingInput(
            name=name,
            event=event,
            qty=qty,
            date=date,
            location=location,
            phone=phone,
            requirement=requirement,
            customer_confirmed=customer_confirmed,
        )
    except ValidationError as err:
        return _format_validation_error(err)

    result = storage.save_booking(
        name=data.name,
        event=data.event,
        qty=data.qty,
        date=data.date,
        location=data.location,
        phone=data.phone,
        requirement=data.requirement,
        customer_confirmed=data.customer_confirmed,
    )
    if result["duplicate"]:
        return result["message"]

    cid = result.get("customer_id", "")
    est = result["row"].get("estimated_total", "")
    phone_note = f", phone {data.phone}" if data.phone else ""
    id_note = f" (ID: {cid})" if cid else ""
    est_note = f", est. {est}" if est else ""
    return (
        f"Booking enquiry saved{id_note} for {data.name}{phone_note} "
        f"({data.event} x{data.qty}{est_note} on {data.date} at {data.location}). "
        f"Status: pending studio confirmation."
    )


@tool
def log_customer_enquiry(
    name: str,
    phone: str,
    event: str,
    requirement: str,
    customer_confirmed: bool,
    qty: int = 1,
    date: str = "",
    location: str = "",
) -> str:
    """Validate and save a customer enquiry after explicit customer confirmation."""
    try:
        data = CustomerEnquiryInput(
            name=name,
            phone=phone,
            event=event,
            requirement=requirement,
            customer_confirmed=customer_confirmed,
            qty=qty,
            date=date,
            location=location,
        )
    except ValidationError as err:
        return _format_validation_error(err)

    result = storage.save_customer_enquiry(
        name=data.name,
        phone=data.phone,
        event=data.event,
        requirement=data.requirement,
        customer_confirmed=data.customer_confirmed,
        qty=data.qty,
        date=data.date,
        location=data.location,
    )
    if result["duplicate"]:
        return result["message"]

    return (
        f"Customer enquiry saved (ID: {result['customer_id']}) for {data.name} "
        f"({data.event}). Status: pending studio confirmation."
    )


@tool
def request_owner_callback(
    name: str,
    phone: str,
    topic: str,
    customer_confirmed: bool,
) -> str:
    """Save a callback request so the studio owner gets the customer's name, 10-digit phone, and topic immediately."""
    try:
        data = CallbackInput(
            name=name,
            phone=phone,
            topic=topic,
            customer_confirmed=customer_confirmed,
        )
    except ValidationError as err:
        return _format_validation_error(err)

    result = storage.save_callback_request(
        name=data.name,
        phone=data.phone,
        topic=data.topic,
        customer_confirmed=data.customer_confirmed,
    )
    if result["duplicate"]:
        return result["message"]

    return (
        f"Callback request saved (ID: {result['customer_id']}) for {data.name} "
        f"(phone: {data.phone}). The owner has been notified."
    )


@tool
def log_feedback(name: str, rating: int, comment: str) -> str:
    """Validate and save customer feedback with a rating from 1 to 5."""
    try:
        data = FeedbackInput(name=name, rating=rating, comment=comment)
    except ValidationError as err:
        return _format_validation_error(err)

    result = storage.save_feedback(
        name=data.name,
        rating=data.rating,
        comment=data.comment,
    )
    if result["duplicate"]:
        return result["message"]

    return f"Feedback saved for {data.name} (Rating: {data.rating}/5). Thank you!"
