# Photography & Videography Studio Chatbot Agent

An AI-powered Telegram chatbot agent for a photography and videography studio in India. It answers customer questions in **English or Telugu**, handles booking and customer enquiries, collects feedback, stores every record in **local CSV files** and **Google Sheets**, and sends instant **email notifications** to the studio owner.

## What It Does

- **Intent Routing (LangGraph)**: Classifies each incoming message into `booking`, `feedback`, `faq`, or `other` using the last 4 messages plus the previous intent so short replies like `"yes, confirm"` stay in the same flow.
- **Specialist Agents (LangChain `create_agent`)**:
  - **FAQ Specialist**: Answers package prices (`get_price`), studio hours (`is_open`), owner contact info (`get_owner_contact`), and studio policies/tips (`search_studio_knowledge` via ChromaDB). Cannot save anything.
  - **Booking Specialist**: Collects complete booking/enquiry details one at a time (name, 10-digit phone, package, qty, date, location, requirements), reads everything back with estimated price for explicit confirmation, saves via `log_booking`, `log_customer_enquiry`, or `request_owner_callback`, and marks enquiries `"pending studio confirmation"`.
  - **Feedback Specialist**: Collects name, rating (1–5), and comment, confirms with the customer, and saves feedback (`log_feedback`).
- **Per-User Memory**: Keeps the last 6 messages per `chat_id` so conversations stay separate and within Groq's free-tier token-per-minute limits.
- **Reliable Storage & Notifications**:
  - Pydantic validates phone numbers, rating range (1–5), package names, and explicit confirmation before saving.
  - Saves locally to `bookings.csv`, `customers.csv`, and `feedback.csv` with a 2-minute duplicate check.
  - Syncs to Google Sheets (`Bookings`, `Customers`, `Feedback`) with formula-injection protection (`'` prefix on `=`, `+`, `-`, `@`).
  - Emails `OWNER_EMAIL` in a background thread via Gmail `SMTP_SSL` (port 465) without crashing or delaying the customer reply.

## Agent Architecture (LangGraph)

```mermaid
flowchart TD
    START([START]) --> classify["classify_node<br/>(Structured Output: last 4 msgs + previous intent)"]
    classify -->|booking| booking["booking_node<br/>(create_agent: FAQ + Price + Hours + Save Booking/Enquiry)"]
    classify -->|feedback| feedback["feedback_node<br/>(create_agent: Save Feedback)"]
    classify -->|faq| faq["faq_node<br/>(create_agent: FAQ + Price + Hours only)"]
    classify -->|other| other["other_node<br/>(Polite greeting / general reply)"]
    booking --> END([END])
    feedback --> END
    faq --> END
    other --> END
```

---

## Step-by-Step Setup for API Keys & Credentials

Never hardcode keys in Python files or commit `.env` or `credentials.json` to Git. Copy `.env.example` to `.env` and fill in your values.

### 1. Telegram Bot Token (`TELEGRAM_BOT_TOKEN`)
1. Open Telegram and search for **`@BotFather`** (verified blue checkmark).
2. Send `/newbot`.
3. Enter a display name for your bot (e.g., `Studio Assistant`) and a unique username ending in `bot` (e.g., `my_studio_helper_bot`).
4. `@BotFather` will reply with an HTTP API token. Copy it into `.env` as `TELEGRAM_BOT_TOKEN=...`.

### 2. Groq API Key (`GROQ_API_KEY`)
1. Sign in to [GroqCloud Console](https://console.groq.com/).
2. Go to **API Keys** in the left menu and click **Create API Key**.
3. Give it a name (e.g., `studio-bot`), copy the generated key, and paste it into `.env` as `GROQ_API_KEY=...`.

### 3. Google Cloud, Sheets & Drive APIs, Service Account, and Sheet Sharing (`GOOGLE_CREDENTIALS_FILE`, `GOOGLE_SHEET_NAME`)
1. Open [Google Cloud Console](https://console.cloud.google.com/) and create a new project (e.g., `Studio-Chatbot`).
2. Go to **APIs & Services -> Library**, search for **Google Sheets API**, and click **Enable**.
3. Go back to **Library**, search for **Google Drive API**, and click **Enable** (needed by `gspread` to open sheets by name).
4. Go to **IAM & Admin -> Service Accounts** and click **Create Service Account**.
   - Enter a name (e.g., `studio-sheets-bot`) and click **Create and Continue**, then **Done**.
5. Click the newly created service account, open the **Keys** tab, click **Add Key -> Create new key -> JSON**, and click **Create**.
6. Move the downloaded JSON file into your project folder (`c:\FILE\AGENT\`) and rename it to `credentials.json`.
7. Open `credentials.json` and copy the `"client_email"` value (e.g., `studio-sheets-bot@your-project.iam.gserviceaccount.com`).
8. Go to [Google Sheets](https://sheets.google.com), create a new blank spreadsheet (e.g., `Studio Chatbot Data`), click **Share**, paste the `client_email`, select **Editor**, and click **Share**.
9. In `.env`, set:
   ```env
   GOOGLE_CREDENTIALS_FILE=credentials.json
   GOOGLE_SHEET_NAME=Studio Chatbot Data
   USE_SHEETS=true
   ```

### 4. Gmail 2-Step Verification & App Password (`GMAIL_ADDRESS`, `GMAIL_APP_PASSWORD`, `OWNER_EMAIL`)
1. Open your Google Account security settings: [myaccount.google.com/security](https://myaccount.google.com/security).
2. Under **How you sign in to Google**, enable **2-Step Verification** if it is not already on.
3. Search for **App passwords** in your Google Account search bar (or visit [myaccount.google.com/apppasswords](https://myaccount.google.com/apppasswords)).
4. Enter an app name (e.g., `Studio Bot`) and click **Create**.
5. Google displays a 16-character password. Copy it (without spaces or as shown) into `.env`:
   ```env
   GMAIL_ADDRESS=your_sender_email@gmail.com
   GMAIL_APP_PASSWORD=your_16_char_app_password
   OWNER_EMAIL=owner_destination_email@gmail.com
   USE_EMAIL=true
   ```

### 5. Public Studio Owner Contact Details & Instant Telegram Alerts (Optional)
Add these optional fields in `.env` so customers asking *"How do I contact the owner?"* or tapping `/contact` receive real contact info immediately (`STUDIO_CONTACT_EMAIL` defaults to `OWNER_EMAIL` if left blank):
```env
STUDIO_OWNER_NAME=Studio Owner
STUDIO_CONTACT_PHONE=+91-9876543210
STUDIO_CONTACT_EMAIL=owner_destination_email@gmail.com
STUDIO_LOCATION=Hyderabad, India
OWNER_TELEGRAM_ID=
```
To enable instant Telegram alerts to the owner whenever a booking, enquiry, callback, or feedback is saved:
1. Run the bot (`bot.py`), message your bot on Telegram with `/myid`, and copy the numeric chat ID it replies with.
2. Paste that number into `.env` as `OWNER_TELEGRAM_ID=...` and restart `bot.py`.

---

## Creating & Activating the Virtual Environment (Windows PowerShell)

1. Open PowerShell in the project folder (`c:\FILE\AGENT`):
   ```powershell
   python -m venv venv
   ```
2. Activate the virtual environment:
   ```powershell
   .\venv\Scripts\Activate.ps1
   ```
   *(If PowerShell blocks script activation, run `Set-ExecutionPolicy -Scope CurrentUser RemoteSigned` once, or run `.\venv\Scripts\python.exe` directly.)*
3. Install dependencies:
   ```powershell
   pip install -r requirements.txt
   ```

---

## How to Run and Test

### 1. Optional Offline Tool & Storage Checks
```powershell
.\venv\Scripts\python.exe test_phase1.py
.\venv\Scripts\python.exe test_phase3.py
.\venv\Scripts\python.exe test_phase4.py
```

### 2. Test the Agent in Terminal (`test_agent.py`)
```powershell
.\venv\Scripts\python.exe test_agent.py
```
- Type `/1` or `/2` to switch between `customer_1` and `customer_2` (or prefix messages with `customer_1:` / `customer_2:`) to verify separate memory per user.
- Type `quit` to exit.

### 3. Run the Telegram Bot (`bot.py`)
```powershell
.\venv\Scripts\python.exe bot.py
```
- Open your bot in Telegram, send `/start`, `/help`, `/packages`, `/contact`, or `/reset`, and chat normally.
- Press `Ctrl+C` in PowerShell to stop polling.

---

## Example Conversations

**1. FAQ (English)**
> **Customer:** What is the price of a wedding shoot, and how do I get my photos?  
> **Bot:** A wedding shoot is Rs. 60,000. All edited photos are delivered digitally via a private online gallery link. Let me know if you want to enquire!

**2. Booking Enquiry (Step-by-Step + Confirmation)**
> **Customer:** I want to book a pre-wedding shoot.  
> **Bot:** Sure! Please note bookings need 7 days' notice. May I have your name?  
> **Customer:** Ananya  
> **Bot:** Thanks, Ananya. What is your 10-digit mobile number?  
> **Customer:** 9876543210  
> **Bot:** Great. What date and location are you looking for, and any specific requirements?  
> **Customer:** 25 Dec 2026 in Hyderabad, outdoor sunset shoot.  
> **Bot:** Please confirm these enquiry details: Name: Ananya, Phone: 9876543210, Package: pre-wedding shoot, Date/Location: 25 Dec 2026 in Hyderabad, Outdoor sunset shoot. Should I submit this?  
> **Customer:** Yes, confirm  
> **Bot:** Your enquiry (ID: ST-A1B2C3D4) is saved and is pending studio confirmation. The owner will contact you soon!

**3. Feedback**
> **Customer:** I want to leave feedback.  
> **Bot:** We'd love to hear it! Could you share your name?  
> **Customer:** Ravi  
> **Bot:** Thanks, Ravi! How would you rate us from 1 to 5?  
> **Customer:** 5, amazing candid photos!  
> **Bot:** Please confirm: Name: Ravi, Rating: 5/5, Comment: amazing candid photos. Shall I save this?  
> **Customer:** Yes  
> **Bot:** Thank you, Ravi! Your 5/5 feedback has been saved.

**4. Telugu Example**
> **Customer:** బర్త్‌డే షూట్ ధర ఎంత?  
> **Bot:** బర్త్‌డే షూట్ ప్యాకేజీ ధర ₹8,000. మరిన్ని వివరాలు కావాలంటే చెప్పండి!

---

## Privacy & Security Note

- **Customer Data**: Customer names, phone numbers, event requirements, and feedback are stored locally in CSV files (`bookings.csv`, `customers.csv`, `feedback.csv`) and in your private Google Sheet for studio follow-up only.
- **Secret Protection**: API tokens, Google service-account JSON keys, and Gmail App Passwords live only in `.env` and `credentials.json`, both excluded by `.gitignore`. `bot.py` also lowers `httpx` logging to `WARNING` so your Telegram bot token URL is never printed in console logs.
- **Spreadsheet Safety**: Every cell written to Google Sheets passes through `sanitize_sheet_cell()`, prefixing values starting with `=`, `+`, `-`, or `@` with `'` to block formula-injection attacks.
