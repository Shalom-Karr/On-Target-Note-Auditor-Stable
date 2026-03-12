# OTA Unified Audit Bot (CentralReach)

This repository contains the core automation suite for performing clinical documentation and billing audits across CentralReach (Ensora) using Selenium and Google Gemini AI. The application features a robust multi-processing architecture designed to run continuously on a Windows VPS, complete with automatic crash recovery, rate-limiting handlers, and a Flask-based local dashboard.

## 🚀 Core Features

- **Multi-Phased Auditing:**
  - **Phase 1 (RBT):** Downloads RBT timesheets, scans for overlapping compliance failures, filters by scholarship/educational, and utilizes multiple concurrent Chrome workers to verify notes and signatures via AI.
  - **Phase 2 (BCBA):** Automatically harvests billable BCBA sessions directly from CentralReach grids and verifies protocol modifications and parent training documentation.
  - **Phase 3 (Scheduling):** Identifies unconverted sessions in the scheduling module.
- **AI Integration:** Uses Google Gemini (Vision & Text) to contextually analyze clinical notes, flag inappropriate content, verify diagnoses, and check handwritten signatures.
- **High Concurrency & Stability:** 
  - Dynamic RAM-aware worker spawning (up to 30 workers per location).
  - Serialized browser initialization (Slot System) using Multiprocessing Locks to prevent CPU thundering herds.
  - SQLite-backed checkpointing to allow seamless resume-after-crash without duplicating work.
- **Automated Notifications:** Sends real-time Google Chat cards and detailed provider emails (via SMTP) for high-risk or missing documentation. Generates and uploads final formatted Excel reports to Google Drive.
- **Self-Healing:** Built-in watchdog (`audit_watchdog.py`) monitors for 15-minute stalls, orphaned browsers, and memory leaks. Automatically recycles corrupted Chrome instances and gracefully resumes operations.
- **CAPTCHA Bypass:** Uses CapSolver via a local unpacked Chrome extension to automatically solve ReCaptcha/hCaptcha challenges during CentralReach login.

## 📁 Architecture & File Structure

### Core Application
- **`audit_all_cpt_codes.py`**: The monolithic core application. Contains the Flask web server, the `UnifiedAuditController`, the Selenium browser initialization routines, the multiprocessing worker functions, and the AI evaluation logic.
- **`audit_watchdog.py`**: A lightweight supervisor script. Ensures the main `audit_all_cpt_codes.py` process stays alive and automatically restarts it if a fatal system-level crash occurs.
- **`audit_watchdog.py`**: The primary entry point. Launches the watchdog in a resilient loop.
- **`update.bat`**: (Optional) Called dynamically at midnight during the daily restart sequence to fetch the latest source code before rebooting.

### Configuration & Credentials (Not in version control) **DO NOT COMMIT THESE FILES.**
- **`env.json`**: The master credential file. Contains CentralReach logins, SMTP credentials, Google Drive IDs, Google Chat Webhooks, Gemini AI Keys, and CapSolver API Keys.
- **`service_account.json`**: GCP Service account credentials for Google Drive API uploads.
- **`users.json`**: Defines valid logins and roles for the local Flask dashboard.
- **`site_managers.json`**: Maps location codes (e.g., `CLE-COM`) to the email addresses of the site directors who should receive the final audit reports.

### Persistent State
- **`Unified_Audit_Data/audit_history.db`**: SQLite database storing the `audited_ids` (checkpointing to prevent re-auditing the same row in a 24hr period) and `pending_emails` (email queue).
- **`level1_skips.db` / `level1_skips_bcba.db`**: Stores low-risk (compliant) IDs to permanently skip them in future runs to save API costs and time.
- **`bot_profile/`**: The persistent Chrome User Data directory. Stores cookies, local storage, and the active session state to minimize login friction.

### Extensions & Assets
- **`capsolver_extension/`**: An unpacked Chrome extension loaded directly into the headless browsers to solve CAPTCHAs.

---

## 🛠️ Developer Setup

### Prerequisites
1. **Python 3.10+** installed and added to your system PATH.
2. Google Chrome installed.
3. Appropriate `chromedriver.exe` matching your Chrome version placed in the root directory.

### Installation
1. Clone this repository to your machine (e.g., `C:\PythonAutomation`).
2. Install the required Python packages:
   ```bash
   pip install selenium pandas openpyxl requests psutil flask waitress google-generativeai google-api-python-client google-auth-httplib2 google-auth-oauthlib capsolver
   ```
3. Request a copy of the `env.json`, `service_account.json`, and `users.json` from the team administrator and place them in the root directory.

### Running the Application
Always run the application via the watchdog to ensure it benefits from crash recovery:
```cmd
python audit_watchdog.py
```

### Accessing the Dashboard
Once the server initializes, you can access the live progress dashboard locally via:
- `http://localhost:8000`

---

## ⚙️ Key Technical Notes for Developers

- **Resource Blocking (CDP):** To optimize RAM and load times, the headless workers use Chrome DevTools Protocol (`execute_cdp_cmd`) to aggressively block CSS, fonts, and trackers. Images are intentionally left *unblocked* so the bot can capture signature screenshots.
- **Throttling & 429s:** The Gemini AI calls (`_call_gemini`) utilize an exponential backoff with jitter. If workers hit an HTTP 429 (Too Many Requests), they will gracefully pause up to 60 seconds rather than crashing.
- **Context Switching:** When navigating between patients in CentralReach, the bot searches the name, parses the DOM, and specifically avoids clicking dropdown items containing the `inactive-student` class to prevent getting stuck in Read-Only modes.
- **Nightly Rollover:** At midnight, the application performs a "hard reset" to prevent memory leaks. It force-kills all `cloudflared.exe` tunnels, calls `update.bat`, launches a new terminal process, and gracefully terminates the old one.
