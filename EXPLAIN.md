# Code Explanation & Viva Guide (`EXPLAIN.md`)

This guide explains every file and function in plain words, followed by common viva questions and short answers.

---

## File-by-File & Function-by-Function Guide

### 1. `config.py` — Settings, Secrets & Sample Studio Data
- **Purpose**: Central place for environment variables, model settings, file paths, and studio sample data so you can update prices or FAQs without touching agent logic.
- **Key variables**:
  - Secrets & flags loaded from `.env`: `TELEGRAM_BOT_TOKEN`, `GROQ_API_KEY`, `GOOGLE_CREDENTIALS_FILE`, `GOOGLE_SHEET_NAME`, `GMAIL_ADDRESS`, `GMAIL_APP_PASSWORD`, `OWNER_EMAIL`, `USE_SHEETS`, `USE_EMAIL`.
  - Public studio contact info from `.env`: `STUDIO_OWNER_NAME`, `STUDIO_CONTACT_PHONE`, `STUDIO_CONTACT_EMAIL` (falls back to `OWNER_EMAIL`), `STUDIO_LOCATION`, plus optional `OWNER_TELEGRAM_ID` for direct Telegram alerts.
  - `LLM_MODEL = "openai/gpt-oss-120b"`, `LLM_TEMPERATURE = 0.2`, `MAX_HISTORY_MESSAGES = 6`.
  - `PACKAGES`, `STUDIO_HOURS`, `MIN_NOTICE_DAYS`, `DELIVERY_METHOD`, and `FAQ_CHUNKS`.
- **`check_secrets(require_groq=False, require_telegram=False)`**: Checks which required `.env` variables are missing (and checks that `GOOGLE_CREDENTIALS_FILE` exists on disk if `USE_SHEETS=true`), printing clear warnings without ever printing secret values.

### 2. `knowledge.py` — ChromaDB Vector FAQ Store
- **Purpose**: Stores and semantically searches studio FAQ policies (preparation tips, delivery, payment, weather, cancellation, hours).
- **`_get_collection()`**: Lazily opens a persistent ChromaDB database in `chroma_db/` and upserts `FAQ_CHUNKS` from `config.py` into the `studio_faq` collection.
- **`search_faq(question, n_results=2)`**: Queries ChromaDB with the customer's question and returns the top matching FAQ chunks as plain text.

### 3. `storage.py` — CSV Storage, Duplicate Guard & Google Sheets Sync
- **Purpose**: Saves bookings, customer enquiries, and feedback safely—always writing locally first and optionally syncing to Google Sheets and triggering an email.
- **`_now_str()`**: Formats the current date and time (`YYYY-MM-DD HH:MM:SS`).
- **`_generate_customer_id()`**: Creates a unique ID like `ST-A1B2C3D4` for each customer enquiry.
- **`sanitize_sheet_cell(value)`**: If a value begins with `=`, `+`, `-`, or `@`, prepends an apostrophe (`'`) so Google Sheets cannot execute it as a formula.
- **`_is_recent_duplicate(csv_path, new_data, compare_fields)`**: Scans the CSV for an identical entry from the same person saved within the last 120 seconds (2 minutes). Prevents duplicate rows on retries.
- **`_append_csv_row(csv_path, headers, row)`**: Appends a row to a CSV file, automatically writing the header row if the file is new.
- **`_append_to_google_sheet(worksheet_name, headers, row)`**: When `USE_SHEETS=true`, opens the Google Sheet via `gspread.service_account()`, creates missing worksheets (`Bookings`, `Customers`, `Feedback`) and missing headers automatically, sanitizes every cell, and appends the row. If Sheets fails, logs the error and returns `False` without crashing or losing the CSV row.
- **`set_save_listener(callback)` & `_notify_owner(record_type, row)`**: Triggers background Gmail notification (`emailer.notify_owner_async`) and any registered real-time listener (used by `bot.py` to alert `OWNER_TELEGRAM_ID`).
- **`save_booking(...)`**, **`save_customer_enquiry(...)`**, **`save_callback_request(...)`**, **`save_feedback(...)`**: Coordinate duplicate checking, estimated INR calculation (`_estimate_total`), local CSV writing, Google Sheets syncing, and owner notifications. When a booking includes a phone number, `save_booking` also updates `customers.csv` and the `Customers` tab without sending a duplicate email.

### 4. `emailer.py` — Background Gmail Notifications
- **Purpose**: Emails a summary to the studio owner whenever a new booking, enquiry, or feedback is saved.
- **`_format_summary(record_type, row)`**: Builds a short subject line and bulleted plain-text summary.
- **`_send_email_sync(subject, body)`**: Connects to `smtp.gmail.com` on port `465` using `smtplib.SMTP_SSL` and logs in with `GMAIL_ADDRESS` and `GMAIL_APP_PASSWORD`. Wraps everything in `try/except` so email errors never crash the bot.
- **`notify_owner_async(record_type, row)`**: Checks `USE_EMAIL`; if `true`, launches `_send_email_sync` in a background daemon `threading.Thread` so the customer gets an immediate reply.

### 5. `tools.py` — LangChain Tools & Pydantic Validation
- **Purpose**: Exposes safe Python functions that the AI agents can call, validating all inputs before saving.
- **Pydantic schemas**:
  - `BookingInput`: Validates non-empty name/location, `qty >= 1`, `event` in `config.PACKAGES`, optional 10-digit Indian `phone`, calendar date check (not in past and `>= 7` days' notice when parseable), and `customer_confirmed=True`.
  - `CustomerEnquiryInput`: Validates a 10-digit Indian mobile number (`[6-9]\d{9}`, accepting `+91`/`91`/`0` prefixes), valid package, non-empty requirement, optional `qty`/`date`/`location`, and `customer_confirmed=True`.
  - `CallbackInput`: Validates `name`, 10-digit Indian `phone`, `topic`, and `customer_confirmed=True`.
  - `FeedbackInput`: Validates non-empty name/comment and `1 <= rating <= 5`.
- **Helpers**: `_normalize_package()` checks package names case-insensitively; `_validate_indian_phone()` normalizes and validates 10-digit mobile numbers; `_validate_notice_date()` checks past dates and the 7-day notice rule; `_format_validation_error()` turns Pydantic errors into short, friendly messages instead of raising exceptions.
- **`@tool` functions**:
  - `get_price(package, qty=1)`: Calculates package total in INR.
  - `is_open(day)`: Returns opening hours for any weekday (supports short names like `mon`, `sun`).
  - `get_owner_contact()`: Returns the studio owner's name, phone/WhatsApp, email, location, and studio hours.
  - `search_studio_knowledge(question)`: Calls `knowledge.search_faq()`.
  - `log_booking(...)`, `log_customer_enquiry(...)`, `request_owner_callback(...)`, `log_feedback(...)`: Validate inputs with Pydantic and save via `storage.py`.

### 6. `agent.py` — LangGraph Workflow & Specialist Agents
- **Purpose**: Routes messages to the right specialist agent, maintains per-user conversation memory, and enforces prompt rules and retries.
- **Memory dictionaries**: `_chat_histories` (stores up to last 6 messages per `chat_id`) and `_last_intents` (remembers the last intent per `chat_id`).
- **`StudioState` & `IntentClassification`**: TypedDict state for the LangGraph `StateGraph` and Pydantic schema (`booking`, `feedback`, `faq`, `other`) for `llm.with_structured_output()`.
- **`_extract_text(message)`**: Safely extracts plain text from AI messages.
- **`_invoke_model_with_retry(callable_fn, max_retries=3, base_delay=2.0)`**: Retries transient model/rate-limit errors up to 3 times with short waits.
- **`_build_graph()` & `_get_graph()`**: Builds the `ChatGroq` client (`openai/gpt-oss-120b`, temperature `0.2`), attaches `ModelRetryMiddleware(max_retries=3)` to the three `create_agent` specialists (`faq_agent`, `booking_agent`, `feedback_agent`), and compiles the LangGraph `StateGraph`:
  - `classify_node`: Looks at the last 4 messages + `previous_intent` so short confirmations stay in the right flow.
  - `route_intent`: Conditional edge to `booking`, `feedback`, `faq`, or `other`.
  - `faq_node`, `booking_node`, `feedback_node`, `other_node`: Run the corresponding specialist or direct greeting reply.
- **`chat(chat_id, user_message)`**: Main entry point called by `test_agent.py` and `bot.py`. Loads the user's trimmed history (last 6 messages), runs the graph, and updates `_chat_histories` and `_last_intents`.
- **`get_last_intent(chat_id)` & `reset_chat(chat_id)`**: Inspect the latest classified intent or clear stored conversation memory for a user.

### 7. `bot.py` — Async Telegram Bot
- **Purpose**: Connects the synchronous LangGraph agent to Telegram using `python-telegram-bot` (v20+).
- **`start_command` (`/start`) & `button_callback`**: Welcomes the user with clickable `InlineKeyboardMarkup` quick-action buttons (**Packages & Prices**, **Book a Shoot**, **Contact Owner**, **Leave Feedback**).
- **`help_command` (`/help`)**, **`packages_command` (`/packages`)**, **`contact_command` (`/contact`)**, **`reset_command` (`/reset`)**, **`myid_command` (`/myid`)**: Usage guide, instant prices/hours, instant owner contact info, memory reset, and a helper to view your Telegram chat ID for `OWNER_TELEGRAM_ID`.
- **`post_init(app)`**: Registers the Telegram `/` menu (`set_my_commands`) and attaches a thread-safe `asyncio.run_coroutine_threadsafe` save listener when `OWNER_TELEGRAM_ID` is configured.
- **`_get_chat_lock`, `_keep_typing`, `_run_agent_turn`, `handle_text_message`**: Ignores non-text messages, cuts text at 500 characters (`MAX_MESSAGE_LENGTH`), serializes messages per `chat_id` using `asyncio.Lock`, refreshes `ChatAction.TYPING` every 4 seconds, and calls `agent.chat` inside `asyncio.to_thread()` so the async bot stays responsive.
- **`error_handler`**: Global error handler so a single failed update logs the issue and never crashes the bot.
- **`main()`**: Validates required secrets, builds the Telegram `Application`, registers handlers, and starts `run_polling()`.

### 8. Test & Config Files
- **`test_agent.py`**: Terminal chat loop for testing `customer_1` and `customer_2` side by side with separate memories.
- **`test_phase1.py`**, **`test_phase3.py`**, **`test_phase4.py`**: Targeted test scripts for Phase 1 tools/CSV, Phase 3 Google Sheets/sanitization, and Phase 4 Gmail background alerts.
- **`.env.example` & `.gitignore`**: Safe empty template and Git ignore rules for secrets, credentials JSON, `venv/`, CSVs, and `chroma_db/`.

---

## Likely Viva Questions & Short Answers

**Q1. Why did you use LangGraph instead of a single giant prompt with all tools?**  
Routing with LangGraph keeps each specialist's prompt and tool list small, which saves tokens on Groq's free tier (~8,000 TPM) and prevents the FAQ agent from accidentally calling booking/save tools.

**Q2. How do short replies like `"yes, confirm"` stay in the booking or feedback flow?**  
`classify_node` receives the last 4 messages plus `previous_intent` from `_last_intents[chat_id]`, and uses `llm.with_structured_output(IntentClassification)` to preserve the active flow unless the user changes topic.

**Q3. Why do you limit chat history to 6 messages and input length to 500 characters?**  
Groq's free tier has an ~8,000 tokens-per-minute limit. Capping history (`MAX_HISTORY_MESSAGES = 6`) and Telegram input (`MAX_MESSAGE_LENGTH = 500`) keeps token usage low and avoids rate-limit errors.

**Q4. Why use ChromaDB for only a few FAQ chunks?**  
ChromaDB enables semantic search—matching user questions by meaning rather than exact keywords (e.g., `"rain during outdoor shoot"` matches the weather policy chunk)—and scales easily if more FAQs are added to `config.py`.

**Q5. How do you prevent duplicate saves if the LLM or network retries?**  
Two layers: (1) `ModelRetryMiddleware` retries only failed model calls inside `create_agent`, never re-running a tool that already saved; (2) `storage.py` checks the CSV for an identical entry from the same person within 2 minutes and ignores duplicates.

**Q6. What happens if Google Sheets or Gmail fails during a customer booking?**  
`storage.py` always saves to the local CSV first. If Google Sheets fails, it logs the error and still confirms receipt to the customer. Emails run in a separate background thread (`daemon=True`) wrapped in `try/except`, so an email failure never blocks or crashes the bot.

**Q7. How do you protect Google Sheets against formula injection?**  
`sanitize_sheet_cell()` checks if any field starts with `=`, `+`, `-`, or `@` and prepends a leading apostrophe (`'`), and `gspread` appends with `value_input_option="RAW"`, so Google Sheets treats it strictly as plain text.

**Q8. Why is `asyncio.to_thread(agent.chat, ...)` needed in `bot.py`?**  
`python-telegram-bot` v20+ is asynchronous (`asyncio`), while LangChain/LangGraph/Groq calls in `agent.chat` are synchronous/blocking. Running `agent.chat` in a worker thread with `asyncio.to_thread` prevents freezing the bot for all other Telegram users.

**Q9. How does Pydantic validation help here?**  
Every save tool validates inputs (10-digit Indian phone numbers, rating 1–5, known package name, and `customer_confirmed=True`) and catches `ValidationError` to return a clear correction message back to the agent instead of crashing.

**Q10. How do you keep API keys and customer data safe?**  
All secrets live in `.env` and `credentials.json`, which are excluded in `.gitignore`. Secrets are never printed, and `bot.py` sets `httpx` logging to `WARNING` so the Telegram bot token URL never appears in logs.
