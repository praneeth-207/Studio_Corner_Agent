"""Async Telegram bot entry point using python-telegram-bot (v20+, polling)."""

import asyncio
import logging
import sys

from telegram import BotCommand, InlineKeyboardButton, InlineKeyboardMarkup, Update
from telegram.constants import ChatAction
from telegram.ext import (
    Application,
    CallbackQueryHandler,
    CommandHandler,
    ContextTypes,
    MessageHandler,
    filters,
)

import agent
import config
import emailer
import storage
from tools import get_owner_contact

# Configure logging; keep httpx at WARNING so bot token URLs are never logged
logging.basicConfig(
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
    level=logging.INFO,
)
logging.getLogger("httpx").setLevel(logging.WARNING)
logger = logging.getLogger(__name__)

MAX_MESSAGE_LENGTH = 500
_chat_locks: dict[str, asyncio.Lock] = {}


def _get_chat_lock(chat_id: str) -> asyncio.Lock:
    """Return a per-chat asyncio.Lock so rapid messages from one user never race."""
    lock = _chat_locks.get(chat_id)
    if lock is None:
        lock = asyncio.Lock()
        _chat_locks[chat_id] = lock
    return lock


def _packages_text() -> str:
    """Build the studio packages, pricing, and hours summary text."""
    lines = ["Our Studio Packages (INR):"]
    for name, price in config.PACKAGES.items():
        lines.append(f"- {name.title()}: Rs. {price:,}")
    lines.append("\nHours: Mon-Sat 10 AM - 7 PM | Sun 11 AM - 5 PM")
    lines.append(
        f"Advance notice: {config.MIN_NOTICE_DAYS} days | Delivery: {config.DELIVERY_METHOD}"
    )
    return "\n".join(lines)


def _contact_text() -> str:
    """Build the studio owner contact details text."""
    details = get_owner_contact.invoke({}).replace(" | ", "\n")
    return (
        "Studio Owner Contact Details:\n"
        f"{details}\n\n"
        "Want the owner to call you? Just send your name, 10-digit phone number, and topic."
    )


async def _keep_typing(
    context: ContextTypes.DEFAULT_TYPE,
    chat_id: int,
    stop_event: asyncio.Event,
) -> None:
    """Refresh Telegram's typing indicator every 4 seconds until the agent finishes."""
    while not stop_event.is_set():
        try:
            await context.bot.send_chat_action(
                chat_id=chat_id,
                action=ChatAction.TYPING,
            )
        except Exception:
            break
        try:
            await asyncio.wait_for(stop_event.wait(), timeout=4.0)
        except asyncio.TimeoutError:
            continue


async def _run_agent_turn(
    context: ContextTypes.DEFAULT_TYPE,
    numeric_chat_id: int,
    user_text: str,
) -> str:
    """Run one synchronous agent turn safely behind a per-chat lock with typing status."""
    chat_id = str(numeric_chat_id)
    async with _get_chat_lock(chat_id):
        stop_typing = asyncio.Event()
        typing_task = asyncio.create_task(
            _keep_typing(context, numeric_chat_id, stop_typing)
        )
        try:
            return await asyncio.to_thread(agent.chat, chat_id, user_text)
        finally:
            stop_typing.set()
            await typing_task


async def start_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Handle /start by welcoming the customer with quick-action inline buttons."""
    welcome_text = (
        "Welcome to our Photography & Videography Studio assistant!\n\n"
        "Here is what I can help you with (in English or Telugu):\n"
        "- Answer questions on packages, prices, studio hours, and policies\n"
        "- Take booking & customer enquiries (requires 7 days' notice)\n"
        "- Share studio owner contact details or arrange a callback\n"
        "- Collect your feedback and ratings (1-5)\n\n"
        "Choose an option below or send a message directly:"
    )
    keyboard = InlineKeyboardMarkup(
        [
            [
                InlineKeyboardButton("Packages & Prices", callback_data="menu_packages"),
                InlineKeyboardButton("Book a Shoot", callback_data="menu_book"),
            ],
            [
                InlineKeyboardButton("Contact Owner", callback_data="menu_contact"),
                InlineKeyboardButton("Leave Feedback", callback_data="menu_feedback"),
            ],
        ]
    )
    if update.message:
        await update.message.reply_text(welcome_text, reply_markup=keyboard)


async def help_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Handle /help by explaining how to book, enquire, and leave feedback."""
    help_text = (
        "How to use this bot:\n\n"
        "1. Ask Questions (FAQ):\n"
        "   Use /packages or ask about prices, hours, delivery, payment, or weather.\n\n"
        "2. Book or Enquire:\n"
        "   Tell me which shoot you want. I will collect your name, 10-digit phone, "
        "package, date, location, and requirements one by one, read them back for "
        "confirmation, and save your request as pending studio confirmation.\n\n"
        "3. Contact Owner:\n"
        "   Use /contact or ask to speak with the owner / request a callback.\n\n"
        "4. Leave Feedback & Reset:\n"
        "   Share your name, rating (1-5), and comment anytime. Use /reset to start fresh."
    )
    if update.message:
        await update.message.reply_text(help_text)


async def packages_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Handle /packages by listing all studio packages, prices, and hours instantly."""
    if update.message:
        await update.message.reply_text(_packages_text())


async def contact_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Handle /contact by sharing the studio owner's contact details immediately."""
    if update.message:
        await update.message.reply_text(_contact_text())


async def reset_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Handle /reset by clearing conversation memory for this chat."""
    if update.effective_chat:
        agent.reset_chat(str(update.effective_chat.id))
    if update.message:
        await update.message.reply_text(
            "Conversation reset! How can I help you today?"
        )


async def myid_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Handle /myid so the studio owner can easily find their numeric Telegram chat ID."""
    if update.message and update.effective_chat:
        await update.message.reply_text(
            f"Your Telegram chat ID is: {update.effective_chat.id}"
        )


async def button_callback(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Handle clicks on the /start quick-action inline buttons."""
    query = update.callback_query
    if not query or not update.effective_chat:
        return

    await query.answer()
    chat_id = update.effective_chat.id

    if query.data == "menu_packages":
        await context.bot.send_message(chat_id=chat_id, text=_packages_text())
    elif query.data == "menu_contact":
        await context.bot.send_message(chat_id=chat_id, text=_contact_text())
    elif query.data == "menu_book":
        reply = await _run_agent_turn(context, chat_id, "I want to book a shoot")
        await context.bot.send_message(chat_id=chat_id, text=reply)
    elif query.data == "menu_feedback":
        reply = await _run_agent_turn(context, chat_id, "I want to give feedback")
        await context.bot.send_message(chat_id=chat_id, text=reply)


async def handle_text_message(
    update: Update, context: ContextTypes.DEFAULT_TYPE
) -> None:
    """Route incoming text messages through the synchronous LangGraph agent."""
    if not update.message or not update.message.text or not update.effective_chat:
        return

    # Cut messages longer than 500 characters to protect token limits
    user_text = update.message.text[:MAX_MESSAGE_LENGTH].strip()
    if not user_text:
        return

    reply = await _run_agent_turn(context, update.effective_chat.id, user_text)
    await update.message.reply_text(reply)


async def error_handler(object_update: object, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Global error handler so one bad update never crashes the bot."""
    logger.error("Error while handling Telegram update: %s", context.error, exc_info=context.error)

    if isinstance(object_update, Update) and object_update.effective_message:
        try:
            await object_update.effective_message.reply_text(
                "Sorry, something went wrong processing your message. Please try again."
            )
        except Exception:
            pass


async def post_init(app: Application) -> None:
    """Register Telegram's command menu and optional owner Telegram alert hook."""
    await app.bot.set_my_commands(
        [
            BotCommand("start", "Welcome & main menu"),
            BotCommand("packages", "View packages & prices"),
            BotCommand("contact", "Studio owner contact details"),
            BotCommand("help", "How to use this bot"),
            BotCommand("reset", "Start a fresh conversation"),
        ]
    )

    if not config.OWNER_TELEGRAM_ID:
        return

    loop = asyncio.get_running_loop()
    owner_chat: int | str = (
        int(config.OWNER_TELEGRAM_ID)
        if config.OWNER_TELEGRAM_ID.lstrip("-").isdigit()
        else config.OWNER_TELEGRAM_ID
    )

    def _log_future_error(fut) -> None:
        exc = fut.exception()
        if exc is not None:
            logger.error("Owner Telegram alert failed: %s", exc)

    def _telegram_save_listener(record_type: str, row: dict) -> None:
        subject, body = emailer._format_summary(record_type, row)
        future = asyncio.run_coroutine_threadsafe(
            app.bot.send_message(chat_id=owner_chat, text=f"{subject}\n\n{body}"),
            loop,
        )
        future.add_done_callback(_log_future_error)

    storage.set_save_listener(_telegram_save_listener)


def main() -> None:
    """Validate secrets and start Telegram polling."""
    missing = config.check_secrets(require_groq=True, require_telegram=True)
    if "TELEGRAM_BOT_TOKEN" in missing or "GROQ_API_KEY" in missing:
        print("Cannot start Telegram bot until required .env secrets are set.")
        sys.exit(1)

    app = (
        Application.builder()
        .token(config.TELEGRAM_BOT_TOKEN)
        .post_init(post_init)
        .build()
    )

    app.add_handler(CommandHandler("start", start_command))
    app.add_handler(CommandHandler("help", help_command))
    app.add_handler(CommandHandler("packages", packages_command))
    app.add_handler(CommandHandler("contact", contact_command))
    app.add_handler(CommandHandler("reset", reset_command))
    app.add_handler(CommandHandler("myid", myid_command))
    app.add_handler(CallbackQueryHandler(button_callback))
    # Only handle plain text messages (ignores photos, stickers, voice, etc.)
    app.add_handler(
        MessageHandler(filters.TEXT & ~filters.COMMAND, handle_text_message)
    )
    app.add_error_handler(error_handler)

    print("Studio Telegram bot is running (polling)... Press Ctrl+C to stop.")
    app.run_polling()


if __name__ == "__main__":
    main()
