# Unified Audit Command Center

This is the main repository for the automated CentralReach and Ensora clinical audit system.

## Setup Instructions

### 1. Requirements
- Python `https://www.python.org/downloads/` Use the standalone Installer for Fastest
- Google Chrome installed on the host machine. `https://www.google.com/intl/en_uk/chrome/dr/download/`
- Service Account JSON file
- Valid credentials in `env.json` (see below).

### 2. Environment Configuration (`env.json`)
You must create a file named `env.json` in the root directory (`C:\pythonautomation\env.json`). This file is ignored by Git to protect your credentials.

Example `env.json`:
```json
{
    "CR_USER": "your_cr_email@example.com",
    "CR_PASS": "your_cr_password",
    "CR_CONTACT_ID": "1234567",
    "ENSORA_USER": "your_ensora_username",
    "ENSORA_PASS": "your_ensora_password",
    "SMTP_SERVER": "smtp-relay.gmail.com",
    "SMTP_PORT": 587,
    "EMAIL_AUTH_USER": "your_email@example.com",
    "EMAIL_SENDER": "compliance@yourdomain.com",
    "EMAIL_PASSWORD": "your_16_char_app_password",
    "REPORT_RECEIVERS": [
        "manager1@example.com",
        "manager2@example.com"
    ],
    "AI_API_KEY": "your_gemini_api_key",
    "GCP_PROJECT_ID": "your_gcp_project_id",
    "MODEL_ID": "gemini-3-flash-preview",
    "GOOGLE_CHAT_WEBHOOK": "your_google_chat_webhook_url",
    "DRIVE_FOLDER_ID": "your_google_drive_folder_id",
    "CAPSOLVER_KEY": "your_capsolver_api_key"
}
```

### 3. Running the Bot

To start the server, simply run the batch file:
```cmd
start_bot.bat
```

Or run it directly via Python:
```cmd
python audit_all_cpt_codes.py
```

### 4. Accessing the Dashboard

Once the script is running, it will automatically launch a secure Cloudflare tunnel. You can access the live command center from any browser using the permanent magic link:

**https://audit.ontargetnotes.com/?key=vtPWra43JcEEq49Mop3FGQEo75thHR**

### 5. Features
- **Daily Automated Audits (Logical Date Scheduling):** The bot automatically triggers a full system audit every day at **10:30 PM (22:30 EST)**. It uses "logical business days" where the day resets exactly at 10:30 PM. 
  - If you start the bot at 2:00 AM on March 14th, it knows it missed the 10:30 PM run from March 13th and will instantly run the "March 13th" audit.
  - If you start it at 11:00 PM on March 14th, it knows the March 14th audit should have run, and triggers that one.
  - The terminal window dynamically renames itself to the active logical date (e.g., `Audit Bot Server [2026-03-13]`), and safely self-restarts at the end of the night to keep memory fresh.
- **Auto-Retry Emails:** At the end of every audit, the bot verifies that all emails were sent successfully. If Google rate-limits the connection, it automatically enters an exponential backoff sequence (0m, 5m, 30m, 1h, 2h) until the backlog is cleared.
- **Manual Retry:** You can manually force a retry of today's failed emails by running `python retry_emails_today.py`.
- **Crash Recovery:** Features automatic context-switch recovery, Chrome sandbox protection, and strict SQLite timeouts to prevent deadlock under heavy concurrency (up to 100 simultaneous workers).
