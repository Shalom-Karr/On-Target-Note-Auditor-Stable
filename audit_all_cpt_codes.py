# ==========================================
# LIBRARIES & DEPENDENCIES
# ==========================================
import pandas as pd
import numpy as np
import os
import glob
import time
import shutil
import urllib.parse
import re
import smtplib
import json
import requests
import sys
import threading
import queue
import logging
import multiprocessing
import ssl
import urllib3
from urllib3.util.retry import Retry
from requests.adapters import HTTPAdapter
import urllib.parse
import sqlite3
import secrets
import string
import psutil
import capsolver
import atexit
from datetime import datetime, timedelta
from flask import Flask, render_template, request, jsonify, Response, send_from_directory, session, redirect, render_template_string
import subprocess
from concurrent.futures import ThreadPoolExecutor, as_completed
import zipfile
import io
import platform
import csv

# EMAIL HANDLING
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
from email.mime.base import MIMEBase
from email.mime.image import MIMEImage
from email import encoders
from email.utils import formataddr

# HTML PARSING
from bs4 import BeautifulSoup

# SELENIUM AUTOMATION
import logging

def get_local_chrome_version():
    """Gets the exact installed Chrome version string (e.g., 146.0.7680.80)"""
    if sys.platform.startswith('win'):
        try:
            import winreg
            key = winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Software\Google\Chrome\BLBeacon")
            version, _ = winreg.QueryValueEx(key, "version")
            return version
        except:
            pass
    return None

def get_chrome_major_version():
    """Legacy function for backwards compatibility - returns major version as int"""
    full_version = get_local_chrome_version()
    if full_version:
        try:
            return int(full_version.split('.')[0])
        except:
            pass
    return None

def download_matching_chromedriver(script_dir):
    """
    Fetches the exact matching ChromeDriver from Google's official Chrome for Testing JSON.
    Returns the path to the downloaded executable.
    """
    local_version = get_local_chrome_version()
    if not local_version:
        print(Fore.RED + ">>> Could not determine local Chrome version.")
        return None

    major_version = local_version.split('.')[0]
    print(Fore.YELLOW + f">>> Local Chrome version detected: {local_version}")

    # Determine platform (win32 or win64)
    arch = platform.machine()
    plat = "win64" if arch.endswith('64') else "win32"

    # Fetch Google's official JSON
    url = "https://googlechromelabs.github.io/chrome-for-testing/known-good-versions-with-downloads.json"
    print(Fore.YELLOW + f">>> Querying Google Chrome for Testing endpoints...")
    try:
        resp = requests.get(url, verify=False, timeout=30)
        data = resp.json()
    except Exception as e:
        print(Fore.RED + f">>> Failed to fetch Chrome for Testing JSON: {e}")
        return None

    download_url = None

    # 1. Try to find the EXACT version match
    for item in data['versions']:
        if item['version'] == local_version:
            for dl in item['downloads'].get('chromedriver', []):
                if dl['platform'] == plat:
                    download_url = dl['url']
                    break
        if download_url: break

    # 2. Fallback: Find the latest release for the same Major Version (e.g., latest 146.x)
    if not download_url:
        print(Fore.YELLOW + f">>> Exact version {local_version} not in JSON. Falling back to latest v{major_version}...")
        best_match = None
        for item in data['versions']:
            if item['version'].startswith(f"{major_version}."):
                best_match = item  # JSON is sorted chronologically, so last one is the newest

        if best_match:
            for dl in best_match['downloads'].get('chromedriver', []):
                if dl['platform'] == plat:
                    download_url = dl['url']
                    break

    if not download_url:
        print(Fore.RED + ">>> Could not find a matching ChromeDriver download URL.")
        return None

    print(Fore.GREEN + f">>> Downloading ChromeDriver from: {download_url}")

    # Download and extract the ZIP directly into memory
    try:
        dl_resp = requests.get(download_url, verify=False, timeout=120)
        with zipfile.ZipFile(io.BytesIO(dl_resp.content)) as z:
            exe_name = "chromedriver.exe"

            for file_info in z.infolist():
                if file_info.filename.endswith(exe_name):
                    file_data = z.read(file_info.filename)
                    out_path = os.path.join(script_dir, exe_name)

                    # Write the executable to the script directory
                    with open(out_path, 'wb') as f:
                        f.write(file_data)

                    print(Fore.GREEN + f">>> Successfully updated ChromeDriver at {out_path}")
                    return out_path
    except Exception as e:
        print(Fore.RED + f">>> Failed to download/extract ChromeDriver: {e}")
        return None

    return None

from selenium import webdriver
from selenium.webdriver.common.by import By
from selenium.webdriver.common.keys import Keys
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC
from selenium.webdriver.chrome.service import Service
from webdriver_manager.chrome import ChromeDriverManager
from selenium.common.exceptions import TimeoutException, WebDriverException
from colorama import init, Fore, Style

# ==========================================
# SYSTEM INITIALIZATION
# ==========================================
init(autoreset=True)
urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)
ssl._create_default_https_context = ssl._create_unverified_context
os.environ['CURL_CA_BUNDLE'] = ''
os.environ['PYTHONHTTPSVERIFY'] = '0'

GLOBAL_LOG_BUFFER = [] # Unified log storage

def global_log(msg, log_type="info"):
    print(msg)
    try:
        clean_msg = re.sub(r'\x1b\[[0-9;]*m', '', msg)
        timestamp = datetime.now().strftime('%H:%M:%S')
        log_entry = {'time': timestamp, 'msg': clean_msg, 'type': log_type}
        
        # Check if controller exists, otherwise use buffer
        if 'controller' in globals() and controller is not None:
            controller.full_log_history.append(log_entry)
        else:
            GLOBAL_LOG_BUFFER.append(log_entry)
    except Exception as e:
        pass

# ==========================================
# PATH & FOLDER CONFIGURATION
# ==========================================
SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
BASE_FOLDER = os.path.join(SCRIPT_DIR, "Unified_Audit_Data")
BCBA_FOLDER = os.path.join(BASE_FOLDER, "BCBA_Audit")
RBT_FOLDER = os.path.join(BASE_FOLDER, "RBT_Audit")

for f in [BASE_FOLDER, BCBA_FOLDER, RBT_FOLDER]:
    if not os.path.exists(f): os.makedirs(f)

# SUB-FOLDERS
BCBA_DOWNLOADS = os.path.join(BCBA_FOLDER, "downloads")
RBT_DOWNLOADS = os.path.join(RBT_FOLDER, "raw_downloads")
SCREENSHOT_DIR = os.path.join(BASE_FOLDER, "screenshots")
LOGS_DIR = os.path.join(BASE_FOLDER, "logs")
HISTORY_DIR = os.path.join(BASE_FOLDER, "Session_History") # <--- NEW

for f in [BCBA_DOWNLOADS, RBT_DOWNLOADS, SCREENSHOT_DIR, LOGS_DIR, HISTORY_DIR]:
    if not os.path.exists(f): os.makedirs(f)

SESSION_FILE = os.path.join(BASE_FOLDER, "session_state.json")
USERS_FILE = os.path.join(SCRIPT_DIR, "users.json")
PROVIDER_EMAIL_FILE = os.path.join(SCRIPT_DIR, "provider_emails.csv")
SITE_MANAGER_FILE = os.path.join(SCRIPT_DIR, "site_managers.json")
MAP_FILE = os.path.join(SCRIPT_DIR, "SOAP Note Checker", "ensora_map.json") # Reusing existing map location
DB_FILE = os.path.join(BASE_FOLDER, "audit_history.db")
DRIVER_PATH = os.path.join(SCRIPT_DIR, 'chromedriver.exe')

try:
    conn = sqlite3.connect(DB_FILE, timeout=60)
    conn.execute("PRAGMA journal_mode=WAL;")
    c = conn.cursor()
    c.execute('''CREATE TABLE IF NOT EXISTS pending_emails (
                    billing_id INT,
                    email_subject TEXT,
                    email_content TEXT,
                    file_url TEXT,
                    sent_status BOOLEAN DEFAULT FALSE,
                    report_date TEXT
                )''')

    # NEW: Checkpoint table for robustness
    c.execute('''CREATE TABLE IF NOT EXISTS audited_ids (
                    id TEXT PRIMARY KEY,
                    audit_date TEXT,
                    audit_type TEXT
                )''')

    # Cleanup old checkpoints (older than 2 days) to keep DB small
    old_date = (datetime.now() - timedelta(days=2)).strftime('%Y-%m-%d')
    c.execute("DELETE FROM audited_ids WHERE audit_date < ?", (old_date,))

    conn.commit()
    conn.close()
except Exception as e:
    print(f">>> Error initializing database tables: {e}")

# --- BROWSER CLEANUP & DRIVER HARDENING HELPERS ---
import socket

def kill_orphan_chrome():
    """Kill any lingering chrome/chromedriver processes before relaunching."""
    for proc in psutil.process_iter(['pid', 'name']):
        try:
            name = (proc.info['name'] or '').lower()
            if name in ('chrome.exe', 'chromedriver.exe'):
                proc.kill()
        except (psutil.NoSuchProcess, psutil.AccessDenied):
            pass
    time.sleep(2)  # Allow OS to release ports

def clean_profile_locks(user_data_dir):
    """Remove Chrome singleton lock files that prevent reuse of a user data directory."""
    for pattern in ['**/SingletonLock', '**/SingletonCookie', '**/SingletonSocket']:
        for lock_file in glob.glob(os.path.join(user_data_dir, pattern), recursive=True):
            try:
                os.remove(lock_file)
            except OSError:
                pass

def wait_for_port_free(port, timeout=15):
    """Block until the given TCP port is no longer in use, or timeout expires."""
    start = time.time()
    while time.time() - start < timeout:
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
            if s.connect_ex(('127.0.0.1', port)) != 0:
                return True  # Port is free
        time.sleep(1)
    return False  # Still occupied after timeout

# Error strings that indicate a dead/unrecoverable browser session
FATAL_SESSION_ERRORS = [
    "invalid session id",
    "invalid session",
    "no such window",
    "no such frame",
    "disconnected",
    "tab crashed",
    "target frame detached",
    "chrome not reachable",
]
# Seconds to wait between per-row/per-entry retries
ROW_RETRY_DELAY = 3
# Browser recycle interval (rows processed before refreshing Chrome)
BROWSER_RECYCLE_INTERVAL = 30
# Worker density: sessions per worker process
SESSIONS_PER_WORKER = 30
# Maximum concurrent worker processes per location batch
MAX_WORKERS_PER_LOCATION = 25
# RAM threshold (%) above which worker spawning is paused
RAM_SPAWN_THRESHOLD = 70
# RAM threshold (%) above which driver initialization is delayed
RAM_INIT_THRESHOLD = 85
# Seconds to wait per iteration when delaying driver init for RAM
RAM_WAIT_INTERVAL_SECONDS = 5
# Max iterations to wait for RAM before driver init (RAM_WAIT_INTERVAL_SECONDS * MAX_RAM_WAIT_ITERATIONS = max wait)
MAX_RAM_WAIT_ITERATIONS = 12
# Seconds to wait after page load before reading iframe content
IFRAME_STABILIZATION_DELAY = 1.5
# Seconds to wait after switching into a frame before reading content
FRAME_SWITCH_STABILIZATION_DELAY = 0.5

# LOAD CREDENTIALS
ENV_FILE = os.path.join(SCRIPT_DIR, "env.json")
env_config = {}
if os.path.exists(ENV_FILE):
    try:
        with open(ENV_FILE, 'r') as f: env_config = json.load(f)
        if multiprocessing.current_process().name == 'MainProcess':
            global_log(Fore.GREEN + f">>> Loaded credentials from {ENV_FILE}")
    except Exception as e:
        if multiprocessing.current_process().name == 'MainProcess':
            global_log(Fore.RED + f">>> Error loading env.json: {e}", "error")

# CREDENTIALS & KEYS
CR_USER = env_config.get("CR_USER", "")
CR_PASS = env_config.get("CR_PASS", "")
CR_CONTACT_ID = env_config.get("CR_CONTACT_ID", "4660584")
ENSORA_USER = env_config.get("ENSORA_USER", "")
ENSORA_PASS = env_config.get("ENSORA_PASS", "")
CAPSOLVER_KEY = env_config.get("CAPSOLVER_KEY", "")

CR_HEADLESS = False
CAT_HEADLESS = True

# TEST MODE CONFIG
TEST_MODE = False
TEST_EMAIL = "nate.karr@ontargetaba.com"

# TOGGLES (Set to False to disable specific outputs)
ENABLE_NOTIFICATIONS = True      # Controls real-time Google Chat Cards
ENABLE_PROVIDER_EMAILS = True   # Controls individual emails to Providers (High Risk/Missing)
ENABLE_REPORT_SEND = True        # Controls sending the final Excel reports via Email

SMTP_SERVER = env_config.get("SMTP_SERVER", "smtp-relay.gmail.com")
SMTP_PORT = env_config.get("SMTP_PORT", 587)
EMAIL_AUTH_USER = env_config.get("EMAIL_AUTH_USER", "")
EMAIL_SENDER = env_config.get("EMAIL_SENDER", "")
EMAIL_PASSWORD = env_config.get("EMAIL_PASSWORD", "")
REPORT_RECEIVERS = [
    "office@ontargetaba.com",
    "tzippy@ontargetaba.com",
    "Jessica.salyers@ontargetaba.com"
]

AI_API_KEY = env_config.get("AI_API_KEY", "")
GCP_PROJECT_ID = env_config.get("GCP_PROJECT_ID", "")
MODEL_ID = env_config.get("MODEL_ID", "gemini-3-flash-preview")

GOOGLE_CHAT_WEBHOOK = env_config.get("GOOGLE_CHAT_WEBHOOK", "")

# GOOGLE LIBS
try:
    from google.oauth2 import service_account
    from googleapiclient.discovery import build
    from googleapiclient.http import MediaFileUpload
    import httplib2
    import google_auth_httplib2
    GOOGLE_LIBS_AVAILABLE = True
except ImportError:
    GOOGLE_LIBS_AVAILABLE = False

SERVICE_ACCOUNT_FILE = os.path.join(SCRIPT_DIR, 'service_account.json')
DRIVE_FOLDER_ID = env_config.get("DRIVE_FOLDER_ID", "")

# GLOBALS
VALID_KEYS = []
ACCESS_KEY = None
USERS = []
PROVIDER_EMAILS = {}
SITE_MANAGER_FILE = os.path.join(SCRIPT_DIR, "site_managers.json")
SITE_MANAGERS = {}
MISSING_EMAILS = [] # Track providers with missing emails
EMAIL_LOCK = threading.Lock() # Prevent concurrent SMTP connections
GLOBAL_LOG_BUFFER = [] # Unified log storage
PENDING_EMAIL_QUEUE = queue.Queue() # Thread-safe queue for email tasks

# ==========================================
# FLASK APP (Early Init)
# ==========================================
app = Flask(__name__, template_folder=os.path.join(SCRIPT_DIR, 'templates'))
app.secret_key = "UNIFIED_AUDIT_BOT_2026"
app.config['PERMANENT_SESSION_LIFETIME'] = timedelta(days=30)

# ==========================================
# SHARED HELPERS
# ==========================================
def global_log(msg, log_type="info"):
    print(msg)
    try:
        clean_msg = re.sub(r'\x1b\[[0-9;]*m', '', msg)
        timestamp = datetime.now().strftime('%H:%M:%S')
        log_entry = {'time': timestamp, 'msg': clean_msg, 'type': log_type}
        
        # Check if controller exists, otherwise use buffer
        if 'controller' in globals() and controller is not None:
            controller.full_log_history.append(log_entry)
        else:
            GLOBAL_LOG_BUFFER.append(log_entry)
    except Exception as e:
        pass

def background_email_sender():
    """Consumes email tasks from PENDING_EMAIL_QUEUE and sends them sequentially."""
    print(Fore.GREEN + ">>> [EMAIL] Background Email Worker Started.")

    smtp_client = None

    def get_smtp():
        nonlocal smtp_client
        if smtp_client:
            try: smtp_client.quit()
            except: pass
        smtp_client = smtplib.SMTP(SMTP_SERVER, SMTP_PORT, timeout=45)
        smtp_client.starttls()
        smtp_client.login(EMAIL_AUTH_USER, EMAIL_PASSWORD)

    while True:
        try:
            task = PENDING_EMAIL_QUEUE.get()
            if task is None: break # Poison pill

            # Extract Task Data
            recipients = task.get('recipients')
            msg_string = task.get('msg_string')
            subject = "Notification"
            try:
                # Try to extract subject from msg string header
                for line in msg_string.split('\n'):
                    if line.lower().startswith('subject:'):
                        subject = line.split(':', 1)[1].strip()
                        break
            except: pass

            if not recipients or not msg_string:
                PENDING_EMAIL_QUEUE.task_done()
                continue

            # Send Logic
            start_t = time.time()
            success = False
            last_error = ""

            for attempt in range(3):
                try:
                    if not smtp_client:
                        get_smtp()
                    
                    smtp_client.sendmail(EMAIL_SENDER, recipients, msg_string)
                    success = True
                    break
                except (smtplib.SMTPServerDisconnected, smtplib.SMTPException, OSError) as e:
                    last_error = str(e)
                    print(Fore.YELLOW + f">>> [EMAIL] Connection dropped ({last_error}). Reconnecting...")
                    smtp_client = None # Force reconnect on next attempt
                    time.sleep(2)
                except Exception as e:
                    last_error = str(e)
                    time.sleep(2)

            # Log Result
            timestamp = datetime.now().strftime('%H:%M:%S')
            status = "SENT" if success else "FAILED"

            if not success:
                msg = f">>> [EMAIL] Failed to send to {recipients}: {last_error}"
                print(Fore.RED + msg)
                try:
                    controller.full_log_history.append({'time': timestamp, 'msg': msg, 'type': 'error'})
                except: pass
            else:
                msg = f">>> [EMAIL] SENT to {recipients} | Subject: {subject}"
                print(Fore.GREEN + msg)
                try:
                    controller.full_log_history.append({'time': timestamp, 'msg': msg, 'type': 'success'})
                except: pass

            time.sleep(1.5)
            PENDING_EMAIL_QUEUE.task_done()

        except Exception as e:
            print(Fore.RED + f">>> [EMAIL WORKER CRASH] {e}")
            smtp_client = None # Reset connection on hard crash
            time.sleep(5)

def parse_time_robust(t_str):
    """
    Robustly parses a time string into total minutes from midnight.
    Handles ranges (09:30 AM - 11:30 AM), different formats, and NaNs.
    """
    try:
        if not t_str or str(t_str).lower() == 'nan' or str(t_str).strip() == "":
            return None
        
        raw = str(t_str).strip().upper()
        if "-" in raw:
            raw = raw.split("-")[0].strip()
            
        # Try standard pandas parsing first
        dt = pd.to_datetime(raw)
        return dt.hour * 60 + dt.minute
    except:
        # Manual fallback for HH:MM AM/PM
        try:
            match = re.search(r'(\d{1,2}):(\d{2})(?::\d{2})?\s*([AP]M)?', raw)
            if match:
                hr = int(match.group(1))
                mn = int(match.group(2))
                period = match.group(3)
                if period == 'PM' and hr < 12: hr += 12
                if period == 'AM' and hr == 12: hr = 0
                return hr * 60 + mn
        except: pass
        return None

def load_system_data():
    global USERS, VALID_KEYS, ACCESS_KEY, PROVIDER_EMAILS, SITE_MANAGERS

    if os.path.exists(USERS_FILE):
        try:
            with open(USERS_FILE, 'r') as f: USERS = json.load(f)
            global_log(Fore.GREEN + f">>> Loaded {len(USERS)} users from users.json")
        except Exception as e: global_log(Fore.RED + f">>> Error loading users.json: {e}", "error")

    # Generate Session Key
    NEW_KEY = ''.join(secrets.choice(string.ascii_letters + string.digits) for i in range(30))
    VALID_KEYS.append(NEW_KEY)
    
    # Add Permanent Legacy Magic Key
    PERMANENT_KEY = "vtPWra43JcEEq49Mop3FGQEo75thHR"
    if PERMANENT_KEY not in VALID_KEYS:
        VALID_KEYS.append(PERMANENT_KEY)
        
    ACCESS_KEY = NEW_KEY

    # Emails
    if os.path.exists(PROVIDER_EMAIL_FILE):
        try:
            edf = pd.read_csv(PROVIDER_EMAIL_FILE)
            edf['ProviderId'] = edf['ProviderId'].astype(str).apply(lambda x: x.split('.')[0] if '.' in x else x)
            PROVIDER_EMAILS = pd.Series(edf.Email.values, index=edf.ProviderId).to_dict()
        except: pass

    env_emails = env_config.get("PROVIDER_EMAILS", {})
    if isinstance(env_emails, dict):
        PROVIDER_EMAILS.update(env_emails)

    # Managers
    if os.path.exists(SITE_MANAGER_FILE):
        try:
            with open(SITE_MANAGER_FILE, 'r') as f: SITE_MANAGERS = json.load(f)
            print(Fore.GREEN + f">>> Loaded {len(SITE_MANAGERS)} sites from {SITE_MANAGER_FILE}: {list(SITE_MANAGERS.keys())}")
        except Exception as e: print(Fore.RED + f">>> Error loading {SITE_MANAGER_FILE}: {e}")
    else:
        print(Fore.RED + f">>> {SITE_MANAGER_FILE} NOT FOUND. No locations loaded from managers file.")

def browser_watchdog():
    """Monitors Chrome processes and kills 'ota-main' instances that are idle/stuck for > 10 minutes."""
    global_log(Fore.GREEN + ">>> [WATCHDOG] Browser Monitor Started (10m Idle Kill).")
    process_stats = {} # pid -> {'cpu_time': float, 'idle_minutes': int}

    while True:
        try:
            current_pids = []

            for proc in psutil.process_iter(['pid', 'name', 'cmdline', 'cpu_times']):
                try:
                    name = proc.info['name'].lower() if proc.info['name'] else ""
                    if "chrome" in name or "chromedriver" in name:
                        cmd = proc.info['cmdline'] or []

                        # Only target RBT Workers/Downloaders (ota-main), NOT the Controller (ota-unified)
                        if any("--audit-bot-id=ota-main" in arg for arg in cmd):
                            pid = proc.info['pid']
                            current_pids.append(pid)

                            # Get CPU User Time
                            cpu_t = proc.info['cpu_times'].user

                            if pid in process_stats:
                                prev = process_stats[pid]
                                delta = cpu_t - prev['cpu_time']

                                if delta < 0.05: # Effectively zero CPU usage (Idle)
                                    prev['idle_minutes'] += 1
                                else:
                                    prev['idle_minutes'] = 0 # Reset if active
                                    prev['cpu_time'] = cpu_t

                                if prev['idle_minutes'] >= 10: # Increased from 3
                                    try:
                                        print(Fore.RED + f">>> [WATCHDOG] Killing Idle/Stuck Browser PID {pid} (10m Inactive)")
                                        proc.kill()
                                    except: pass
                            else:
                                process_stats[pid] = {'cpu_time': cpu_t, 'idle_minutes': 0}

                except (psutil.NoSuchProcess, psutil.AccessDenied, psutil.ZombieProcess):
                    pass

            # Cleanup tracked PIDs that no longer exist
            for pid in list(process_stats.keys()):
                if pid not in current_pids:
                    del process_stats[pid]

        except Exception as e:
            print(f"[WATCHDOG ERROR] {e}")

        time.sleep(60) # Check every minute

def cleanup_browsers(kill_all=False):
    """
    Cleans up browser processes.
    By default, only kills 'ota' processes older than 20 minutes (orphans).
    If kill_all=True, kills all 'ota' processes immediately.
    """
    try:
        now = time.time()
        orphan_threshold = 20 * 60 # 20 minutes
        one_day_ago = now - (24 * 3600)

        for proc in psutil.process_iter(['pid', 'name', 'create_time', 'cmdline']):
            try:
                name = proc.info['name'].lower() if proc.info['name'] else ""
                if "chrome" in name or "chromedriver" in name:
                    is_worker_bot = proc.info['cmdline'] and any("--audit-bot-id=ota-main" in arg for arg in proc.info['cmdline'])
                    is_unified_bot = proc.info['cmdline'] and any("--audit-bot-id=ota-unified" in arg for arg in proc.info['cmdline'])
                    create_time = proc.info['create_time']
                    age = now - create_time

                    if is_worker_bot:
                        if kill_all or age > orphan_threshold:
                            proc.kill()
                    elif is_unified_bot:
                        if kill_all or age > (8 * 3600): # 8 hour threshold for the main driver to avoid killing it during long audits
                            proc.kill()
                    elif create_time < one_day_ago:
                        proc.kill()
            except: pass

        # Clean up orphan Selenium Temp Folders (Massive Disk Leak Fix)
        import tempfile
        temp_dir = tempfile.gettempdir()
        if os.path.exists(temp_dir):
            for item in os.listdir(temp_dir):
                if item.startswith("scoped_dir") or item.startswith("chrome_rust"):
                    full_path = os.path.join(temp_dir, item)
                    try:
                        if os.path.isdir(full_path) and os.path.getmtime(full_path) < one_day_ago:
                            shutil.rmtree(full_path, ignore_errors=True)
                    except: pass
    except: pass

atexit.register(cleanup_browsers)

def cleanup_old_screenshots():
    try:
        if not os.path.exists(SCREENSHOT_DIR): return

        now = time.time()
        three_days_ago = now - (3 * 24 * 3600)

        count = 0
        for fname in os.listdir(SCREENSHOT_DIR):
            path = os.path.join(SCREENSHOT_DIR, fname)
            if os.path.isfile(path):
                if os.path.getmtime(path) < three_days_ago:
                    try:
                        os.remove(path)
                        count += 1
                    except: pass
        if count > 0:
            print(Fore.YELLOW + f">>> Cleaned up {count} old screenshots.")
    except Exception as e:
        print(f"Screenshot Cleanup Error: {e}")

def upload_to_drive_global(filepath, mime_type=None):
    if not GOOGLE_LIBS_AVAILABLE or not os.path.exists(SERVICE_ACCOUNT_FILE): return "Drive Unavailable"
    try:
        SCOPES = ['https://www.googleapis.com/auth/drive']
        creds = service_account.Credentials.from_service_account_file(SERVICE_ACCOUNT_FILE, scopes=SCOPES)
        creds = creds.with_subject(CR_USER)
        http_base = httplib2.Http(disable_ssl_certificate_validation=True, timeout=20)
        authorized_http = google_auth_httplib2.AuthorizedHttp(creds, http=http_base)
        service = build('drive', 'v3', http=authorized_http)

        if not mime_type:
            if filepath.endswith('.xlsx'): mime_type = 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'
            elif filepath.endswith('.png'): mime_type = 'image/png'
            else: mime_type = 'application/octet-stream'

        meta = {'name': os.path.basename(filepath), 'parents': [DRIVE_FOLDER_ID]}
        media = MediaFileUpload(filepath, mimetype=mime_type)
        file = service.files().create(body=meta, media_body=media, fields='webViewLink').execute()
        return file.get('webViewLink')
    except Exception as e: return f"Upload Failed: {str(e)}"

# ==========================================
# FLASK APP (Routes)
# ==========================================

# ==========================================
# FLASK WEB INTERFACE & API ROUTES
# ==========================================
# This section defines the web-based command center, providing:
# 1. Real-time auditing status via EventSource (SSE)
# 2. Manual triggers for BCBA/RBT audits
# 3. Scheduling and configuration management
# 4. Audit history and log viewing

@app.route('/screenshots/<path:filename>')
def serve_screenshot(filename):
    """Serves clinical flag screenshots for display in the dashboard or emails."""
    full_path = os.path.join(SCREENSHOT_DIR, filename)
    if not os.path.exists(full_path):
        print(Fore.RED + f"[404] Screenshot not found: {full_path}")
        return "File not found", 404
    return send_from_directory(SCREENSHOT_DIR, filename)

@app.route('/api/list_screenshots')
def list_screenshots():
    try:
        files = os.listdir(SCREENSHOT_DIR)
        return jsonify({"count": len(files), "files": files[:100]}) # Return first 100
    except Exception as e:
        return jsonify({"error": str(e)})

# ==========================================
# EMBEDDED TEMPLATES (For robustness)
# ==========================================
DATABASE_VIEW_HTML = """
<!DOCTYPE html>
<html lang="en">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>OTA Audit Database</title>
    <link href="https://fonts.googleapis.com/css2?family=Inter:wght@300;400;500;600;700&family=JetBrains+Mono:wght@400;500&display=swap" rel="stylesheet">

    <!-- DataTables CSS -->
    <link rel="stylesheet" href="https://cdn.datatables.net/1.13.6/css/jquery.dataTables.min.css">
    <link rel="stylesheet" href="https://cdn.datatables.net/buttons/2.4.1/css/buttons.dataTables.min.css">

    <style>
        :root {
            --bg-dark: #0b0f1a;
            --bg-card: #161e2d;
            --text-main: #f1f5f9;
            --text-muted: #94a3b8;
            --primary: #3b82f6;
            --success: #10b981;
            --danger: #ef4444;
            --warning: #f59e0b;
            --border: rgba(255, 255, 255, 0.08);
        }

        body {
            font-family: 'Inter', sans-serif;
            background: var(--bg-dark);
            color: var(--text-main);
            margin: 0;
            padding: 20px;
        }

        .header {
            display: flex;
            justify-content: space-between;
            align-items: center;
            margin-bottom: 20px;
            padding-bottom: 20px;
            border-bottom: 1px solid var(--border);
        }

        h1 { margin: 0; font-size: 1.5rem; background: linear-gradient(to right, #fff, #94a3b8); -webkit-background-clip: text; -webkit-text-fill-color: transparent; }

        .btn {
            background: var(--bg-card);
            color: var(--text-main);
            border: 1px solid var(--border);
            padding: 8px 16px;
            border-radius: 6px;
            cursor: pointer;
            text-decoration: none;
            font-size: 0.8rem;
            transition: all 0.2s;
        }
        .btn:hover { border-color: var(--primary); color: var(--primary); }

        /* DataTables Customization */
        .dataTables_wrapper {
            background: var(--bg-card);
            padding: 20px;
            border-radius: 12px;
            border: 1px solid var(--border);
            box-shadow: 0 4px 6px -1px rgba(0, 0, 0, 0.1);
        }

        table.dataTable {
            border-collapse: collapse !important;
            color: var(--text-main) !important;
            width: 100% !important;
        }

        table.dataTable thead th {
            border-bottom: 1px solid var(--border) !important;
            color: var(--text-muted);
            font-weight: 600;
            padding: 12px !important;
        }

        table.dataTable tbody td {
            border-bottom: 1px solid var(--border) !important;
            padding: 10px 12px !important;
            vertical-align: middle;
            font-size: 0.85rem;
        }

        /* Overrides for DataTables elements */
        .dataTables_length, .dataTables_filter, .dataTables_info, .dataTables_paginate {
            color: var(--text-muted) !important;
            font-size: 0.8rem;
            margin-bottom: 10px;
        }

        .dataTables_filter input {
            background: var(--bg-dark);
            border: 1px solid var(--border);
            color: white;
            padding: 6px;
            border-radius: 4px;
            outline: none;
        }

        /* Status Badges */
        .badge { padding: 4px 8px; border-radius: 4px; font-size: 0.7rem; font-weight: 700; text-transform: uppercase; }
        .risk-1, .risk-2 { background: rgba(16, 185, 129, 0.1); color: var(--success); border: 1px solid rgba(16, 185, 129, 0.2); }
        .risk-3 { background: rgba(245, 158, 11, 0.1); color: var(--warning); border: 1px solid rgba(245, 158, 11, 0.2); }
        .risk-4, .risk-5, .risk-6 { background: rgba(239, 68, 68, 0.1); color: var(--danger); border: 1px solid rgba(239, 68, 68, 0.2); }

        a { color: var(--primary); text-decoration: none; }
        a:hover { text-decoration: underline; }
    </style>
</head>
<body>

    <div class="header">
        <div style="display:flex; align-items:center; gap:15px;">
            <h1>Audit History Database</h1>
            <span style="font-family:'JetBrains Mono'; color:var(--text-muted); font-size:0.8rem;">{{ sessions|length }} Records</span>
        </div>
        <div>
            <a href="/" class="btn">← Back to Dashboard</a>
        </div>
    </div>

    <table id="historyTable" class="display" style="width:100%">
        <thead>
            <tr>
                <th>Date</th>
                <th>Client</th>
                <th>Provider</th>
                <th>Service</th>
                <th>Risk</th>
                <th>Status</th>
                <th>Audit Time</th>
                <th>Actions</th>
            </tr>
        </thead>
        <tbody>
            {% for s in sessions %}
            <tr>
                <td data-sort="{{ s.DateOfService }}">{{ s.DateOfService }}</td>
                <td>{{ s.ClientFirstName }} {{ s.ClientLastName }}</td>
                <td>{{ s.ProviderFirstName }} {{ s.ProviderLastName }}</td>
                <td>
                    <div style="font-weight:bold;">{{ s.ProcedureCode }}</div>
                    <div style="font-size:0.75rem; color:var(--text-muted);">{{ s.TimeWorkedFrom }} - {{ s.TimeWorkedTo }}</div>
                </td>
                <td>
                    {% set r = s.Risk_Level|int %}
                    <span class="badge risk-{{ r }}">Level {{ r }}</span>
                </td>
                <td>
                    <div style="font-size:0.8rem;">
                        {% if 'MISSING' in s.CAT_Status or 'NOT FOUND' in s.CAT_Status %}
                            <span style="color:var(--danger)">❌ MISSING</span>
                        {% elif 'MISMATCH' in s.CAT_Status %}
                            <span style="color:var(--warning)">⚠️ MISMATCH</span>
                        {% else %}
                            <span style="color:var(--success)">✅ VERIFIED</span>
                        {% endif %}
                    </div>
                    <div style="font-size:0.65rem; color:var(--text-muted);">{{ s.CAT_Status }}</div>
                </td>
                <td>
                    {% if s.Audit_Timestamp %}
                        <script>document.write(new Date({{ s.Audit_Timestamp }} * 1000).toLocaleString())</script>
                    {% else %}
                        N/A
                    {% endif %}
                </td>
                <td>
                    <a href="https://members.centralreach.com/#billingmanager/billing/?billingEntryId={{ s.Id }}" target="_blank">Open Billing</a>
                    {% if s.Screenshot_Link and 'http' in s.Screenshot_Link %}
                        <br><a href="{{ s.Screenshot_Link }}" target="_blank">Screenshot</a>
                    {% endif %}
                </td>
            </tr>
            {% endfor %}
        </tbody>
    </table>

    <!-- jQuery & DataTables -->
    <script src="https://code.jquery.com/jquery-3.7.0.min.js"></script>
    <script src="https://cdn.datatables.net/1.13.6/js/jquery.dataTables.min.js"></script>
    <script src="https://cdn.datatables.net/buttons/2.4.1/js/dataTables.buttons.min.js"></script>
    <script src="https://cdnjs.cloudflare.com/ajax/libs/jszip/3.10.1/jszip.min.js"></script>
    <script src="https://cdn.datatables.net/buttons/2.4.1/js/buttons.html5.min.js"></script>

    <script>
        $(document).ready(function() {
            $('#historyTable').DataTable({
                pageLength: 25,
                order: [[6, 'desc']], // Sort by Audit Time desc by default
                dom: 'Bfrtip',
                buttons: [
                    {
                        extend: 'excelHtml5',
                        text: 'Export to Excel',
                        className: 'btn',
                        style: 'background:var(--success); border:none; color:black; font-weight:bold;'
                    }
                ],
                language: {
                    search: "Filter Records:",
                    paginate: {
                        previous: "Prev",
                        next: "Next"
                    }
                }
            });
        });
    </script>
</body>
</html>
"""

@app.route('/api/recover_key', methods=['POST'])
def recover_key():
    # Only allow recovery if configured with a webhook
    if not GOOGLE_CHAT_WEBHOOK:
        return "No Google Chat Webhook configured.", 400

    # Send the current active key to chat
    start_tunnel_and_notify() # Resend the tunnel card
    return "Recovery link sent to Google Chat!", 200

@app.before_request
def check_access():
    # Allow static assets, API routes, and login page
    if request.path.startswith('/static') or request.path.startswith('/api/') or request.path in ['/login', '/logout']:
        return

    # Allow local access without a key (optional, can remove if you want strict login everywhere)
    if request.host.startswith('localhost') or request.host.startswith('127.0.0.1'):
        return

    # Check Key against VALID_KEYS list (Legacy Magic Link Support)
    provided_key = request.args.get('key')
    if provided_key and provided_key in VALID_KEYS:
        session.permanent = True # Make session persist for 30 days
        session['authenticated'] = True
        session['user_email'] = 'magic_link_user'
        return

    # Allow if already authenticated
    if session.get('authenticated') == True:
        return

    # Redirect to Login instead of 403
    return redirect('/login')

@app.route('/login', methods=['GET'])
def login_page():
    return """
    <!DOCTYPE html>
    <html>
    <head>
        <title>Audit Bot Login</title>
        <meta name="viewport" content="width=device-width, initial-scale=1">
        <style>
            body { font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, Helvetica, Arial, sans-serif; background: #f3f4f6; display: flex; justify-content: center; align-items: center; height: 100vh; margin: 0; }
            .login-card { background: white; padding: 40px; border-radius: 12px; box-shadow: 0 4px 6px -1px rgba(0, 0, 0, 0.1); width: 100%; max-width: 400px; }
            h1 { text-align: center; color: #111827; margin-bottom: 30px; font-size: 24px; }
            input { width: 100%; padding: 12px; margin-bottom: 15px; border: 1px solid #d1d5db; border-radius: 6px; box-sizing: border-box; font-size: 16px; }
            button { width: 100%; padding: 12px; background: #2563eb; color: white; border: none; border-radius: 6px; font-size: 16px; font-weight: bold; cursor: pointer; transition: background 0.2s; }
            button:hover { background: #1d4ed8; }
            .error { color: #ef4444; text-align: center; margin-bottom: 15px; display: none; }
            .magic-link { text-align: center; margin-top: 20px; font-size: 14px; color: #6b7280; }
            .magic-link a { color: #2563eb; text-decoration: none; cursor: pointer; }
        </style>
    </head>
    <body>
        <div class="login-card">
            <h1>OTA Audit Bot</h1>
            <div id="error-msg" class="error">Invalid email or password</div>
            <form onsubmit="handleLogin(event)">
                <input type="email" id="email" placeholder="Email Address" required>
                <input type="password" id="password" placeholder="Password" required>
                <button type="submit">Sign In</button>
            </form>
            <div class="magic-link">
                Forgot password? <a onclick="requestMagicLink()">Send Magic Link to Chat</a>
            </div>
        </div>

        <script>
            async function handleLogin(e) {
                e.preventDefault();
                const email = document.getElementById('email').value;
                const password = document.getElementById('password').value;

                const res = await fetch('/api/login', {
                    method: 'POST',
                    headers: {'Content-Type': 'application/json'},
                    body: JSON.stringify({email, password})
                });

                if (res.ok) {
                    window.location.href = '/';
                } else {
                    document.getElementById('error-msg').style.display = 'block';
                }
            }

            async function requestMagicLink() {
                if(confirm("Send a new access link to the Google Chat room?")) {
                    await fetch('/api/recover_key', {method: 'POST'});
                    alert("Link sent! Check Google Chat.");
                }
            }
        </script>
    </body>
    </html>
    """

@app.route('/api/login', methods=['POST'])
def api_login():
    data = request.json
    email = data.get('email', '').strip().lower()
    password = data.get('password', '').strip()

    user = next((u for u in USERS if u['email'].lower() == email and u['password'] == password), None)

    if user:
        session.permanent = True # Make session persist for 30 days
        session['authenticated'] = True
        session['user_email'] = email
        session['role'] = user.get('role', 'viewer')
        return jsonify({"status": "success"}), 200
    else:
        return jsonify({"status": "error", "message": "Invalid credentials"}), 401

@app.route('/logout')
def logout():
    session.clear()
    return redirect('/login')

@app.route('/api/schedule_run', methods=['POST'])
def schedule_run():
    data = request.json
    target_time = data.get('time') # Expected format "HH:MM"
    if not target_time:
        return jsonify({"error": "Missing time"}), 400

    controller.scheduled_time = target_time # Update displayed time
    controller._save_session() # Persist

    print(Fore.CYAN + f">>> [API] Received manual schedule request for {target_time}")

    # Notify Google Chat
    if GOOGLE_CHAT_WEBHOOK:
        payload = {
            "cardsV2": [{
                "card": {
                    "header": {
                        "title": "📅 Audit Scheduled",
                        "subtitle": f"Time: {target_time}",
                        "imageUrl": "https://fonts.gstatic.com/s/i/short-term/release/googlegss/event/default/24px.svg"
                    },
                    "sections": [{
                        "widgets": [{"textParagraph": {"text": f"The automated clinical audit has been scheduled to run at <b>{target_time}</b>."}}]
                    }]
                }
            }]
        }
        try: requests.post(GOOGLE_CHAT_WEBHOOK, json=payload, headers={'Content-Type': 'application/json'}, verify=False, timeout=10)
        except: pass

    def scheduler_loop(t_time):
        print(Fore.GREEN + f">>> [SCHEDULER] Run scheduled for {t_time}")
        controller.log_bcba(f"Audit scheduled for {t_time}", 'info')

        last_countdown = 0
        while True:
            # If scheduled time has changed or set to Daily/Cancelled, kill this thread
            if controller.scheduled_time != t_time:
                break

            now = datetime.now()
            current_t = now.strftime("%H:%M")

            # Check if it's time to run
            if current_t == t_time:
                print(Fore.GREEN + f">>> [SCHEDULER] Triggering scheduled run for {t_time}...")
                controller.log_bcba(f"Starting scheduled audit for {t_time}...", 'success')

                # Trigger the full concurrent audit
                threading.Thread(target=controller.start_full_concurrent_audit, kwargs={'is_scheduled': True}).start()

                time.sleep(70) # Skip this minute
                continue

            # Countdown logging every 30 minutes
            target_dt = datetime.strptime(t_time, "%H:%M").replace(year=now.year, month=now.month, day=now.day)
            if target_dt < now:
                target_dt += timedelta(days=1)

            diff = target_dt - now
            minutes_left = int(diff.total_seconds() / 60)

            # Post countdown every 30 minutes
            if minutes_left % 30 == 0 and minutes_left != last_countdown and minutes_left > 0:
                msg = f">>> [SCHEDULER] {minutes_left} minutes remaining until scheduled run at {t_time}"
                print(Fore.YELLOW + msg)
                controller.log_bcba(f"Countdown: {minutes_left} min until scheduled run.", 'info')
                last_countdown = minutes_left

            time.sleep(30)

    threading.Thread(target=scheduler_loop, args=(target_time,), daemon=True).start()
    return jsonify({"status": f"Scheduled for {target_time}"})

@app.route('/api/cancel_schedule', methods=['POST'])
def cancel_schedule():
    controller.scheduled_time = "00:05 (Daily)"
    controller._save_session()
    print(Fore.YELLOW + ">>> [API] Manual schedule cancelled. Reverted to Daily 00:05.")
    return jsonify({"status": "cancelled", "scheduled_time": controller.scheduled_time})

@app.route('/api/start_all', methods=['POST'])
def api_start_all():
    print(Fore.CYAN + ">>> [API] START FULL AUDIT REQUEST RECEIVED")
    if controller.is_auditing:
        print(Fore.YELLOW + ">>> [API] Audit Ignored: Already in progress.")
        return jsonify({"status": "error", "msg": "Audit in progress"}), 409

    # Handle both JSON and FormData robustly
    data = {}
    file = None
    file_type = None

    try:
        if request.is_json:
            data = request.get_json(silent=True) or {}
        else:
            # FormData (used by new Custom Modal)
            data = request.form or {}
            file = request.files.get('file') if request.files else None
            file_type = data.get('file_type')
    except Exception as e:
        print(f">>> [API] Request Parsing Error: {e}")
        data = {}

    # Handle Custom BCBA IDs
    bcba_ids_raw = data.get('bcba_ids', '')
    if bcba_ids_raw and str(bcba_ids_raw).strip():
        try:
            ids = [x.strip() for x in re.split(r'[,\s\n]+', str(bcba_ids_raw)) if x.strip()]
            ids = [x.replace("billing-grid-row-", "").strip() for x in ids if x.strip().isdigit()]
            ids = list(set(ids))
            if ids:
                q_path = os.path.join(BCBA_FOLDER, "audit_queue.json")
                with open(q_path, 'w') as qf: json.dump(ids, qf)
                print(Fore.GREEN + f">>> [API] Saved {len(ids)} custom BCBA IDs to queue.")
        except Exception as e:
            print(f">>> [API] Error parsing custom BCBA IDs: {e}")

    rbt_locations = data.get('rbt_locations', data.get('locations', []))
    if isinstance(rbt_locations, str):
        try:
            rbt_locations = json.loads(rbt_locations)
        except:
            rbt_locations = []
    
    scheduling_locations = data.get('scheduling_locations', data.get('locations', []))
    if isinstance(scheduling_locations, str):
        try:
            scheduling_locations = json.loads(scheduling_locations)
        except:
            scheduling_locations = []
    
    run_bcba = str(data.get('run_bcba', 'true')).lower() == 'true'
    
    # Handle File Upload
    rbt_csv = None
    scheduling_csv = None

    if file:
        filename = f"custom_upload_{int(time.time())}.csv"
        path = os.path.join(RBT_DOWNLOADS, filename)
        file.save(path)
        print(Fore.GREEN + f">>> [API] Saved custom upload to {path} (Type: {file_type})")
        
        if file_type == 'rbt':
            rbt_csv = path
            # If user uploaded RBT CSV, they probably ONLY want to run RBT
            run_rbt = True
            run_scheduling = False
        elif file_type == 'scheduling':
            scheduling_csv = path
            run_rbt = False
            run_scheduling = True
        else:
            # Fallback
            run_rbt = True
            run_scheduling = True
    else:
        # Support for new custom run payload, fallback to old 'locations' array
        if 'rbt_locations' in data or 'scheduling_locations' in data or 'run_bcba' in data:
            run_rbt = data.get('run_rbt', len(rbt_locations) > 0)
            run_scheduling = data.get('run_scheduling', len(scheduling_locations) > 0)
        else:
            run_rbt = True
            run_scheduling = True
            run_bcba = True

    threading.Thread(target=controller.start_full_concurrent_audit, kwargs={
        'target_locations': rbt_locations,
        'scheduling_locations': scheduling_locations,
        'run_bcba': run_bcba,
        'run_rbt': run_rbt,
        'run_scheduling': run_scheduling,
        'rbt_csv': rbt_csv,
        'scheduling_csv': scheduling_csv
    }).start()
    return jsonify({"status": "started_all"})

@app.route('/')
def index():
    # Collect unique sites from SITE_MANAGERS and the controller mapping
    all_sites = set(SITE_MANAGERS.keys())
    if 'controller' in globals() and hasattr(controller, 'mapping'):
        for v in controller.mapping.values():
            if isinstance(v, dict):
                s = v.get('site')
                if s: all_sites.add(s)
                else: all_sites.add("Unknown")

    sites = sorted(list(all_sites))
    print(f">>> UI Dashboard requested. Populating {len(sites)} locations: {sites}")

    site_options = "".join([f'<option value="{s}">{s}</option>' for s in sites])
    rbt_checkboxes = "".join([f'<label><input type="checkbox" class="rbt-cb" value="{s}" checked> {s}</label>' for s in sites])
    sched_checkboxes = "".join([f'<label><input type="checkbox" class="sched-cb" value="{s}" checked> {s}</label>' for s in sites])
    backup_checkboxes = "".join([f'<label><input type="checkbox" class="backup-cb" value="{s}" checked> {s}</label>' for s in sites])

    return render_template_string("""
    <!DOCTYPE html>
    <html lang="en">
    <head>
        <meta charset="UTF-8">
        <title>Unified Audit Command Center</title>
        <style>
            body { font-family: 'Segoe UI', sans-serif; background: #0f172a; color: white; margin: 0; display: flex; flex-direction: column; height: 100vh; }
            .nav-bar { background: #1e293b; padding: 0 20px; display: flex; align-items: center; height: 60px; border-bottom: 1px solid #334155; justify-content: space-between; }
            .nav-left { display: flex; align-items: center; height: 100%; }
            .nav-title { font-weight: bold; margin-right: 30px; color: #60a5fa; }
            .nav-tabs { display: flex; gap: 5px; height: 100%; }
            .tab {
                padding: 0 20px; display: flex; align-items: center; cursor: pointer; color: #94a3b8; font-size: 0.9rem; border-bottom: 3px solid transparent; transition: all 0.2s;
                text-decoration: none;
            }
            .tab:hover { background: rgba(255,255,255,0.05); color: white; }
            .tab.active { color: white; border-bottom-color: #60a5fa; background: rgba(255,255,255,0.02); }

            .btn-all { background: #22c55e; color: black; border: none; padding: 6px 15px; border-radius: 4px; font-weight: bold; cursor: pointer; font-size: 0.8rem; transition: opacity 0.2s; height: 32px; display: flex; align-items: center; justify-content: center; }
            .btn-all:hover { opacity: 0.8; }
            .btn-all:active { transform: scale(0.98); }

            .content-area { flex: 1; position: relative; }
            iframe { width: 100%; height: 100%; border: none; position: absolute; top: 0; left: 0; display: none; }
            iframe.active { display: block; }
            @keyframes slideIn { from { transform: translateY(100%); opacity:0; } to { transform: translateY(0); opacity:1; } }

            .form-control { background:#0f172a; border:1px solid #334155; color:white; font-size:0.7rem; border-radius:4px; padding:2px 5px; }

            /* Modal Styles */
            .modal-overlay { display: none; position: fixed; top: 0; left: 0; right: 0; bottom: 0; background: rgba(0,0,0,0.7); z-index: 2000; align-items: center; justify-content: center; }
            .modal-content { background: #1e293b; border: 1px solid #334155; border-radius: 8px; width: 600px; max-width: 90%; padding: 20px; box-shadow: 0 10px 25px rgba(0,0,0,0.5); }
            .modal-header { font-size: 1.2rem; font-weight: bold; margin-bottom: 15px; border-bottom: 1px solid #334155; padding-bottom: 10px; display: flex; justify-content: space-between; align-items: center; }
            .close-btn { cursor: pointer; color: #94a3b8; font-size: 1.5rem; line-height: 1; }
            .close-btn:hover { color: white; }
            .modal-section { margin-bottom: 15px; background: #0f172a; padding: 10px; border-radius: 6px; border: 1px solid #334155; }
            .modal-section-title { font-size: 0.85rem; font-weight: bold; color: #60a5fa; margin-bottom: 8px; display: flex; justify-content: space-between; align-items: center;}
            .checkbox-grid { display: grid; grid-template-columns: repeat(auto-fill, minmax(130px, 1fr)); gap: 8px; }
            .checkbox-grid label { font-size: 0.8rem; display: flex; align-items: center; gap: 5px; cursor: pointer; color: #e2e8f0; }
            .checkbox-grid label:hover { color: white; }
            
            .select-all-link { font-size: 0.7rem; color: #94a3b8; cursor: pointer; text-decoration: underline; }
            .select-all-link:hover { color: white; }
        </style>
    </head>
    <body>
        <div class="nav-bar">
            <div class="nav-left">
                <div class="nav-title">OTA AUDIT v2.1</div>
                <div class="nav-tabs">
                    <a class="tab active" onclick="switchTab('bcba', this)">BCBA</a>
                    <a class="tab" onclick="switchTab('rbt', this)">RBT</a>
                    <a class="tab" onclick="switchTab('scheduling', this)">Scheduling</a>
                    <a class="tab" onclick="switchTab('analytics', this)">📈 Analytics</a>
                    <a class="tab" onclick="switchTab('history', this)">📜 History</a>
                    <a class="tab" onclick="switchTab('settings', this)">⚙️ Settings</a>
                    <a class="tab" onclick="switchTab('logs', this)">Logs</a>
                </div>
            </div>
            <div style="display:flex; align-items:center; gap:20px;">
                <div style="display:flex; flex-direction:column; align-items:flex-end;">
                    <div style="font-size:0.6rem; color:#94a3b8; font-weight:700; margin-bottom:2px;">BACKUP REPORTS</div>
                    <div style="display:flex; gap:5px; align-items:center;">
                        <button class="btn-all" onclick="openBackupModal()" style="background:#eab308; padding:0 15px; font-size:0.7rem;">🗂️ GENERATE</button>
                    </div>
                </div>
                <div style="display:flex; flex-direction:column; align-items:flex-end;">
                    <div style="font-size:0.6rem; color:#94a3b8; font-weight:700; margin-bottom:2px;">AUDIT TYPE</div>
                    <div style="display:flex; gap:5px; align-items:center;">
                        <button class="btn-all" onclick="openModal()" style="background: #3b82f6; color: white;">⚙️ CUSTOM RUN</button>
                    </div>
                </div>
            </div>
        </div>

        <!-- Custom Run Modal -->
        <div class="modal-overlay" id="customRunModal">
            <div class="modal-content">
                <div class="modal-header">
                    <span>⚙️ Custom Audit Run</span>
                    <span class="close-btn" onclick="closeModal()">&times;</span>
                </div>
                
                <div class="modal-section" style="border-style: dashed; border-color: #3b82f6;">
                    <div class="modal-section-title">
                        <span>📁 Upload CSV (Bypass CentralReach Fetch)</span>
                    </div>
                    <input type="file" id="custom-csv" accept=".csv" style="display:none;" onchange="handleCustomFile(this)">
                    <div onclick="document.getElementById('custom-csv').click()" style="cursor:pointer; padding:15px; text-align:center; background:rgba(59, 130, 246, 0.1); border-radius:6px; border:1px dashed #3b82f6;">
                        <div id="csv-status" style="font-size:0.8rem; color:#94a3b8;">Click to upload CSV (Scheduling or RBT)</div>
                        <div id="csv-filename" style="font-size:0.9rem; font-weight:bold; margin-top:5px; color:#60a5fa;"></div>
                    </div>
                </div>

                <div class="modal-section">
                    <div class="modal-section-title">
                        <span>BCBA Audit</span>
                    </div>
                    <div class="checkbox-grid" style="margin-bottom: 10px;">
                        <label><input type="checkbox" id="run-bcba" checked> Enable BCBA Audit</label>
                    </div>
                    
                    <div style="font-size: 0.8rem; color: #94a3b8; margin-bottom: 5px; display: flex; justify-content: space-between; align-items: center;">
                        <span>Paste Billing IDs (one per line) to skip harvesting:</span>
                        <input type="file" id="bcba-file-upload" accept=".txt,.csv" style="display: none;" onchange="handleBcbaFileUpload(event)">
                        <button class="btn-all" onclick="document.getElementById('bcba-file-upload').click()" style="background: transparent; border: 1px solid #3b82f6; color: #3b82f6; font-size: 0.65rem; height: 22px; padding: 0 8px;">Upload File</button>
                    </div>
                    <textarea id="bcba-ids-input" rows="4" style="width: 100%; background: #0b0f1a; border: 1px solid #334155; color: white; border-radius: 4px; padding: 8px; font-family: monospace; box-sizing: border-box;" placeholder="e.g. 4726167&#10;4726168"></textarea>
                </div>

                <div class="modal-section">
                    <div class="modal-section-title">
                        <span>Scheduling Audit Locations</span>
                        <span class="select-all-link" onclick="toggleGroup('sched-cb')">Toggle All</span>
                    </div>
                    <div class="checkbox-grid">
                        {{ sched_checkboxes|safe }}
                    </div>
                </div>

                <div class="modal-section">
                    <div class="modal-section-title">
                        <span>RBT Audit Locations</span>
                        <span class="select-all-link" onclick="toggleGroup('rbt-cb')">Toggle All</span>
                    </div>
                    <div class="checkbox-grid">
                        {{ rbt_checkboxes|safe }}
                    </div>
                </div>

                <div style="display: flex; justify-content: flex-end; gap: 10px; margin-top: 20px;">
                    <button class="btn-all" style="background: transparent; border: 1px solid #64748b; color: white;" onclick="closeModal()">Cancel</button>
                    <button class="btn-all" onclick="startCustomAudit()">🚀 START CUSTOM AUDIT</button>
                </div>
            </div>
        </div>

        <!-- Backup Report Modal -->
        <div class="modal-overlay" id="backupReportModal">
            <div class="modal-content">
                <div class="modal-header">
                    <span>🗂️ Generate Backup Reports</span>
                    <span class="close-btn" onclick="closeBackupModal()">&times;</span>
                </div>
                
                <div class="modal-section">
                    <div class="modal-section-title">
                        <span>Report Data Source</span>
                    </div>
                    <div class="checkbox-grid" style="margin-bottom: 15px;">
                        <label><input type="radio" name="backup-source" value="live" onclick="toggleBackupDates()" checked> Current Live Data</label>
                        <label><input type="radio" name="backup-source" value="history" onclick="toggleBackupDates()"> Historical Date Range</label>
                    </div>

                    <div id="backup-date-container" style="display: none; background: rgba(0,0,0,0.2); padding: 10px; border-radius: 6px; border: 1px solid #334155; margin-bottom: 15px;">
                        <div style="font-size: 0.8rem; color: #94a3b8; margin-bottom: 5px;">Select a date range to retrieve and combine past reports:</div>
                        <div style="display: flex; gap: 10px;">
                            <div style="flex: 1;">
                                <div style="font-size: 0.7rem; color: #64748b; margin-bottom: 3px;">Start Date</div>
                                <input type="date" id="backup-date-start" style="width: 100%; background: #0b0f1a; border: 1px solid #334155; color: white; border-radius: 4px; padding: 8px; box-sizing: border-box; font-family: monospace;">
                            </div>
                            <div style="flex: 1;">
                                <div style="font-size: 0.7rem; color: #64748b; margin-bottom: 3px;">End Date</div>
                                <input type="date" id="backup-date-end" style="width: 100%; background: #0b0f1a; border: 1px solid #334155; color: white; border-radius: 4px; padding: 8px; box-sizing: border-box; font-family: monospace;">
                            </div>
                        </div>
                    </div>
                    
                    <div class="modal-section-title">
                        <span>Select Locations</span>
                        <span class="select-all-link" onclick="toggleGroup('backup-cb')">Toggle All</span>
                    </div>
                    <div class="checkbox-grid" style="margin-bottom: 15px;">
                        {{ backup_checkboxes|safe }}
                    </div>

                    <div class="modal-section-title">
                        <span>Include Reports</span>
                    </div>
                    <div class="checkbox-grid" style="margin-bottom: 15px;">
                        <label><input type="checkbox" id="backup-bcba" checked> BCBA Audit</label>
                        <label><input type="checkbox" id="backup-rbt" checked> RBT Audit</label>
                        <label><input type="checkbox" id="backup-sched" checked> Scheduling Audit</label>
                    </div>

                    <div class="modal-section-title">
                        <span>Delivery Method</span>
                    </div>
                    <div class="checkbox-grid" style="margin-bottom: 15px;">
                        <label><input type="radio" name="backup-delivery" value="default" onclick="document.getElementById('backup-custom-email').style.display='none'" checked> Default Lists (Site Managers & Admins)</label>
                        <label><input type="radio" name="backup-delivery" value="custom" onclick="document.getElementById('backup-custom-email').style.display='block'"> Custom Email Address</label>
                    </div>
                    <input type="email" id="backup-custom-email" placeholder="Enter custom email address" style="display: none; width: 100%; background: #0b0f1a; border: 1px solid #334155; color: white; border-radius: 4px; padding: 8px; box-sizing: border-box; font-family: monospace;">
                </div>

                <div style="display: flex; justify-content: flex-end; gap: 10px; margin-top: 20px;">
                    <button class="btn-all" style="background: transparent; border: 1px solid #64748b; color: white;" onclick="closeBackupModal()">Cancel</button>
                    <button class="btn-all" onclick="sendBackupReports()" style="background:#eab308; color:black;">⚠️ SEND BACKUP</button>
                </div>
            </div>
        </div>

        <div class="content-area">
            <iframe id="frame-bcba" src="/view/bcba" class="active"></iframe>
            <iframe id="frame-rbt" src="/view/rbt"></iframe>
            <iframe id="frame-scheduling" src="/view/scheduling"></iframe>
            <iframe id="frame-analytics" src="/view/analytics"></iframe>
            <iframe id="frame-history" src="/view/history"></iframe>
            <iframe id="frame-settings" src="/view/settings"></iframe>
            <iframe id="frame-logs" src="/view/logs"></iframe>
        </div>
        <script>
            let uploadedFileType = null;
            let uploadedFileContent = null; // New: Store the raw CSV text
            let uploadedFileName = null;    // New: Store the file name

            async function handleBcbaFileUpload(event) {
                const file = event.target.files[0];
                if (!file) return;
                const reader = new FileReader();
                reader.onload = function(e) {
                    const text = e.target.result;
                    // Split by whitespace or commas
                    const cleaned = text.split(/[\\s,]+/).map(s => s.trim()).filter(s => s.length > 0).join(`\\n`);
                    document.getElementById('bcba-ids-input').value = cleaned;
                };
                reader.readAsText(file);
            }

            function openModal() { document.getElementById('customRunModal').style.display = 'flex'; }
            function closeModal() { document.getElementById('customRunModal').style.display = 'none'; }
            
            function openBackupModal() { 
                document.getElementById('backupReportModal').style.display = 'flex'; 
                const today = new Date().toISOString().split('T')[0];
                if (!document.getElementById('backup-date-end').value) {
                    document.getElementById('backup-date-end').value = today;
                }
                if (!document.getElementById('backup-date-start').value) {
                    document.getElementById('backup-date-start').value = today;
                }
            }
            function closeBackupModal() { document.getElementById('backupReportModal').style.display = 'none'; }

            window.toggleBackupDates = function() {
                const source = document.querySelector('input[name="backup-source"]:checked').value;
                const container = document.getElementById('backup-date-container');
                container.style.display = source === 'history' ? 'block' : 'none';
            };

            function sendBackupReports() {
                const source = document.querySelector('input[name="backup-source"]:checked').value;
                const startDate = document.getElementById('backup-date-start') ? document.getElementById('backup-date-start').value : null;
                const endDate = document.getElementById('backup-date-end') ? document.getElementById('backup-date-end').value : null;
                
                const bcba = document.getElementById('backup-bcba').checked;
                const rbt = document.getElementById('backup-rbt').checked;
                const sched = document.getElementById('backup-sched').checked;
                const locs = Array.from(document.querySelectorAll('.backup-cb:checked')).map(cb => cb.value);
                
                const delivery = document.querySelector('input[name="backup-delivery"]:checked').value;
                const customEmail = document.getElementById('backup-custom-email').value.trim();

                if (source === 'history' && (!startDate || !endDate)) {
                    return alert('Please select both a start and end date.');
                }
                if (delivery === 'custom' && !customEmail) {
                    return alert('Please enter a valid custom email address.');
                }

                closeBackupModal();
                showToast("Generating Backup Reports...", "#3b82f6");

                fetch('/api/backup_reports', {
                    method: 'POST',
                    headers: {'Content-Type': 'application/json'},
                    body: JSON.stringify({
                        source: source,
                        start_date: startDate,
                        end_date: endDate,
                        run_bcba: bcba,
                        run_rbt: rbt,
                        run_scheduling: sched,
                        locations: locs,
                        custom_email: delivery === 'custom' ? customEmail : null
                    })
                })
                .then(res => res.json())
                .then(data => showToast(data.msg, data.status === 'success' ? '#22c55e' : '#ef4444'))
                .catch(e => showToast("⚠️ Network Error. Check console.", "#ef4444"));
            }
            
            async function handleCustomFile(input) {
                const file = input.files[0];
                if (!file) return;

                uploadedFileName = file.name;
                document.getElementById('csv-filename').innerText = file.name;
                document.getElementById('csv-status').innerText = "Analyzing file...";

                const reader = new FileReader();
                reader.onload = function(e) {
                    const text = e.target.result;
                    uploadedFileContent = text; // Save the raw text to send in JSON
                    // Split by actual newline characters only
                    const lines = text.split(/[\\r\\n]+/);
                    if (lines.length > 0) {
                        const headers = lines[0].toLowerCase().split(',');
                        
                        const firstHeader = headers[0].replace(/"/g, '').trim();
                        
                        const isScheduling = firstHeader.startsWith('cou') || firstHeader.startsWith('event');
                        const isRBT = firstHeader.startsWith('id') || firstHeader.startsWith('billing');

                        if (isScheduling) {
                            uploadedFileType = 'scheduling';
                            document.getElementById('csv-status').innerText = "Detected: Scheduling Audit CSV";
                            document.querySelectorAll('.rbt-cb').forEach(cb => { cb.disabled = true; cb.parentElement.style.opacity = '0.3'; cb.checked = false; });
                            document.querySelectorAll('.sched-cb').forEach(cb => { cb.disabled = false; cb.parentElement.style.opacity = '1'; });
                            document.getElementById('run-bcba').disabled = true;
                            document.getElementById('run-bcba').parentElement.style.opacity = '0.3';
                            document.getElementById('run-bcba').checked = false;
                        } else if (isRBT) {
                            uploadedFileType = 'rbt';
                            document.getElementById('csv-status').innerText = "Detected: RBT Audit CSV";
                            document.querySelectorAll('.sched-cb').forEach(cb => { cb.disabled = true; cb.parentElement.style.opacity = '0.3'; cb.checked = false; });
                            document.querySelectorAll('.rbt-cb').forEach(cb => { cb.disabled = false; cb.parentElement.style.opacity = '1'; });
                            document.getElementById('run-bcba').disabled = true;
                            document.getElementById('run-bcba').parentElement.style.opacity = '0.3';
                            document.getElementById('run-bcba').checked = false;
                        } else {
                            uploadedFileType = null;
                            document.getElementById('csv-status').innerText = "Unknown format. Headers: " + headers.slice(0, 3).join(',');
                            document.querySelectorAll('.rbt-cb, .sched-cb, #run-bcba').forEach(cb => { cb.disabled = false; cb.parentElement.style.opacity = '1'; });
                        }
                    }
                };
                reader.readAsText(file);
            }

            function toggleGroup(className) {
                const cbs = document.querySelectorAll('.' + className);
                const allChecked = Array.from(cbs).every(cb => cb.checked);
                cbs.forEach(cb => { if(!cb.disabled) cb.checked = !allChecked; });
            }

            function switchTab(id, el) {
                document.querySelectorAll('.tab').forEach(t => t.classList.remove('active'));
                el.classList.add('active');
                document.querySelectorAll('iframe').forEach(f => f.classList.remove('active'));
                document.getElementById('frame-' + id).classList.add('active');
            }
            
            function startCustomAudit() {
                const rbtLocs = Array.from(document.querySelectorAll('.rbt-cb:checked')).map(cb => cb.value);
                const schedLocs = Array.from(document.querySelectorAll('.sched-cb:checked')).map(cb => cb.value);
                const runBcba = document.getElementById('run-bcba').checked;
                const fileInput = document.getElementById('custom-csv');
                const bcbaIds = document.getElementById('bcba-ids-input').value;

                closeModal();

                const formData = new FormData();
                if (fileInput && fileInput.files[0]) {
                    formData.append('file', fileInput.files[0]);
                    formData.append('file_type', uploadedFileType);
                }
                // Stringify the arrays so they arrive as strings that can be JSON.parsed on the server
                formData.append('rbt_locations', JSON.stringify(rbtLocs));
                formData.append('scheduling_locations', JSON.stringify(schedLocs));
                formData.append('run_bcba', runBcba.toString());
                formData.append('bcba_ids', bcbaIds);

                fetch('/api/start_all', {
                    method: 'POST',
                    body: formData // Do NOT set Content-Type header; browser sets it automatically for FormData
                })
                .then(res => {
                    if (res.ok) showToast("🚀 Custom Audit Started", "#22c55e");
                    else showToast("❌ Failed to start audit", "#ef4444");
                })
                .catch(e => showToast("⚠️ Network Error. Check console.", "#ef4444"));
            }

            function forceReport() {
                const type = document.getElementById('forceType').value;
                const loc = document.getElementById('forceLoc').value;
                if(confirm("Confirm: Generate and Email current report data immediately?")) {
                    fetch('/api/force_report', {
                        method: 'POST',
                        headers: {'Content-Type': 'application/json'},
                        body: JSON.stringify({type: type, location: loc})
                    })
                    .then(r => r.json())
                    .then(d => showToast(d.msg, d.status==='success'?'#22c55e':'#ef4444'));
                }
            }
            function showToast(msg, color) {
                const toast = document.createElement('div');
                toast.innerText = msg;
                toast.style.cssText = `position:fixed; bottom:20px; right:20px; background:${color}; color:black; padding:12px 20px; border-radius:8px; font-weight:bold; box-shadow:0 4px 12px rgba(0,0,0,0.3); z-index:9999; animation: slideIn 0.3s forwards;`;
                document.body.appendChild(toast);
                setTimeout(() => toast.remove(), 3000);
            }
        </script>
    </body>
    </html>
    """, site_options=site_options, rbt_checkboxes=rbt_checkboxes, sched_checkboxes=sched_checkboxes, backup_checkboxes=backup_checkboxes)

def serve_modified_ui(template_name, replacements):
    try:
        path = os.path.join(SCRIPT_DIR, "templates", template_name)
        with open(path, 'r', encoding='utf-8') as f:
            content = f.read()
        for old, new in replacements.items():
            content = content.replace(old, new)
        return render_template_string(content)
    except Exception as e:
        return f"Error loading template: {e}"

@app.route('/view/bcba')
def view_bcba():
    # BCBA Logic -> Billing Audit UI
    replacements = {
        '"/stream"': '"/stream/bcba"',
        "'/api/start_cr'": "'/api/start_bcba'",
        "'/api/start_bcba'": "'/api/start_bcba'"
    }
    return serve_modified_ui("dashboard_bcba.html", replacements)

@app.route('/view/rbt')
def view_rbt():
    # RBT Logic -> Catalyst Command Center UI
    replacements = {
        '"/stream"': '"/stream/rbt"',
        "'/api/start_cr'": "'/api/start_all'",
        "'/api/start_catalyst'": "'/api/start_rbt'",
        "'/api/upload_ids'": "'/api/upload_ids_rbt'"
    }
    return serve_modified_ui("dashboard_rbt.html", replacements)

@app.route('/view/scheduling')
def view_scheduling():
    return render_template("dashboard_scheduling.html")

@app.route('/view/analytics')
def view_analytics():
    return render_template("dashboard_analytics.html")


@app.route('/view/settings')
def view_settings():
    # Read the current contents of the CSV for the emails section
    emails = []
    if os.path.exists(PROVIDER_EMAIL_FILE):
        try:
            emails_df = pd.read_csv(PROVIDER_EMAIL_FILE)
            emails_df['ProviderId'] = emails_df['ProviderId'].astype(str).apply(lambda x: x.split('.')[0] if '.' in x else x)
            for _, row in emails_df.iterrows():
                emails.append([
                    str(row.get('ProviderId', '')),
                    str(row.get('Email', '')),
                    str(row.get('FirstName', '')),
                    str(row.get('LastName', ''))
                ])
        except Exception as e:
            print(f">>> Error loading provider emails for settings: {e}")
    return render_template("dashboard_settings.html", emails=emails)

@app.route('/api/add_email', methods=['POST'])
def api_add_email():
    global PROVIDER_EMAILS
    try:
        data = request.json
        cr_id = str(data.get('cr_id', '')).strip()
        email = str(data.get('email', '')).strip()
        first_name = str(data.get('first_name', '')).strip()
        last_name = str(data.get('last_name', '')).strip()

        if not all([cr_id, email, first_name]):
            return jsonify({"status": "error", "error": "Missing required fields"}), 400

        # Append to CSV file, creating headers if the file doesn't exist yet
        file_exists = os.path.exists(PROVIDER_EMAIL_FILE)
        with open(PROVIDER_EMAIL_FILE, 'a', newline='', encoding='utf-8') as f:
            writer = csv.writer(f)
            if not file_exists:
                writer.writerow(['ProviderId', 'Email', 'FirstName', 'LastName'])
            writer.writerow([cr_id, email, first_name, last_name])

        # Update the in-memory dictionary so emails work immediately without restart
        PROVIDER_EMAILS[cr_id] = email

        return jsonify({"status": "success"})
    except Exception as e:
        return jsonify({"status": "error", "error": str(e)}), 500

@app.route('/api/add_skips', methods=['POST'])
def api_add_skips():
    data = request.json
    ids = data.get('ids', [])
    audit_type = data.get('type', 'rbt')

    if not ids:
        return jsonify({"error": "No IDs provided"}), 400

    try:
        import sqlite3
        db_name = "level1_skips_bcba.db" if audit_type == "bcba" else "level1_skips.db"
        db_path = os.path.join(BASE_FOLDER, db_name)

        conn = sqlite3.connect(db_path, timeout=60)
        c = conn.cursor()
        c.execute("CREATE TABLE IF NOT EXISTS level1_skips (id TEXT PRIMARY KEY)")

        added_count = 0
        for item_id in ids:
            clean_id = str(item_id).replace("billing-grid-row-", "").strip()
            if clean_id.isdigit():
                try:
                    c.execute("INSERT OR IGNORE INTO level1_skips (id) VALUES (?)", (clean_id,))
                    if c.rowcount > 0: added_count += 1
                except: pass

        conn.commit()
        conn.close()

        return jsonify({"status": "success", "msg": f"Successfully added {added_count} new IDs to the {audit_type.upper()} skip list. ({len(ids)} total processed)"})
    except Exception as e:
        return jsonify({"error": str(e)}), 500

@app.route('/api/start_scheduling', methods=['POST'])
def api_start_scheduling():
    threading.Thread(target=controller.start_scheduling_audit).start()
    return jsonify({"status": "Started Scheduling Audit"})

def _stream_start_index(history, from_param):
    """Return the history index to start streaming from.
    If from_param > 0 (AJAX replay was used), start right after loaded items.
    Otherwise fall back to the last 1000 items for a fresh connection."""
    from_idx = int(from_param) if from_param else 0
    if from_idx > 0:
        return max(0, from_idx)
    return max(0, len(history) - 1000)

@app.route('/stream/scheduling')
def stream_scheduling():
    from_param = request.args.get('from')  # Capture before entering generator (request context is torn down after)
    def events():
        if controller:
            def safe_dump(obj):
                return json.dumps(obj, default=lambda x: None if isinstance(x, float) and np.isnan(x) else str(x))

            hist_snapshot = controller.scheduling_history
            # Only replay history items not already loaded via AJAX
            start = _stream_start_index(hist_snapshot, from_param)
            for h in hist_snapshot[start:]: yield f"data: {safe_dump(h)}\n\n"
            current_idx = len(controller.scheduling_history)
            while True:
                hist_len = len(controller.scheduling_history)
                if hist_len > current_idx:
                    for i in range(current_idx, hist_len):
                        yield f"data: {safe_dump(controller.scheduling_history[i])}\n\n"
                    current_idx = hist_len
                elif hist_len < current_idx:
                    current_idx = hist_len
                time.sleep(0.5)
                yield ": keep-alive\n\n"
    return Response(events(), mimetype="text/event-stream")



LOG_VIEW_HTML = """
<!DOCTYPE html>
<html lang="en">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>System Logs</title>
    <link href="https://fonts.googleapis.com/css2?family=JetBrains+Mono:wght@400;500&display=swap" rel="stylesheet">
    <style>
        body { font-family: 'JetBrains Mono', monospace; background: #0b0f1a; color: #f1f5f9; padding: 20px; font-size: 0.85rem; }
        .log-entry { margin-bottom: 4px; padding: 2px 0; border-bottom: 1px solid rgba(255,255,255,0.05); display: flex; gap: 10px; }
        .time { color: #64748b; min-width: 80px; }
        .msg { white-space: pre-wrap; word-break: break-all; }
        .type-info { color: #f1f5f9; }
        .type-warning { color: #fbbf24; }
        .type-error { color: #f87171; }
        .type-success { color: #4ade80; }

        #controls { position: fixed; top: 0; left: 0; right: 0; background: #161e2d; padding: 10px; border-bottom: 1px solid #334155; display: flex; gap: 10px; z-index: 100; align-items: center; }
        #logs { margin-top: 50px; }
        input { background: #0b0f1a; border: 1px solid #334155; color: white; padding: 5px; border-radius: 4px; font-family: inherit; }
        button { background: #3b82f6; color: white; border: none; padding: 5px 10px; border-radius: 4px; cursor: pointer; }
        button:hover { opacity: 0.9; }
    </style>
</head>
<body>
    <div id="controls">
        <span style="font-weight:bold; color:#60a5fa;">SYSTEM LOGS</span>
        <input type="text" id="filter" placeholder="Filter logs..." onkeyup="applyFilter()">
        <button onclick="toggleAutoScroll()" id="scrollBtn">Auto-Scroll: ON</button>
        <button onclick="copyLogs()">Copy Logs</button>
        <button onclick="downloadLogs()">Download Logs</button>
        <button onclick="clearView()">Clear View</button>
        <span id="status" style="font-size:0.7rem; color:#64748b; margin-left:auto;">Connecting...</span>
    </div>
    <div id="logs"></div>

    <script>
        let autoScroll = true;
        const logsDiv = document.getElementById('logs');
        const filterInput = document.getElementById('filter');
        const statusSpan = document.getElementById('status');

        function toggleAutoScroll() {
            autoScroll = !autoScroll;
            document.getElementById('scrollBtn').innerText = "Auto-Scroll: " + (autoScroll ? "ON" : "OFF");
        }

        function clearView() {
            logsDiv.innerHTML = "";
        }

        function getVisibleLogsText() {
            const entries = document.getElementsByClassName('log-entry');
            let text = "";
            for (let el of entries) {
                if (el.style.display !== 'none') {
                    text += el.innerText + "\\n";
                }
            }
            return text;
        }

        function copyLogs() {
            const text = getVisibleLogsText();
            if (!text) return alert("No logs to copy.");
            navigator.clipboard.writeText(text).then(() => {
                alert("Logs copied to clipboard!");
            });
        }

        function downloadLogs() {
            const text = getVisibleLogsText();
            if (!text) return alert("No logs to download.");
            const blob = new Blob([text], { type: 'text/plain' });
            const url = window.URL.createObjectURL(blob);
            const a = document.createElement('a');
            a.href = url;
            a.download = "audit_logs_" + new Date().toISOString().slice(0,19).replace(/:/g, '-') + ".txt";
            document.body.appendChild(a);
            a.click();
            window.URL.revokeObjectURL(url);
            document.body.removeChild(a);
        }

        function applyFilter() {
            const term = filterInput.value.toLowerCase();
            const entries = document.getElementsByClassName('log-entry');
            for (let el of entries) {
                const text = el.innerText.toLowerCase();
                el.style.display = text.includes(term) ? 'flex' : 'none';
            }
        }

        const evtSource = new EventSource("/stream/logs");

        evtSource.onmessage = function(e) {
            const data = JSON.parse(e.data);
            const div = document.createElement('div');
            div.className = 'log-entry';

            let typeClass = 'type-info';
            if (data.type) typeClass = 'type-' + data.type.toLowerCase();

            div.innerHTML = `<span class="time">${data.time}</span><span class="msg ${typeClass}">${data.msg}</span>`;

            const term = filterInput.value.toLowerCase();
            if (term && !div.innerText.toLowerCase().includes(term)) {
                div.style.display = 'none';
            }

            logsDiv.appendChild(div);

            if (autoScroll) window.scrollTo(0, document.body.scrollHeight);
        };

        evtSource.onopen = () => statusSpan.innerText = "Connected";
        evtSource.onerror = () => statusSpan.innerText = "Reconnecting...";
    </script>
</body>
</html>
"""



@app.route('/view/logs')
def view_logs():
    return render_template_string(LOG_VIEW_HTML)

@app.route('/stream/logs')
def stream_logs():
    def events():
        if controller:
            def safe_dump(obj):
                return json.dumps(obj, default=lambda x: None if isinstance(x, float) and np.isnan(x) else str(x))

            # Yield history (capped at 3000 for UI performance)
            recent_history = controller.full_log_history[-3000:]
            for h in recent_history: yield f"data: {safe_dump(h)}\n\n"
            current_idx = len(controller.full_log_history)

            while True:
                hist_len = len(controller.full_log_history)
                if hist_len > current_idx:
                    for i in range(current_idx, hist_len):
                        yield f"data: {safe_dump(controller.full_log_history[i])}\n\n"
                    current_idx = hist_len
                elif hist_len < current_idx:
                    current_idx = hist_len
                time.sleep(0.5)
                yield ": keep-alive\n\n"
    return Response(events(), mimetype="text/event-stream")

@app.route('/view/history')
def view_history():
    return render_template("dashboard_history.html")

@app.route('/api/history/list')
def api_history_list():
    try:
        all_files = glob.glob(os.path.join(HISTORY_DIR, "*.json"))
        # Sort by modification time (newest first)
        all_files.sort(key=os.path.getmtime, reverse=True)
        
        valid_files = []
        for fpath in all_files:
            try:
                # Quickly check if file has any RBT extracted data
                with open(fpath, 'r') as f:
                    data = json.load(f)
                    rbt_logs = data.get('rbt', [])
                    if any(isinstance(x, dict) and x.get('extracted') for x in rbt_logs):
                        valid_files.append(os.path.basename(fpath))
            except:
                pass # Skip corrupted files
                
        return jsonify({"files": valid_files})
    except Exception as e:
        return jsonify({"error": str(e)})

@app.route('/api/analytics/data')
def api_analytics_data():
    try:
        all_files = glob.glob(os.path.join(HISTORY_DIR, "*.json"))
        all_files.sort(key=os.path.getmtime, reverse=True)
        # Process the last 30 runs for analytics to prevent huge load times
        target_files = all_files[:30]
        
        risks = {1:0, 2:0, 3:0, 4:0, 5:0}
        rbts_failing = {}
        cpt_failing = {}
        cpt_total = {}
        total_records = 0
        passed_records = 0
        
        missing_emails = set()
        missing_ids = set()
        email_failures = set()

        # Freshly load active emails from file to ensure we don't report resolved issues
        active_provider_ids = set()
        if os.path.exists(PROVIDER_EMAIL_FILE):
            try:
                with open(PROVIDER_EMAIL_FILE, 'r', encoding='utf-8') as f:
                    for line in f.readlines()[1:]: # Skip header
                        if line.strip():
                            parts = re.split(r'[,\t]+', line.strip())
                            if len(parts) > 0:
                                pid = str(parts[0]).strip().split('.')[0] # Handle any floating point strings
                                active_provider_ids.add(pid)
            except: pass
        
        for fpath in target_files:
            try:
                with open(fpath, 'r', encoding='utf-8') as f:
                    raw_data = f.read()
                    raw_data = re.sub(r'\bNaN\b', 'null', raw_data)
                    data = json.loads(raw_data)
                    
                    # Track Email Failures from Full Log
                    for log in data.get('full_log', []):
                        if isinstance(log, dict) and log.get('msg'):
                            msg = log['msg']
                            if "[EMAIL] Failed to send" in msg:
                                email_failures.add(msg.replace(">>> [EMAIL] Failed to send to ", ""))
                    
                    # Extract Metrics from RBT Logs
                    rbt_logs = data.get('rbt', [])
                    for log in rbt_logs:
                        if isinstance(log, dict):
                            # Missing Emails are sometimes pushed directly as a specific type
                            if log.get('type') == 'missing_email':
                                prov_str = log.get('provider', 'Unknown')
                                # Extract ID from string like "Name (ID: 12345)"
                                match = re.search(r'ID:\s*(\d+)', prov_str)
                                if match:
                                    extracted_id = str(match.group(1)).strip()
                                    if extracted_id not in active_provider_ids and extracted_id not in PROVIDER_EMAILS:
                                        missing_emails.add(prov_str)
                                else:
                                    missing_emails.add(prov_str)
                                
                            if log.get('extracted'):
                                item = log['extracted']
                                risk = int(item.get('Risk_Level', 0))
                                provider = f"{item.get('ProviderFirstName', '')} {item.get('ProviderLastName', '')}".strip()
                                client = f"{item.get('ClientFirstName', '')} {item.get('ClientLastName', '')}".strip()
                                cpt = item.get('ProcedureCode', 'Unknown')
                                
                                # Track missing Client ID
                                client_id = str(item.get('ClientId', ''))
                                if not client_id or client_id.lower() == 'nan' or client_id == 'None':
                                    if client: missing_ids.add(client)
                                
                                # Track Missing Provider Email manually if the global flag wasn't pushed to this log
                                prov_id = str(item.get('ProviderId', '')).strip().split('.')[0]
                                if prov_id and prov_id not in active_provider_ids and prov_id not in PROVIDER_EMAILS:
                                    if provider: missing_emails.add(f"{provider} (ID: {prov_id})")
                                
                                total_records += 1
                                if risk <= 2: passed_records += 1
                                if 1 <= risk <= 5: risks[risk] += 1
                                
                                cpt_total[cpt] = cpt_total.get(cpt, 0) + 1
                                
                                if risk >= 4:
                                    if provider: rbts_failing[provider] = rbts_failing.get(provider, 0) + 1
                                    cpt_failing[cpt] = cpt_failing.get(cpt, 0) + 1
            except:
                pass
                
        # Sort RBTs
        top_rbts = sorted(rbts_failing.items(), key=lambda x: x[1], reverse=True)[:10]
        top_rbts_formatted = [{"name": r[0], "fails": r[1]} for r in top_rbts]
        
        # Format CPTs
        cpt_rates = []
        for cpt, total in cpt_total.items():
            fails = cpt_failing.get(cpt, 0)
            rate = round((fails / total) * 100, 1) if total > 0 else 0
            if fails > 0:
                cpt_rates.append({"code": cpt, "fails": fails, "rate": rate, "total": total})
                
        cpt_rates = sorted(cpt_rates, key=lambda x: x["fails"], reverse=True)[:15]
        
        health_score = round((passed_records / total_records) * 100, 1) if total_records > 0 else 100
        
        return jsonify({
            "risks": risks,
            "top_rbts": top_rbts_formatted,
            "cpt_rates": cpt_rates,
            "health_score": health_score,
            "total_records": total_records,
            "issues": {
                "missing_emails": list(missing_emails),
                "missing_ids": list(missing_ids),
                "email_failures": list(email_failures)
            }
        })
    except Exception as e:
        return jsonify({"error": str(e)})

@app.route('/api/history/load/<filename>')
def api_history_load(filename):
    try:
        # Security check: prevent directory traversal
        if ".." in filename or "/" in filename or "\\" in filename:
            return jsonify({"error": "Invalid filename"}), 400

        path = os.path.join(HISTORY_DIR, filename)
        if not os.path.exists(path):
            return jsonify({"error": "File not found"}), 404

        with open(path, 'r', encoding='utf-8') as f:
            raw_data = f.read()
            # Clean invalid NaN tokens natively outputted by Python json dump
            raw_data = re.sub(r'\bNaN\b', 'null', raw_data)
            data = json.loads(raw_data)
            
        return jsonify(data)
    except Exception as e:
        return jsonify({"error": str(e)})

@app.route('/api/history/download_report/<filename>')
def api_history_download(filename):
    try:
        if ".." in filename: return "Invalid filename", 400
        path = os.path.join(HISTORY_DIR, filename)

        with open(path, 'r') as f:
            data = json.load(f)

        # Extract RBT results for report generation
        # The history structure is {"rbt": [...], "bcba": [...]}
        # Each item in "rbt" is a log dict like {'msg': '...', 'extracted': {...}}
        # We need to extract the 'extracted' dicts

        rbt_logs = data.get('rbt', [])
        results = [x['extracted'] for x in rbt_logs if isinstance(x, dict) and x.get('extracted')]

        if not results:
            return "No RBT data found in this session.", 404

        # Generate Temp Excel
        temp_file = os.path.join(RBT_FOLDER, f"REGEN_{filename.replace('.json', '.xlsx')}")

        # Reuse existing report logic (simplified)
        df = pd.DataFrame(results)
        if 'Risk_Level' in df.columns:
            df['Risk_Level'] = pd.to_numeric(df['Risk_Level'], errors='coerce').fillna(0).astype(int)
            df.sort_values(by='Risk_Level', ascending=False, inplace=True)

        df.to_excel(temp_file, index=False)

        return send_from_directory(RBT_FOLDER, os.path.basename(temp_file), as_attachment=True)

    except Exception as e:
        return str(e), 500

@app.route('/api/history/export_filtered', methods=['POST'])
def api_export_filtered():
    try:
        data = request.get_json(force=True, silent=True)
        if data is None:
            return jsonify({"status": "error", "msg": "Invalid or empty JSON payload. The server could not parse the request."})
            
        method = data.get('method')
        email = data.get('email')
        filename = data.get('filename', 'Filtered_Archive.json').replace('.json', '')
        
        rbt_data = data.get('rbt', [])
        sched_data = data.get('sched', [])
        bcba_data = data.get('bcba', [])

        if not rbt_data and not sched_data and not bcba_data:
            return jsonify({"status": "error", "msg": "No data to export."})

        # Generate Temp Excel with multiple sheets
        temp_file = os.path.join(RBT_FOLDER, f"FILTERED_{filename}.xlsx")
        
        with pd.ExcelWriter(temp_file, engine='openpyxl') as writer:
            if rbt_data:
                df = pd.DataFrame(rbt_data)
                if 'Risk_Level' in df.columns:
                    df['Risk_Level'] = pd.to_numeric(df['Risk_Level'], errors='coerce').fillna(0).astype(int)
                    df.sort_values(by='Risk_Level', ascending=False, inplace=True)
                df.to_excel(writer, sheet_name='RBT Audit', index=False)
                
            if sched_data:
                df = pd.DataFrame(sched_data)
                if 'AI_Risk' in df.columns:
                    df['AI_Risk'] = pd.to_numeric(df['AI_Risk'], errors='coerce').fillna(0).astype(int)
                    df.sort_values(by='AI_Risk', ascending=False, inplace=True)
                df.to_excel(writer, sheet_name='Scheduling Audit', index=False)
                
            if bcba_data:
                df = pd.DataFrame(bcba_data)
                if 'Risk_Score' in df.columns:
                    df['Risk_Score'] = pd.to_numeric(df['Risk_Score'], errors='coerce').fillna(0).astype(int)
                    df.sort_values(by='Risk_Score', ascending=False, inplace=True)
                df.to_excel(writer, sheet_name='BCBA Audit', index=False)

        if method == 'download':
            # Create a simple download route if it doesn't exist, or we can use an existing one
            # Actually, we can return a URL to a route that serves from RBT_FOLDER
            return jsonify({"status": "success", "url": f"/api/download_temp/{os.path.basename(temp_file)}"})
            
        elif method == 'email':
            if not email: return jsonify({"status": "error", "msg": "No email provided."})
            
            # Prepare Email Task
            msg = MIMEMultipart()
            msg['From'] = EMAIL_SENDER
            msg['To'] = email
            msg['Subject'] = f"Filtered Audit Report: {filename}"
            msg.attach(MIMEText(f"Attached is the filtered audit report generated from {filename}.\n\nTotal RBT Records: {len(rbt_data)}\nTotal Scheduling Records: {len(sched_data)}\nTotal BCBA Records: {len(bcba_data)}", 'plain'))
            
            with open(temp_file, "rb") as attachment:
                part = MIMEBase("application", "octet-stream")
                part.set_payload(attachment.read())
            encoders.encode_base64(part)
            part.add_header("Content-Disposition", f"attachment; filename= {os.path.basename(temp_file)}")
            msg.attach(part)
            
            PENDING_EMAIL_QUEUE.put({'recipients': [email], 'msg_string': msg.as_string()})
            return jsonify({"status": "success", "msg": f"Report queued for email to {email}"})

    except Exception as e:
        return jsonify({"status": "error", "msg": str(e)})

@app.route('/api/download_temp/<filename>')
def download_temp(filename):
    if ".." in filename: return "Invalid", 400
    return send_from_directory(RBT_FOLDER, filename, as_attachment=True)

@app.route('/stream/bcba')
def stream_bcba():
    def events():
        if controller:
            def safe_dump(obj):
                return json.dumps(obj, default=lambda x: None if isinstance(x, float) and np.isnan(x) else str(x))
            
            recent_history = controller.bcba_history[-1000:]
            for h in recent_history: yield f"data: {safe_dump(h)}\n\n"
            current_idx = len(controller.bcba_history)
            while True:
                hist_len = len(controller.bcba_history)
                if hist_len > current_idx:
                    for i in range(current_idx, hist_len):
                        yield f"data: {safe_dump(controller.bcba_history[i])}\n\n"
                    current_idx = hist_len
                elif hist_len < current_idx:
                    current_idx = hist_len
                time.sleep(0.5)
                yield ": keep-alive\n\n"
    return Response(events(), mimetype="text/event-stream")

@app.route('/stream/rbt')
def stream_rbt():
    from_param = request.args.get('from')  # Capture before entering generator (request context is torn down after)
    def events():
        if controller:
            def safe_dump(obj):
                return json.dumps(obj, default=lambda x: None if isinstance(x, float) and np.isnan(x) else str(x))

            hist_snapshot = controller.rbt_history
            # Only replay history items not already loaded via AJAX
            start = _stream_start_index(hist_snapshot, from_param)
            for h in hist_snapshot[start:]: yield f"data: {safe_dump(h)}\n\n"
            current_idx = len(controller.rbt_history)
            while True:
                hist_len = len(controller.rbt_history)
                if hist_len > current_idx:
                    for i in range(current_idx, hist_len):
                        yield f"data: {safe_dump(controller.rbt_history[i])}\n\n"
                    current_idx = hist_len
                elif hist_len < current_idx:
                    current_idx = hist_len
                time.sleep(0.5)
                yield ": keep-alive\n\n"
    return Response(events(), mimetype="text/event-stream")

@app.route('/api/toggle_test_mode', methods=['POST'])
def toggle_test_mode():
    global TEST_MODE
    TEST_MODE = not TEST_MODE
    status = "ENABLED" if TEST_MODE else "DISABLED"
    print(Fore.YELLOW + f">>> [API] Test Mode {status}")
    return jsonify({"status": status, "test_mode": TEST_MODE})

@app.route('/api/start_bcba', methods=['POST'])
def api_start_bcba():
    data = request.json or {}
    locations = data.get('locations', [])
    threading.Thread(target=controller.start_bcba_only, kwargs={'target_locations': locations}).start()
    return jsonify({"status": "started"})

@app.route('/api/start_rbt', methods=['POST'])
def api_start_rbt():
    data = request.json or {}
    locations = data.get('locations', [])
    threading.Thread(target=controller.start_rbt_only, kwargs={'target_locations': locations}).start()
    return jsonify({"status": "started"})

@app.route('/api/force_report', methods=['POST'])
def api_force_report():
    rtype = request.json.get('type', 'both')
    loc = request.json.get('location', 'all')
    success, msg = controller.force_report(rtype, target_location=loc)
    return jsonify({"status": "success" if success else "error", "msg": msg})

@app.route('/api/backup_reports', methods=['POST'])
def api_backup_reports():
    data = request.json
    source = data.get('source', 'history')
    start_date = data.get('start_date') 
    end_date = data.get('end_date')
    run_bcba = data.get('run_bcba', True)
    run_rbt = data.get('run_rbt', True)
    run_scheduling = data.get('run_scheduling', True)
    target_locations = data.get('locations', [])
    custom_email = data.get('custom_email')

    if source == 'history' and (not start_date or not end_date):
        return jsonify({"status": "error", "msg": "No date range provided."})

    def backup_task():
        try:
            aggregated_archive = {'bcba': [], 'rbt': [], 'scheduling': []}
            report_title_date = ""

            if source == 'live':
                global_log(Fore.CYAN + ">>> [BACKUP] Using current Live Session data...")
                aggregated_archive['bcba'] = controller.bcba_history
                aggregated_archive['rbt'] = controller.rbt_history
                aggregated_archive['scheduling'] = controller.scheduling_history
                report_title_date = datetime.now().strftime("%Y-%m-%d")
            else:
                global_log(Fore.CYAN + f">>> [BACKUP] Finding history between {start_date} and {end_date}...")
                s_dt = datetime.strptime(start_date, "%Y-%m-%d")
                e_dt = datetime.strptime(end_date, "%Y-%m-%d")

                # Fetch all json archives
                all_files = glob.glob(os.path.join(HISTORY_DIR, "*.json"))
                matched_files = []

                # We need to find files whose date falls within the range
                for fpath in all_files:
                    fname = os.path.basename(fpath)
                    try:
                        # Extract date part from filename e.g., Archive_2026-03-12_...
                        date_str = fname.replace('Archive_', '').split('_')[0]
                        f_dt = datetime.strptime(date_str, "%Y-%m-%d")
                        if s_dt <= f_dt <= e_dt:
                            matched_files.append(fpath)
                    except: pass

                if not matched_files:
                    global_log(Fore.RED + f">>> [BACKUP] No history found in range {start_date} to {end_date}.", "error")
                    return

                # Aggregate all
                for fpath in matched_files:
                    with open(fpath, 'r', encoding='utf-8') as f:
                        raw_data = f.read()
                        raw_data = re.sub(r'\bNaN\b', 'null', raw_data)
                        archive = json.loads(raw_data)
                        aggregated_archive['bcba'].extend(archive.get('bcba', []))
                        aggregated_archive['rbt'].extend(archive.get('rbt', []))
                        aggregated_archive['scheduling'].extend(archive.get('scheduling', []))

                report_title_date = f"{start_date}_to_{end_date}"

            # Temporarily set controller audit_date for accurate report titling
            original_date = getattr(controller, 'audit_date', None)
            controller.audit_date = report_title_date

            def filter_by_loc(results):
                if not target_locations: return results
                return [r for r in results if str(r.get('Ensora_Site', '')).strip() in target_locations]

            def deduplicate(results, id_key='Id'):
                seen = set()
                deduped = []
                for r in results:
                    rid = r.get(id_key)
                    if rid not in seen:
                        seen.add(rid)
                        deduped.append(r)
                return deduped

            if run_bcba and aggregated_archive.get('bcba'):
                results = [x['extracted'] for x in aggregated_archive['bcba'] if isinstance(x, dict) and x.get('extracted')]
                results = deduplicate(filter_by_loc(results), 'Entry_ID')
                if results:
                    global_log(Fore.CYAN + ">>> [BACKUP] Generating BCBA Backup Report...")
                    controller._save_bcba_report(results, finalize=True, custom_email=custom_email)

            if run_rbt and aggregated_archive.get('rbt'):
                results = [x['extracted'] for x in aggregated_archive['rbt'] if isinstance(x, dict) and x.get('extracted')]
                results = deduplicate(filter_by_loc(results), 'Id')
                if results:
                    global_log(Fore.CYAN + ">>> [BACKUP] Generating RBT Backup Report...")
                    original_history = controller.rbt_history
                    controller.rbt_history = aggregated_archive['rbt']
                    try:
                        controller._save_rbt_report(results, finalize=True, target_location="all", custom_email=custom_email)
                    finally:
                        controller.rbt_history = original_history

            if run_scheduling and aggregated_archive.get('scheduling'):
                results = [x['extracted'] for x in aggregated_archive['scheduling'] if isinstance(x, dict) and x.get('extracted')]
                results = deduplicate(filter_by_loc(results), 'Id')
                if results:
                    global_log(Fore.CYAN + ">>> [BACKUP] Generating Scheduling Backup Report...")
                    original_history = controller.scheduling_history
                    controller.scheduling_history = aggregated_archive['scheduling']
                    try:
                        controller._save_scheduling_report(custom_email=custom_email)
                    finally:
                        controller.scheduling_history = original_history

            # Restore audit_date
            if original_date: controller.audit_date = original_date

            global_log(Fore.GREEN + f">>> [BACKUP] Backup Reports for {report_title_date} generated and emailed.", "success")

        except Exception as e:
            global_log(Fore.RED + f">>> [BACKUP] Backup Report Error: {e}", "error")

    threading.Thread(target=backup_task).start()
    return jsonify({"status": "success", "msg": "Generating backup reports..."})
@app.route('/api/send_daily_reports', methods=['POST'])
def api_send_daily_reports():
    date_str = request.json.get('date', datetime.now().strftime('%Y-%m-%d'))
    def send_task():
        print(f">>> [API] Triggered manual email dispatch for {date_str}...")
        res = send_daily_reports(date_str)
        print(f">>> [API] Dispatch result: {res}")

    threading.Thread(target=send_task).start()
    return jsonify({"status": "started", "msg": f"Sending pending emails for {date_str} in background."})

@app.route('/api/upload_ids_bcba', methods=['POST'])
def upload_ids_bcba():
    if 'file' not in request.files: return jsonify({"status": "error", "msg": "No file"})
    f = request.files['file']
    try:
        ids = []
        if f.filename.endswith('.txt'):
            ids = [x.strip() for x in re.split(r'[,\s\n]+', f.read().decode('utf-8')) if x.strip()]
        elif f.filename.endswith('.xlsx'):
            df = pd.read_excel(f)
            col = 'Id' if 'Id' in df.columns else df.columns[0]
            ids = df[col].dropna().astype(str).tolist()

        # Clean
        ids = [x.replace("billing-grid-row-", "").strip() for x in ids if x.strip().isdigit()]
        ids = list(set(ids))

        q_path = os.path.join(BCBA_FOLDER, "audit_queue.json")
        with open(q_path, 'w') as qf: json.dump(ids, qf)

        return jsonify({"status": "success", "msg": f"Loaded {len(ids)} IDs. Click Start."})
    except Exception as e: return jsonify({"status": "error", "msg": str(e)})

@app.route('/api/upload_csv_rbt', methods=['POST'])
def upload_csv_rbt():
    if 'file' not in request.files: return jsonify({"status": "error", "msg": "No file"})
    f = request.files['file']
    path = os.path.join(RBT_DOWNLOADS, "manual_upload.csv")
    f.save(path)

    # Process in background
    threading.Thread(target=controller.process_rbt_file, args=(path,)).start()
    return jsonify({"msg": "CSV Uploaded. Processing started..."})

@app.route('/api/download_live')
def download_live_report():
    try:
        # Check for RBT Live Report
        live_path = os.path.join(RBT_FOLDER, "LIVE_RBT_REPORT.xlsx")
        if os.path.exists(live_path):
            return send_from_directory(RBT_FOLDER, "LIVE_RBT_REPORT.xlsx", as_attachment=True)
        return "No live report available yet.", 404
    except Exception as e: return str(e), 500

@app.route('/api/clear_session', methods=['POST'])
def clear_session():
    # Clear in-memory history
    controller.bcba_history = []
    controller.rbt_history = []
    controller.scheduling_history = []
    controller.full_log_history = []
    # Reset Audit Lock (Emergency)
    controller.is_auditing = False

    # Clear queues (by reading them out)
    while not controller.bcba_queue.empty(): controller.bcba_queue.get()
    while not controller.rbt_queue.empty(): controller.rbt_queue.get()
    while not controller.scheduling_queue.empty(): controller.scheduling_queue.get()
    return jsonify({"status": "cleared"})

@app.route('/api/get_session_data')
def get_session_data():
    """Return all current session items for AJAX replay on page load.
    Accepts optional ?type=scheduling for the scheduling dashboard.
    Returns {items, total_rows, status, session_index} so the caller can
    connect the SSE stream at ?from=session_index to avoid duplicate data."""
    audit_type = request.args.get('type', 'rbt')
    if audit_type == 'scheduling':
        history = controller.scheduling_history if controller else []
        items = [h for h in history if isinstance(h, dict) and h.get('extracted')]
        return jsonify({
            'items': items,
            'total_rows': len(items),
            'status': 'AUDITING' if (controller and controller.is_auditing) else 'READY',
            'session_index': len(history)
        })
    history = controller.rbt_history if controller else []
    items = [h for h in history if isinstance(h, dict) and h.get('extracted')]
    # Derive total_rows from progress messages when available
    total_rows = 0
    for h in history:
        if isinstance(h, dict) and h.get('msg'):
            m = re.search(r'\[(\d+)/(\d+)\]', h['msg'])
            if m:
                total_rows = max(total_rows, int(m.group(2)))
    if not total_rows:
        total_rows = len(items)
    return jsonify({
        'items': items,
        'total_rows': total_rows,
        'status': 'AUDITING' if (controller and controller.is_auditing) else 'READY',
        'session_index': len(history)
    })

@app.route('/api/force_cleanup', methods=['POST'])
def force_cleanup_route():
    cleanup_browsers()
    return jsonify({"status": "Cleanup initiated"}), 200

@app.route('/api/reprocess_rbt', methods=['POST'])
def reprocess_rbt():
    if 'file' not in request.files: return jsonify({"status": "error", "msg": "No file"})
    f = request.files['file']
    path = os.path.join(RBT_DOWNLOADS, "reprocess_report.xlsx")
    f.save(path)

    # Process
    threading.Thread(target=controller.reprocess_existing_report, args=(path,)).start()
    return jsonify({"msg": "Reprocessing started for Missing/High Risk items..."})

@app.route('/api/system-status')
def system_status():
    return "ONLINE"

@app.route('/api/get_status')
def api_get_status():
    status = {
        "is_auditing": controller.is_auditing if controller else False,
        "last_run_date": getattr(controller, 'audit_date', None) if controller else None
    }
    # Fallback to file if controller doesn't have it loaded yet
    if not status["last_run_date"]:
        last_run_file = os.path.join(BASE_FOLDER, "scheduler_last_run.json")
        if os.path.exists(last_run_file):
            try:
                with open(last_run_file, 'r') as f:
                    data = json.load(f)
                    status["last_run_date"] = data.get('last_success_date')
            except: pass
    last_completion_date = None
    try:
        _db_path = os.path.join("Unified_Audit_Data", "audit_history.db")
        _conn = sqlite3.connect(_db_path)
        _c = _conn.cursor()
        _c.execute("""
            SELECT date(Audit_Timestamp, 'unixepoch', 'localtime') as audit_date, COUNT(*) as cnt
            FROM audit_sessions
            GROUP BY audit_date
            ORDER BY audit_date DESC
            LIMIT 1
        """)
        _row = _c.fetchone()
        if _row and _row[1] > 0:
            last_completion_date = _row[0]
        _conn.close()
    except Exception:
        pass
    status["last_completion_date"] = last_completion_date
    return jsonify(status)

@app.route('/api/schedule_check')
def api_schedule_check():
    """Check if audit data exists in the DB for the current logical date.
    Uses 10:30 PM cutoff: if now >= 22:30, logical date = today; else yesterday.
    """
    from datetime import timedelta as _td

    now = datetime.now()
    current_minutes = now.hour * 60 + now.minute
    target_minutes = 22 * 60 + 30  # 10:30 PM

    if current_minutes >= target_minutes:
        logical_date = now.strftime("%Y-%m-%d")
    else:
        logical_date = (now - _td(days=1)).strftime("%Y-%m-%d")

    db_path = os.path.join("Unified_Audit_Data", "audit_history.db")
    count = 0
    last_ts = None

    try:
        conn = sqlite3.connect(db_path)
        c = conn.cursor()
        c.execute("""
            SELECT COUNT(*), MAX(Audit_Timestamp)
            FROM audit_sessions
            WHERE date(Audit_Timestamp, 'unixepoch', 'localtime') = ?
        """, (logical_date,))
        row = c.fetchone()
        if row:
            count = row[0] or 0
            last_ts = row[1]
        conn.close()
    except Exception:
        pass

    return jsonify({
        "has_data": count > 0,
        "count": count,
        "logical_date": logical_date,
        "last_audit_timestamp": last_ts
    })

@app.route('/api/resources')
def get_resources():
    try:
        cpu = psutil.cpu_percent(interval=None)
        mem = psutil.virtual_memory()
        return jsonify({
            "cpu": cpu,
            "ram_percent": mem.percent,
            "ram_used_gb": round(mem.used / (1024**3), 1),
            "ram_total_gb": round(mem.total / (1024**3), 1)
        })
    except: return jsonify({"cpu": 0})

# ==========================================
# CATALYST DATA EXTRACTION (SCRAPING)
# ==========================================
# The CatalystExtractor class is responsible for parsing raw HTML SOAP notes
# and extracting clinical data, behaviors, skill data, and electronic signatures.
class CatalystExtractor:
    def __init__(self, html_content):
        """Initializes the parser with HTML content from a Catalyst SOAP note."""
        self.soup = BeautifulSoup(html_content, 'html.parser')
        self.data = {}

    def extract(self):
        """Main extraction loop that maps HTML elements to a structured data dictionary."""
        self.data['Template_Type'] = self._get_template_type()
        is_ai_header = "AI" in str(self.data['Template_Type']).upper()
        self.data['Is_AI_Note'] = "Yes" if is_ai_header else "No"

        # If it's an AI template, we KNOW these fields are missing.
        # Don't try to extract them, just set to N/A so the AI doesn't flag them.
        should_skip_clinical_fields = is_ai_header

        fields_map = {
            "CAT_Location": ["Location", "Address of Service"],
            "CAT_Session_Type": ["Session Type"],
            "CAT_Diagnosis": ["Diagnosis"],
            "CAT_Narrative_Notes": ["Notes", "Narrative"],
            "CAT_Goals": ["Goals for Session"],
            "CAT_Barriers": ["Barriers", "Barriers to Treatment"],
            "CAT_Techniques": ["Evidence-Based Practices", "Techniques"],
            "CAT_Client_Response": ["Client Response", "Response to Treatment"],
            "CAT_Progress": ["Client Progress", "Progress Towards"],
            "CAT_1_to_1": ["Was this a 1:1 session", "1:1"],
            "CAT_Place_Of_Service": ["Place of Service", "Place of service"],
            "CAT_Num_Clients": ["Number of Clients"],
            "CAT_Participants": ["Additional Session Participants"],
            "CAT_Setting_Events": ["Setting Events"],
            "CAT_Atypical": ["Atypical Behaviors"],
            "CAT_SCDs": ["Social Communication"],
            "CAT_RRBs": ["Restricted Patterns"]
        }

        # Fields that simply don't exist on the AI Template
        ai_skip_fields = [
            "CAT_Session_Type", "CAT_Goals", "CAT_Barriers", "CAT_Techniques",
            "CAT_Client_Response", "CAT_Progress", "CAT_1_to_1", "CAT_Place_Of_Service",
            "CAT_Num_Clients", "CAT_Participants", "CAT_Setting_Events", "CAT_Atypical",
            "CAT_SCDs", "CAT_RRBs"
        ]

        for field, labels in fields_map.items():
            if should_skip_clinical_fields and field in ai_skip_fields:
                continue # Omit entirely so AI doesn't see 'NOT FOUND' or 'N/A'
            else:
                self.data[field] = self._extract_field_smart(labels)

        self.data['CAT_Behaviors'] = self._extract_behaviors()
        self.data['CAT_Skill_Data'] = self._extract_skills()
        self.data['CAT_Signature'] = self._extract_signature()
        return self.data

    def _get_template_type(self):
        headers = self.soup.find_all(['h1', 'h2', 'h3'])
        for h in headers:
            text = h.get_text(strip=True).upper()
            if "AI" in text: return text
            if "97154" in text: return "97154"
            if "97153" in text: return "97153"
        dash_label = self.soup.find("label", string="-")
        if dash_label:
            val = self._extract_field_smart(["-"]).upper()
            if "AI" in val: return val
            if "97153" in val: return "97153"
            if "97154" in val: return "97154"
        return "Unknown"

    def _extract_field_smart(self, labels):
        label_el = None
        for txt in labels:
            label_el = self.soup.find("label", string=lambda s: s and txt.lower() in s.lower())
            if label_el: break
        if not label_el: return "NOT FOUND"
        target_id_raw = label_el.get('for', '')
        if "EditAnswers" in target_id_raw:
            direct_element = self.soup.find(id=target_id_raw)
            if direct_element:
                val = self._get_element_value(direct_element)
                if val and val != "None": return val
            match = re.search(r"(EditAnswers_\d+)", target_id_raw)
            if match:
                base_id = match.group(1)
                hidden_original = self.soup.find(id=f"{base_id}__OriginalAnswer")
                if hidden_original and hidden_original.get('value') and hidden_original['value'] != "None": return hidden_original['value']
                hidden_answer = self.soup.find(id=f"{base_id}__Answer")
                if hidden_answer and hidden_answer.get('value') and hidden_answer['value'] != "None": return hidden_answer['value']
        sibling = label_el.find_next_sibling(['p', 'div', 'span'])
        if sibling: return sibling.get_text(strip=True)
        return "NOT FOUND"

    def _get_element_value(self, element):
        if element.name == 'select':
            selected = element.find_all('option', attrs={'selected': True})
            values = [opt.get_text(strip=True) for opt in selected]
            return ", ".join(values) if values else "None"
        if element.name in ['input', 'textarea']:
            return element.get('value', element.get_text(strip=True))
        return element.get_text(strip=True)

    def _extract_behaviors(self):
        results = []
        container = self.soup.find("div", class_="sessionBehaviors")
        if not container: return "None"
        rows = container.find_all("tr")
        for row in rows:
            text = row.get_text("|", strip=True)
            if "Behavior:" in text and "Summary" in text:
                try:
                    clean = text.replace("Behavior:|", "").replace("Summary for Session:|", " - ").replace("|", "").strip()
                    # Treat negative numbers as positive (e.g. -2 -> 2)
                    clean = re.sub(r'-\b(\d+)\b', r'\1', clean)
                    results.append(clean)
                except: continue
        return "\n".join(results) if results else "None"

    def _extract_skills(self):
        results = []
        container = self.soup.find("div", class_="sessionSkills")
        if not container: return "None"
        target_paragraphs = container.find_all("p", class_="soapListBulletParagraph")
        current_target_name = ""
        for p in target_paragraphs:
            text = p.get_text(" ", strip=True)
            if "Target:" in text:
                current_target_name = text.replace("•", "").replace("Target:", "").strip()
            if "Summary for Session:" in text and current_target_name:
                score = text.replace("Summary for Session:", "").strip()
                program_name, area_name = "Unknown Program", "Unknown Area"
                try:
                    target_li = p.find_parent("li", class_="SoapListNoBullets")
                    program_ul = target_li.find_parent("ul")
                    program_li = program_ul.find_parent("li")
                    prog_b = program_li.find("b", string=lambda s: s and "Program:" in s)
                    if prog_b and prog_b.next_sibling: program_name = prog_b.next_sibling.strip()
                    area_ul = program_li.find_parent("ul")
                    area_li = area_ul.find_parent("li")
                    area_b = area_li.find("b", string=lambda s: s and "Skill Area:" in s)
                    if area_b and area_b.next_sibling: area_name = area_b.next_sibling.strip()
                except: pass
                results.append(f"Area: {area_name} | Program: {program_name} | Target: {current_target_name} [{score}]")
                # Treat negative numbers as positive (e.g. -2 -> 2)
                results[-1] = re.sub(r'-\b(\d+)\b', r'\1', results[-1])
                current_target_name = ""
        return "\n".join(results) if results else "None"

    def _extract_signature(self):
        sig_input = self.soup.find(id="EditAnswers_17__Answer")
        if sig_input and sig_input.get('value'):
            val = sig_input['value']
            return val if val.startswith("data:image") else f"data:image/png;base64,{val}"
        esig_div = self.soup.find("div", class_="eSig")
        if esig_div:
            img = esig_div.find("img")
            if img and img.get('src'): return img.get('src')
            text_sig = esig_div.get_text(strip=True)
            if text_sig: return text_sig
        return "None"

# ==========================================
# NOTIFICATION & AI HELPERS
# ==========================================
# This section contains helper functions for:
# 1. Sending automated provider emails (SMTP)
# 2. Daily report distribution (Site Managers)
# 3. Compliance overlap alerts (Jessica Salyers)
# 4. Google Chat integration (Webhooks/Cards)
# 5. Gemini AI API integration for clinical analysis
def send_provider_email(provider_id, provider_name, client_name, issue_type, details_msg, screenshot_path=None, cc_list=None, email_queue=None, billing_id=None):
    """
    Builds and queues a professional notification email for a provider.
    Includes support for embedded screenshots of clinical flags.
    """
    if not ENABLE_PROVIDER_EMAILS:
        return "Individual Emails Disabled by Config"

    if TEST_MODE:
        return "Email Suppressed (Test Mode)"

    prov_email = PROVIDER_EMAILS.get(str(provider_id))
    is_placeholder = False
    if not prov_email:
        msg_missing = f"{provider_name} (ID: {provider_id})"
        if msg_missing not in MISSING_EMAILS: MISSING_EMAILS.append(msg_missing)

        # Notify Main Process if running in worker
        if email_queue:
            email_queue.put({'type': 'missing_email', 'provider': msg_missing})

        # Instead of returning, use a placeholder so it saves to DB
        prov_email = f"MISSING_EMAIL_FOR_ID_{provider_id}@ontargetaba.com"
        is_placeholder = True

    try:
        from email.utils import formataddr
        msg = MIMEMultipart('related')
        # Use alias and custom display name
        msg['From'] = formataddr(("Note Compliance", "compliance@ontargetaba.com"))
        msg['To'] = prov_email

        # CC Logic
        recipients = [prov_email] if not is_placeholder else []
        if cc_list:
            clean_ccs = [c.strip() for c in cc_list if c and "@" in c]
            if clean_ccs:
                msg['Cc'] = ", ".join(clean_ccs)
                recipients.extend(clean_ccs)

        # Format Client Name First Last
        formatted_client_name = client_name
        if "," in client_name:
            parts = client_name.split(",")
            if len(parts) >= 2:
                formatted_client_name = f"{parts[1].strip()} {parts[0].strip()}"

        # Construct the dynamic subject.
        # Look inside the details_msg (HTML or plain text) to try and extract the exact date and time.
        # Typical format: "... on <b>02/05/2026</b> (04:00 PM - 06:00 PM)..." or "... on 02/05/2026 (..."
        extracted_date = ""
        extracted_time = ""
        
        try:
            # Match date
            date_match = re.search(r'on\s+(?:<b>)?(\d{1,2}/\d{1,2}/\d{2,4})(?:</b>)?', details_msg)
            if date_match:
                extracted_date = date_match.group(1)
            
            # Match time (e.g. "04:00 PM - 06:00 PM")
            time_match = re.search(r'\(\s*(\d{1,2}:\d{2}\s*[AP]M\s*-\s*\d{1,2}:\d{2}\s*[AP]M)\s*\)', details_msg)
            if time_match:
                extracted_time = time_match.group(1)
            elif "Time:" in details_msg: # Fallback for HTML summary box
                time_match2 = re.search(r'<b>Time:</b>\s*([^<]+)</p>', details_msg)
                if time_match2:
                    extracted_time = time_match2.group(1).strip()
        except: pass

        # Build dynamic subject string
        subject_suffix = ""
        if extracted_date:
            subject_suffix += f" on {extracted_date}"
        if extracted_time:
            subject_suffix += f" ({extracted_time})"

        # Fallback to general terms if parsing fails
        if issue_type == "Missing Note":
            subject = f"ACTION REQUIRED: Missing Session Note for {formatted_client_name}{subject_suffix}"
        elif issue_type == "Time Mismatch":
            subject = f"ACTION REQUIRED: Time Discrepancy for {formatted_client_name}{subject_suffix}"
        elif "Compliance Flag" in issue_type:
            subject = f"Compliance Notice: Audit Flag for {formatted_client_name}{subject_suffix}"
        elif "Date Mismatch Detected" in issue_type:
            subject = f"ACTION REQUIRED: Date Discrepancy for {formatted_client_name}{subject_suffix}"
        else:
            subject = f"Compliance Notice: {issue_type} for {formatted_client_name}{subject_suffix}"

        msg['Subject'] = subject

        # Professional Body
        first_name = provider_name.split(' ')[0]
        html_body = f"""
        <html>
            <body>
                <p>Hi {first_name},</p>
                <p>{details_msg}</p>
                <p>Thank you.</p>
                <br>
                {f'<img src="cid:screenshot_image" style="max-width:600px; border:1px solid #ccc;">' if screenshot_path else ''}
                <br><br>
                <hr style="border:none; border-top:1px solid #eee;">
                <p style="font-size:0.8rem; color:#888;">
                    This is an automated notification from the Documentation Compliance System.
                    Please do not reply directly to this email. If you have any questions regarding this flag,
                    please consult with your Center Manager.
                </p>
            </body>
        </html>
        """
        msg.attach(MIMEText(html_body, 'html'))

        # Embed Screenshot
        if screenshot_path and os.path.exists(screenshot_path):
            with open(screenshot_path, 'rb') as f:
                img_data = f.read()
            # Explicitly state subtype to avoid guessing issues
            image = MIMEImage(img_data, _subtype="png")
            image.add_header('Content-ID', '<screenshot_image>')
            image.add_header('Content-Disposition', 'inline', filename=os.path.basename(screenshot_path))
            msg.attach(image)

        msg_string = msg.as_string()

        # Insert into SQLite Database
        if billing_id is not None:
            try:
                conn = sqlite3.connect(DB_FILE, timeout=60)
                c = conn.cursor()
                report_dt = datetime.now().strftime('%Y-%m-%d')
                c.execute('''INSERT INTO pending_emails (billing_id, email_subject, email_content, file_url, sent_status, report_date)
                             VALUES (?, ?, ?, ?, ?, ?)''', (int(billing_id), msg['Subject'], msg_string, str(screenshot_path) if screenshot_path else "", False, report_dt))
                conn.commit()
                conn.close()
            except Exception as db_e:
                print(f">>> Error inserting email into DB: {db_e}")

        # Build Task
        task = {
            'type': 'SEND_EMAIL',
            'recipients': recipients,
            'msg_string': msg_string,
            'provider_id': provider_id
        }

        # Dispatch
        if email_queue:
            email_queue.put(task)
        else:
            PENDING_EMAIL_QUEUE.put({'recipients': recipients, 'msg_string': msg_string})

        return "Email Queued"

    except Exception as e:
        return f"Email Build Failed: {str(e)}"

def send_daily_reports(report_date):
    """Queries pending emails for the specified date and sends them."""
    try:
        conn = sqlite3.connect(DB_FILE, timeout=60)
        c = conn.cursor()
        c.execute("SELECT rowid, email_content FROM pending_emails WHERE report_date = ? AND sent_status = 0", (report_date,))
        pending_emails = c.fetchall()

        if not pending_emails:
            print(f">>> No pending emails found for {report_date}.")
            conn.close()
            return f"No pending emails for {report_date}"

        sent_count = 0
        import email
        
        # Establish a single persistent connection
        smtp_client = None
        def get_smtp():
            nonlocal smtp_client
            if smtp_client:
                try: smtp_client.quit()
                except: pass
            smtp_client = smtplib.SMTP(SMTP_SERVER, SMTP_PORT, timeout=45)
            smtp_client.starttls()
            smtp_client.login(EMAIL_AUTH_USER, EMAIL_PASSWORD)

        try:
            get_smtp()
        except Exception as e:
            print(f">>> Failed initial SMTP connection: {e}")
            conn.close()
            return f"SMTP Connection Failed: {e}"

        for row_id, email_content in pending_emails:
            try:
                # Parse email_content string to extract recipients
                msg_obj = email.message_from_string(email_content)
                tos = msg_obj.get_all('To', [])
                ccs = msg_obj.get_all('Cc', [])

                recipients = []
                has_placeholder = False
                placeholder_id = None
                
                for header in tos + ccs:
                    if header:
                        # Extract addresses, splitting by comma
                        parts = header.split(',')
                        for p in parts:
                            clean = p.strip()
                            if 'MISSING_EMAIL_FOR_ID_' in clean:
                                has_placeholder = True
                                try:
                                    placeholder_id = clean.split('MISSING_EMAIL_FOR_ID_')[1].split('@')[0]
                                except: pass
                            
                            if '@' in clean:
                                # Quick extract <email> if formatted as Name <email>
                                match = re.search(r'<([^>]+)>', clean)
                                if match:
                                    recipients.append(match.group(1))
                                else:
                                    recipients.append(clean)

                # If placeholder found, try to look up real email now
                if has_placeholder and placeholder_id:
                    real_email = PROVIDER_EMAILS.get(str(placeholder_id))
                    if real_email:
                        print(f">>> [RETRY] Found real email for {placeholder_id}: {real_email}. Updating placeholder...")
                        # Replace placeholder in recipient list
                        recipients = [r for r in recipients if 'MISSING_EMAIL_FOR_ID_' not in r]
                        recipients.append(real_email)
                        # Replace placeholder in the raw content as well
                        email_content = email_content.replace(f"MISSING_EMAIL_FOR_ID_{placeholder_id}@ontargetaba.com", real_email)
                    else:
                        # Still missing, skip this one
                        continue

                if not recipients:
                    continue

                # Send using persistent connection
                try:
                    smtp_client.sendmail(EMAIL_SENDER, recipients, email_content)
                except (smtplib.SMTPServerDisconnected, smtplib.SMTPException):
                    # If the connection dropped mid-loop, re-establish and retry once
                    print(f">>> Reconnecting SMTP for email {row_id}...")
                    get_smtp()
                    smtp_client.sendmail(EMAIL_SENDER, recipients, email_content)

                # Mark as sent
                c.execute("UPDATE pending_emails SET sent_status = 1 WHERE rowid = ?", (row_id,))
                conn.commit()
                sent_count += 1
                ts = datetime.now().strftime('%H:%M:%S')
                print(f"[{ts}] >>> ({sent_count}/{len(pending_emails)}) Successfully sent pending email {row_id} to {recipients}")
                time.sleep(0.2) # Prevent rate limiting (reduced for speed)

            except Exception as e:
                print(f">>> Failed to send pending email {row_id}: {e}")

        try:
            if smtp_client: smtp_client.quit()
        except: pass

        conn.close()
        return f"Successfully sent {sent_count} pending emails for {report_date}"

    except Exception as db_e:
        print(f">>> Database Error in send_daily_reports: {db_e}")
        return f"Database Error: {str(db_e)}"

def verify_and_retry_emails():
    """Waits for the email queue to drain, checks for failed emails, and retries with backoff."""
    today_str = datetime.now().strftime('%Y-%m-%d')
    
    # Wait for the background email worker to finish processing the current queue
    print(Fore.YELLOW + ">>> [EMAIL VERIFY] Waiting for background email queue to drain...")
    while not PENDING_EMAIL_QUEUE.empty():
        time.sleep(5)
    
    # Extra buffer for the last email being sent right now
    time.sleep(10)
    
    try:
        conn = sqlite3.connect(DB_FILE, timeout=60)
        c = conn.cursor()
        c.execute("SELECT COUNT(*) FROM pending_emails WHERE report_date = ? AND sent_status = 0", (today_str,))
        count = c.fetchone()[0]
        conn.close()

        # controller reference will be available globally in the script
        ctrl = globals().get('controller', None)

        if count == 0:
            msg = f">>> [EMAIL VERIFY] All emails from today ({today_str}) were successfully sent."
            print(Fore.GREEN + msg)
            if ctrl: ctrl.log_rbt(msg, 'success')
            return

        msg = f">>> [EMAIL VERIFY] Found {count} failed/unsent emails for {today_str}. Initiating retry sequence..."
        print(Fore.YELLOW + msg)
        if ctrl: ctrl.log_rbt(msg, 'warning')

        # Retry logic with exponential backoff: 0m (immediate), 5m, 30m, 60m, 120m
        delays = [0, 5, 30, 60, 120]
        
        for i, delay in enumerate(delays):
            if delay > 0:
                wait_msg = f">>> [EMAIL RETRY] Waiting {delay} minutes before next attempt..."
                print(Fore.YELLOW + wait_msg)
                if ctrl: ctrl.log_rbt(wait_msg, 'warning')
                
                # Sleep in increments so we can still print heartbeats or allow interrupt if needed
                for _ in range(delay * 60):
                    time.sleep(1)
            
            # Send
            res = send_daily_reports(today_str)
            print(Fore.CYAN + f">>> [EMAIL RETRY] Attempt {i+1} result: {res}")
            if ctrl: ctrl.log_rbt(f"Retry Attempt {i+1}: {res}", 'info')
            
            # Check if any still remaining
            conn = sqlite3.connect(DB_FILE, timeout=60)
            c = conn.cursor()
            c.execute("SELECT COUNT(*) FROM pending_emails WHERE report_date = ? AND sent_status = 0", (today_str,))
            rem_count = c.fetchone()[0]
            conn.close()
            
            if rem_count == 0:
                success_msg = f">>> [EMAIL RETRY] Successfully sent all emails after {i+1} attempts."
                print(Fore.GREEN + success_msg)
                if ctrl: ctrl.log_rbt(success_msg, 'success')
                return
            else:
                fail_msg = f">>> [EMAIL RETRY] {rem_count} emails still failed."
                print(Fore.RED + fail_msg)
                if ctrl: ctrl.log_rbt(fail_msg, 'error')
                
        final_msg = f">>> [EMAIL RETRY] Failed to send all emails after all retry attempts. {rem_count} remaining."
        print(Fore.RED + final_msg)
        if ctrl: ctrl.log_rbt(final_msg, 'error')

    except Exception as e:
        err_msg = f">>> [EMAIL VERIFY ERROR] {e}"
        print(Fore.RED + err_msg)
        if ctrl: ctrl.log_rbt(err_msg, 'error')


def send_overlap_alert_email(overlaps):
    if not overlaps: return

    # Group by Conflict ID for side-by-side display
    groups = {}
    for d in overlaps:
        cids = str(d.get('Conflict_ID', '')).split(" ")
        for cid in cids:
            if not cid: continue
            if cid not in groups: groups[cid] = []
            if not any(x['Id'] == d['Id'] for x in groups[cid]):
                groups[cid].append(d)

    # Build HTML
    html_rows = ""
    for cid, sessions in groups.items():
        if len(sessions) < 2: continue
        s1, s2 = sessions[0], sessions[1]

        html_rows += f"""
        <div style="margin-bottom: 20px; border: 1px solid #ddd; border-left: 5px solid #ef4444; padding: 15px; background: #fff5f5;">
            <div style="display:flex; justify-content:space-between; align-items:center; margin-bottom:10px;">
                <span style="font-weight: bold; color: #b91c1c;">{s1.get('Overlap_Issue')}</span>
                <span style="color: #666; font-size: 0.9rem; font-weight: bold;">Date: {s1.get('DateOfService')}</span>
            </div>
            <table style="width:100%; border-collapse: collapse;">
                <tr>
                    <td style="width:50%; vertical-align:top; padding-right:10px; border-right:1px solid #ddd;">
                        <div style="font-size:0.8rem; color:#666;">SESSION A</div>
                        <div style="font-weight:bold;">{s1['ProviderFirstName']} {s1['ProviderLastName']}</div>
                        <div>Client: {s1['ClientFirstName']} {s1['ClientLastName']}</div>
                        <div style="font-family:monospace; background:#eee; padding:2px 5px; display:inline-block;">{s1['TimeWorkedFrom']} - {s1['TimeWorkedTo']}</div>
                    </td>
                    <td style="width:50%; vertical-align:top; padding-left:10px;">
                        <div style="font-size:0.8rem; color:#666;">SESSION B</div>
                        <div style="font-weight:bold;">{s2['ProviderFirstName']} {s2['ProviderLastName']}</div>
                        <div>Client: {s2['ClientFirstName']} {s2['ClientLastName']}</div>
                        <div style="font-family:monospace; background:#eee; padding:2px 5px; display:inline-block;">{s2['TimeWorkedFrom']} - {s2['TimeWorkedTo']}</div>
                    </td>
                </tr>
            </table>
        </div>
        """

    if not html_rows: return

    try:
        msg = MIMEMultipart()
        msg['From'] = "Compliance Alert <compliance@ontargetaba.com>"
        msg['To'] = "jessica.salyers@ontargetaba.com"
        msg['Subject'] = f"Compliance Overlaps Detected - {datetime.now().strftime('%m/%d/%Y')}"

        html_body = f"""
        <html>
            <body style="font-family: Arial, sans-serif;">
                <h2 style="color: #b91c1c;">Compliance Overlap Report</h2>
                <p>The following sessions were flagged for double-billing or duplicate attendance. Please review immediately.</p>
                {html_rows}
                <br>
                <p style="font-size:0.8rem; color:#888;">Automated Report generated by OTA Audit Command Center.</p>
            </body>
        </html>
        """
        msg.attach(MIMEText(html_body, 'html'))

        s = smtplib.SMTP(SMTP_SERVER, SMTP_PORT)
        s.starttls()
        s.login(EMAIL_AUTH_USER, EMAIL_PASSWORD)
        s.sendmail(EMAIL_SENDER, "jessica.salyers@ontargetaba.com", msg.as_string())
        s.quit()
        print("Sent Overlap Alert to Jessica Salyers")
    except Exception as e:
        print(f"Failed to send overlap email: {e}")

def send_log_file(filepath):
    try:
        file_size = os.path.getsize(filepath)
        limit_bytes = 24 * 1024 * 1024 # 24MB Safety Limit

        msg = MIMEMultipart()
        msg['From'] = EMAIL_SENDER
        msg['To'] = "nate.karr@ontargetaba.com"
        msg['Subject'] = f"FULL Session Logs: {datetime.now().strftime('%m/%d/%Y')}"

        body = "Attached are the complete execution logs for today's audit session."

        if file_size > limit_bytes:
            drive_link = upload_to_drive_global(filepath, 'text/plain')
            body = f"The log file was too large to attach ({round(file_size/(1024*1024), 2)} MB). \n\nPlease access it via Google Drive:\n{drive_link}"
        else:
            with open(filepath, 'rb') as f:
                part = MIMEBase('application', 'octet-stream')
                part.set_payload(f.read())
                encoders.encode_base64(part)
                part.add_header('Content-Disposition', f'attachment; filename="{os.path.basename(filepath)}"')
                msg.attach(part)

        msg.attach(MIMEText(body, 'plain'))

        s = smtplib.SMTP(SMTP_SERVER, SMTP_PORT)
        s.starttls()
        s.login(EMAIL_AUTH_USER, EMAIL_PASSWORD)
        s.sendmail(EMAIL_SENDER, "nate.karr@ontargetaba.com", msg.as_string())
        s.quit()
        print(f">>> Full session logs processed and notified.")
    except Exception as e:
        print(f"Failed to email log file: {e}")

def send_chat_card(issue_title, client, provider, dos, time_range, cpt, bill_id, link, risk, reason, feedback):
    if not GOOGLE_CHAT_WEBHOOK or not ENABLE_NOTIFICATIONS: return

    if TEST_MODE:
        print(Fore.CYAN + f"[TEST MODE] Suppressing Chat Card: {issue_title} | {client} | Risk {risk}")
        return

    cr_link = f"https://members.centralreach.com/#billingmanager/billing/?billingEntryId={bill_id}"

    # Generate Automated Email Draft
    prov_first = provider.split(' ')[0] if provider else "Provider"
    email_subject = f"Automated Notification: Session Audit Flag - {client} ({dos})"

    # Build Draft Body
    email_body = (
        f"Hi {prov_first},\n\n"
        f"This is an automated notification regarding your session note for {client} on {dos}. "
        f"Our system has flagged a potential issue with the documentation requirements:\n\n"
        f"ISSUE: {reason}\n"
        f"FEEDBACK: {feedback}\n\n"
        f"Please review and update the note in Ensora or CentralReach as soon as possible.\n\n"
        f"Thank you."
    )

    mailto_link = f"mailto:?subject={urllib.parse.quote(email_subject)}&body={urllib.parse.quote(email_body)}"

    icon = "https://fonts.gstatic.com/s/i/short-term/release/googlegss/warning/default/24px.svg"
    if risk >= 5: icon = "https://fonts.gstatic.com/s/i/short-term/release/googlegss/error/default/24px.svg"

    buttons = [
        {"text": "OPEN SESSION", "onClick": {"openLink": {"url": cr_link}}},
        {"text": "DRAFT EMAIL TO RBT", "onClick": {"openLink": {"url": mailto_link}}}
    ]

    if link and link.startswith("http"):
        buttons.insert(0, {"text": "VIEW SCREENSHOT", "onClick": {"openLink": {"url": link}}})

    payload = {
        "cardsV2": [{
            "card": {
                "header": { "title": f"🚨 {issue_title}", "subtitle": f"{client} | {provider}", "imageUrl": icon, "imageType": "CIRCLE" },
                "sections": [
                    { "widgets": [
                        {"decoratedText": {"topLabel": "Date", "text": f"{dos} @ {time_range}", "startIcon": {"knownIcon": "CLOCK"}}},
                        {"decoratedText": {"topLabel": "Risk Analysis", "text": f"Level {risk}: {reason}", "startIcon": {"knownIcon": "TICKET"}, "wrapText": True}}
                    ]},
                    { "widgets": [{"buttonList": {"buttons": buttons}}] }
                ]
            }
        }]
    }
    try: requests.post(GOOGLE_CHAT_WEBHOOK, json=payload, headers={'Content-Type': 'application/json'}, verify=False, timeout=10)
    except: pass

def send_report_email(recipients, subject, body, attachment_path=None, drive_link=None):
    if not ENABLE_REPORT_SEND:
        print("[System] Report Email Disabled by Config.")
        return True

    if TEST_MODE:
        print(Fore.CYAN + f"[TEST MODE] Redirecting Report from {recipients} to {TEST_EMAIL}")
        orig = recipients
        recipients = [TEST_EMAIL]
        subject = f"[TEST MODE] {subject}"
        body = f"*** TEST MODE RUN ***\nOriginal Recipients: {orig}\n\n{body}"

    # Notify Google Chat with the Drive Link
    if GOOGLE_CHAT_WEBHOOK and drive_link and "Upload Failed" not in drive_link:
        try:
            payload = {
                "cardsV2": [{
                    "card": {
                        "header": {
                            "title": "📊 Audit Report Ready",
                            "subtitle": subject,
                            "imageUrl": "https://fonts.gstatic.com/s/i/short-term/release/googlegss/analytics/default/24px.svg"
                        },
                        "sections": [{
                            "widgets": [
                                {"textParagraph": {"text": f"The automated audit report for this session has been generated and uploaded to Google Drive."}},
                                {"buttonList": {"buttons": [{"text": "OPEN REPORT", "onClick": {"openLink": {"url": drive_link}}}]}}
                            ]
                        }]
                    }
                }]
            }
            requests.post(GOOGLE_CHAT_WEBHOOK, json=payload, headers={'Content-Type': 'application/json'}, verify=False, timeout=10)
        except Exception as e:
            print(f"Chat Webhook Error (Report): {e}")

    try:
        msg = MIMEMultipart()
        msg['From'] = EMAIL_SENDER
        msg['To'] = ", ".join(recipients) if isinstance(recipients, list) else recipients
        msg['Subject'] = subject

        email_content = body
        if drive_link:
            email_content += f"\n\nAccess Report Here: {drive_link}"

        msg.attach(MIMEText(email_content, 'plain'))

        if attachment_path and os.path.exists(attachment_path):
            with open(attachment_path, "rb") as f:
                part = MIMEBase('application', 'octet-stream')
                part.set_payload(f.read())
                encoders.encode_base64(part)
                part.add_header('Content-Disposition', f"attachment; filename= {os.path.basename(attachment_path)}")
                msg.attach(part)

        s = smtplib.SMTP(SMTP_SERVER, SMTP_PORT)
        s.starttls()
        s.login(EMAIL_AUTH_USER, EMAIL_PASSWORD)
        s.sendmail(EMAIL_SENDER, recipients, msg.as_string())
        s.quit()
        return True
    except Exception as e:
        print(f"Report Email Error: {e}")
        return False

def analyze_ai_rbt(data, sig_base64=None):
    if not AI_API_KEY: return {"risk": 0, "reason": "AI Disabled", "feedback": ""}

    # Clean Data: Keep CAT_ keys AND remove values indicating missing data to prevent false positives
    clean_data = {
        k: v for k, v in data.items()
        if k.startswith("CAT_") and str(v).upper() not in ["NOT FOUND", "NONE", "N/A"]
    }

    if sig_base64:
        clean_data["CAT_Signature"] = "IMAGE_PROVIDED_IN_PAYLOAD"
    elif "CAT_Signature" in data and str(data["CAT_Signature"]).startswith("data:"):
        clean_data["CAT_Signature"] = "SIGNED_IMAGE_PRESENT"

    cpt = str(data.get('ProcedureCode', 'Unknown'))
    duration = f"{data.get('TimeWorkedFrom', '')} to {data.get('TimeWorkedTo', '')}"

    prompt = f"""
    ACT AS: An Insurance Compliance Auditor.
    TASK: Perform a COMPREHENSIVE AUDIT of this ABA session note.

    RISK SCALE:
    1 = Almost no Risk
    2 = Slight Risk
    3 = Medium Risk
    4 = High Risk
    5 = Extremely High Risk / Likely to Fail

    CONTEXT:
    - CPT Code: {cpt}
    - Session Duration: {duration}
    - UNIQUE TARGETS ADDRESSED: {data.get('Objective_Target_Count', 0)}
    - FULL NOTE DATA: {json.dumps(clean_data, default=str)}

    INSTRUCTIONS:
    1. SKILL DATA AUDIT (Critical):
       - Skill Acquisition Data (Targets/Programs) MUST be present.
       - If 'UNIQUE TARGETS ADDRESSED' is 0, CHECK THE NARRATIVE NOTES ('CAT_Narrative_Notes').
       - IF the RBT has manually typed raw data/trials into the narrative (e.g., "Programs run: Matching 80%, Imiation 100%"), treat this as VALID data. Do NOT flag as missing (Risk Level 5).
       - IF manual data is found, Audit for CONSISTENCY: Does the manual data match the description of the session?
       - IF 'UNIQUE TARGETS ADDRESSED' is 0 AND no manual data is found in the narrative -> Risk Level 5.
       - Use the 'UNIQUE TARGETS ADDRESSED' count to determine density. A session of this duration ({duration}) must have a reasonable variety of targets to justify the billing.
       - IMPORTANT: If the session duration is very short (e.g., less than 15 minutes), do NOT flag for low target counts. A single target is sufficient for a very short session.
       - IMPORTANT: Do NOT flag a session as High Risk or "Too Short" solely because of its duration. A 7-minute session is acceptable if it meets documentation standards. Do NOT penalize a session for not meeting a minimum time threshold for a CPT code.
       - If the count is extremely low (e.g., only 1-3 targets for a 4-hour session), flag as Risk Level 4.
       - IMPORTANT: Do NOT flag a session as High Risk just because a client "failed" a target or had a low score. Failing a target is valid clinical data. Only flag if the data is MISSING, extremely sparse relative to a long duration, or doesn't match the narrative.
       - DO NOT try to calculate percentages or total trial counts, just focus on the number of distinct targets addressed.

    2. BEHAVIOR DATA AUDIT:
       - Quantitative Behavior Data is OPTIONAL.
       - STRICT EXCEPTION FOR NEW/NOVEL BEHAVIORS: If the narrative states that behaviors are "novel", "new", "not yet tracked", "not tracked in Ensora yet", or if this is an "initial" or "pairing" session, DO NOT flag the absence of quantitative behavior data as a consistency error, even if the narrative describes significant maladaptive behaviors (screaming, crying, etc.). Treat the narrative description as sufficient documentation for these scenarios.
       - Otherwise, if behavior data IS present, it must be consistent with the narrative.

    3. NARRATIVE & COMPLIANCE:
       - Check for forbidden content (Homework help, non-behavioral babysitting, ADLs without specific behavior goals).
       - CAT_Location: Do NOT flag for "missing" or "invalid" data if the Location field contains GPS coordinates (e.g., numbers separated by a comma). Treat coordinates as a valid location.
       - SERVICE LOCATION: Do NOT flag if the service location is missing, "Not Captured", or blank. Ignore location entirely.
       - DIAGNOSIS PHRASING: Do NOT flag if the narrative contains phrasing like "client claims diagnosis" or similar statements regarding the diagnosis. Ignore these types of statements as they do not indicate a documentation failure.
       - STRICT REJECTION (Risk Level 5): If the note mentions the client SLEEPING, NAPPING, or RESTING DURING the session. (EXCEPTION: Do NOT flag if the narrative merely mentions a "lack of sleep", "poor sleep the night before", or "sleeping before the session" as a setting event, barrier, or parent report). (EXCEPTION: Do NOT flag if the narrative explicitly states that the client fell asleep and the session was ENDED, TERMINATED, or CONCLUDED as a result — e.g., "session ended due to client fall asleep", "session ended because client fell asleep", or similar phrasing indicating sleep caused the session to close. Only flag sleep as a violation if the note indicates therapy continued or was billed WHILE the client was sleeping.)
       - STRICT REJECTION (Risk Level 5): If the note mentions other RELATED SERVICES occurring during the billed time (e.g., Speech Therapy, Occupational Therapy/OT, Physical Therapy/PT, or Feeding Therapy).
       - INITIAL/PAIRING SESSION LENIENCY: If the session is described as "initial", "introductory", "pairing", "rapport building", or "first session", DO NOT flag discrepancies between narrative task descriptions (e.g., "receptive identification") and structured target labels (e.g., "Expressive") as errors. Assume these reflect baseline probing or mixed methods during the introductory phase.
       - DO NOT flag a session as High Risk solely because a client "failed" a target or required full prompts.

    4. ADL & EDUCATIONAL FLAGGING (New Strict Rules):
       - IMPORTANT: Do NOT flag RAW SKILL DATA (the 'CAT_Skill_Data' category) for ADL or educational issues. If an ADL or educational target appears in the skill data, do NOT increase the risk based on that alone.
       - However, you MUST still flag the NOTE NARRATIVE for these issues if they are the focus of the session description.
       - ADL_Status (Narrative only):
         * "NO" if the target/program name explicitly contains "Tolerance", "Compliance", or "Behavior Reduction" (These are exempt — behavioral goals override ADL presence).
         * "YES" if the Narrative involves explicit ADL skill acquisition: eating, dressing, toileting, or hygiene routines WITHOUT a behavioral modifier (e.g., teaching how to brush teeth, teaching dressing skills) — OR if the narrative describes ADL routines primarily in terms of client independence or self-care competence rather than as a specific behavioral intervention target. Examples of YES language: "the client utilized the toilet and completed handwashing independently", "client dressed independently", "client completed grooming routine without assistance".
         * "QUESTIONABLE" if the Narrative mentions an ADL or grooming activity but lacks an explicit behavioral modifier (Tolerance, Compliance, Behavior Reduction). For example: "toileting" without "tolerance" or "compliance" context.
         * "NO" otherwise.
         * IMPORTANT: If ADL skill acquisition itself (teaching the ADL) is a significant focus of the narrative, set ADL_Status to YES and elevate Risk_Level to at least 4. If ADL independence language is present but not the dominant focus, set ADL_Status to QUESTIONABLE and elevate Risk_Level to at least 3. However, if a clear behavioral component is documented (Tolerance, Compliance, Reducing problem behavior during ADL), do NOT escalate risk.
       - Educational_Status (Narrative only):
         * "YES" if targets involve: math, reading, writing, handwriting, tracing, or mention 'IEP'.
         * "QUESTIONABLE" if targets involve 'tolerance', 'waiting', or if the educational nature is ambiguous.
         * "NO" otherwise.
       - SCORING FOR EDUCATIONAL CONTENT:
         * IMPORTANT: Do NOT automatically increase the Risk Level based on Educational_Status alone.
         * Simply flag Educational_Status as "YES", "NO", or "QUESTIONABLE" in the output JSON.
         * Only escalate risk if the educational content REPLACES behavioral interventions entirely (i.e. zero behavioral targets).

    CRITICAL CONDITIONAL RULES:

    - IF CPT Code is '97153' (1:1): If the note documents more than 1 client present for the intervention, this is a CRITICAL FAILURE (Risk Level 5). 97153 is strictly 1:1.
    - EXCEPTION FOR CIRCLE TIME: Mentions of "circle time" or group activities are PERMITTED for 97153 IF the narrative clarifies that the RBT was providing 1:1 support to the target client during the activity. Do NOT flag this as a group billing error unless it implies the RBT was managing multiple clients simultaneously.

    - IF CPT Code is '97153': Mentioning that a BCBA was "virtually present" or providing supervision throughout the session is NOT a risk. Do NOT flag this as an issue.

    - IF CPT Code is '97154' (Group): IGNORE '1:1 Status' or Diagnosis being missing/Not Found. It is not required.

    - IF CPT Code is '97153' (1:1): IGNORE 'Session Type' and 'Number of Clients' being missing/Not Found. They are not required.
    - IF CPT Code is '97154' but the data describes a 1:1 intervention -> FLAG as High Risk.
    - IF Quantitative Data (Structured OR Manual in Narrative) is MISSING, EMPTY, or shows ZERO trials for the entire session -> FLAG as Risk Level 5 (Service not billable without data).
    - DATA INTERPRETATION: If you encounter negative numbers in the data (e.g., "-2"), treat them as positive numbers (e.g., "2"). Assume the negative sign is a clerical or system error.

MEDICAL NECESSITY VERIFICATION:
The narrative MUST describe at least one behavioral intervention or teaching strategy used during the session.
Acceptable examples include but are not limited to: prompting, prompt fading, reinforcement, differential reinforcement, modeling, shaping, chaining, redirection, extinction, error correction.
If the narrative only describes activities (e.g., "played with toys", "worked on puzzles", "did worksheets", "played outside") without describing a behavioral intervention, flag as Risk Level 4.

CLIENT RESPONSE CHECK:
The narrative must describe how the client responded to the intervention.
Acceptable response indicators include: increased independence, decreased prompts, improved accuracy, errors requiring prompting, problem behavior reduction, difficulty completing targets, successful acquisition of steps.
If interventions are described but the client response is missing, flag as Risk Level 3.

TREATMENT PLAN LINK:
The note must indicate the session followed the treatment plan, protocol, or treatment goals.
Acceptable phrases include:
  * "per treatment plan"
  * "per behavior intervention plan"
  * "per treatment protocol"
  * "targets from the treatment plan were addressed"
  * "goals outlined in the treatment plan"
If no reference to the treatment plan or goals exists anywhere in the note, flag as Risk Level 3.

TIME JUSTIFICATION:
The duration of the session must be consistent with the amount of activity described in the narrative.
Extremely long sessions with minimal narrative detail should be flagged.
If the session is over 4 hours and the narrative is extremely short, flag as Risk Level 3.
If the session is over 6 hours with minimal narrative detail, escalate to Risk Level 4.

MALADAPTIVE BEHAVIOR INTERVENTION CHECK:
If maladaptive behaviors are mentioned (examples include aggression, tantrums, elopement, self-injury, screaming, crying, property destruction, noncompliance):
The narrative MUST describe an intervention used to address the behavior.
Acceptable examples include redirection, differential reinforcement, extinction, prompting alternative behavior, teaching replacement behavior.
If behavior is described but no intervention is documented, flag as Risk Level 4.

GROUP SESSION COMPLIANCE (97154):
If CPT Code is 97154:
The note must describe interaction with multiple clients.
The narrative should indicate peer interaction, group instruction, social learning, or group reinforcement systems.
If the narrative reads entirely as a 1:1 session with no peer interaction described, flag as Risk Level 4.

PROGRESS DOCUMENTATION:
The narrative should describe learning outcomes, progress, or barriers.
Acceptable examples include increased independence, improved responding, decreased prompts, ongoing acquisition, difficulty with targets, regression requiring additional prompting.
If no progress or learning outcome is mentioned, flag as Risk Level 2.

ADL COMPLIANCE CHECK:
Activities of Daily Living (ADLs) cannot be the direct target of intervention for this service.
ADL skills themselves (e.g., dressing, eating, toileting, hygiene routines) must NOT be taught or programmed as a goal of the session.

Examples of ADLs include:
eating / feeding
dressing
toileting
diaper changes
handwashing / hygiene routines
bathing
grooming
brushing teeth
changing clothes

ADLs may ONLY appear in the note if the intervention targets a related behavioral skill rather than the ADL itself.

ACCEPTABLE examples:
targeting compliance with hygiene routines
reducing problem behavior during dressing
teaching waiting or tolerance during tooth brushing
reducing tantrums during toileting routines
increasing task tolerance during hygiene routines

NOT ACCEPTABLE examples:
teaching the client how to brush teeth
teaching dressing skills
teaching toileting skills
teaching feeding skills
step-by-step ADL skill acquisition programs

CRITICAL SEVERITY RULE:
If the ADL skill acquisition itself (e.g., teaching how to brush teeth) is the primary focus, flag as Risk Level 5 (Non-billable service activity).
If the goal clearly documents a behavioral component (Tolerance, Compliance, Reducing problem behavior during ADL), do NOT escalate risk.
EXCEPTION: Do NOT flag ADLs if they are categorized under "Listener Responding" or "Listener" skills (e.g., "Listener Responding: Wash hands" is acceptable as it targets receptive identification or following instructions).

TEMPLATE DETECTION:
If the narrative appears generic, repetitive, or templated, flag potential documentation risk.
Indicators include vague language, lack of client-specific detail, or repeated phrasing commonly used across sessions.
If detected, flag as Risk Level 3.

SETTING EVENT / ENVIRONMENT CHECK:
The narrative should describe session context when relevant (e.g., home session, school setting, community outing, transitions, environmental changes).
Missing environment detail is not a failure but should be flagged as Risk Level 2.

MINIMUM DATA REQUIREMENT:
At least 2.5 unique data items on average must exist per hour of session time. (6 Hour session = minimum 15 data items). Mutiples of data types do not count separately.
Acceptable data includes trial counts, percentages, frequency counts, duration data, structured skill acquisition data, or manually documented data in the narrative.
If no measurable data exists anywhere in the note, flag as Risk Level 5.
EXCEPTION: If the narrative clearly indicates a clinical justification for why data could not be collected (e.g., "The client engaged in severe destructive maladaptive behaviors for the entire session, requiring constant redirection and de-escalation, so no skill targets could be run"), do NOT flag for missing data. The narrative must explicitly justify the absence of data to qualify for this exception.


    OUTPUT JSON ONLY:
    {{
        "risk": (int 1-5),
        "reason": "Technical explanation for admin regarding data density and compliance.",
        "ADL_Status": "YES" | "NO" | "QUESTIONABLE",
        "Educational_Status": "YES" | "NO" | "QUESTIONABLE",
        "Signature_Status": "LEGIBLE" | "ILLEGIBLE" | "MISSING",
        "feedback": "Write the MIDDLE paragraph of an email to the RBT. Do NOT say 'Hi' or 'Thanks'. State the specific data error or missing requirement. Example: 'No quantitative data was recorded for this 2-hour session. Insurance requires trial-by-trial data or percentage tracking to substantiate the billing code.'"
    }}

    5. SIGNATURE VERIFICATION:
       - If a signature image is provided in this request, verify it is LEGIBLE.
       - CRITERIA FOR LEGIBILITY: A signature is only "LEGIBLE" if you can clearly make out the provider's first and last name in the cursive or printed signature image.
       - If the signature is an illegible scribble, a single line, a dot, or otherwise does not clearly represent the provider's full name, flag as "ILLEGIBLE" and Risk Level 5.
    """

    # Retry Loop
    for i in range(3):
        res = _call_gemini(prompt, image_b64=sig_base64)
        if res and res.get('risk', 0) > 0:
            return res
        time.sleep(1)

    return {"risk": 0, "reason": "AI Failed", "feedback": ""}

def analyze_ai_bcba(entry_data, text, sig_base64=None):
    if not AI_API_KEY: return {"risk": 0, "reason": "AI Disabled", "feedback": ""}

    cpt = str(entry_data.get('Service_Code', 'Unknown'))
    duration = entry_data.get('Time_Range', 'Unknown')
    billed_date = entry_data.get('Date', 'Unknown')

    dob = entry_data.get('CAT_DOB', 'N/A')
    diagnosis = entry_data.get('CAT_Diagnosis', 'N/A')

    prompt = f"""
    ACT AS: An Insurance Compliance Auditor.
    TASK: Perform a COMPREHENSIVE AUDIT of this ABA session note text.
    RISK SCALE: 1 (Compliant) to 5 (Critical Failure).

    BILLING CONTEXT:
    Date: {billed_date}
    CPT: {cpt}
    Duration: {duration}
    Client DOB: {dob}
    Diagnosis: {diagnosis}

    SESSION NOTE TEXT:
    {text}

    INSTRUCTIONS:
    1. DATE VERIFICATION (Priority #1):
       - The session is BILLED for: {billed_date}.
       - The clinical note text says it occurred on: (Extract date from text).
       - If these two dates do not match -> RISK 5 (Critical Date Mismatch).
    2. SIGNATURE TEMPORAL LOGIC:
       - Check the signature timestamp (e.g., "Fri. Feb 06, 2026 at 1:41PM").
       - FUTURE DATING CHECK: Only flag as "Signed before session ended" if the signature occurred on the SAME DAY as the session and the time is earlier than the session end time.
       - IMPORTANT: If the signature occurred on a LATER day (e.g., Session on Feb 5, Signed on Feb 6), it is NOT "signed early" or "future dated," even if the clock time is lower (e.g., signed at 1:00 AM on the 6th is AFTER 11:00 PM on the 5th).
    3. CPT ATTESTATION MATCHING (Priority #2):
       - The session is BILLED as CPT: {cpt}.
       - Check the clinical note text or attestation statement for mentioned CPT codes (e.g., "This note is for 97155").
       - If the CPT code mentioned in the note's text/attestation does not match the BILLED CPT ({cpt}), this is a clerical inconsistency. Flag as RISK 5 (Critical CPT Mismatch).
    4. Clinical Necessity: Does it describe behavioral interventions?
    5. Telehealth: If CPT indicate telehealth, must state "live two-way video".
    6. CPT Specifics:
       - 97155 (Protocol Mod): Do NOT flag for describing indirect work (e.g., updating BIP/QABF, summarizing data, treatment planning). Assume it is valid protocol modification.
       - 97151 (Assessment), 97156 (Parent Training).
    7. DIAGNOSIS PHRASING: Do NOT flag if the text contains phrasing like "client claims diagnosis" or similar statements regarding the diagnosis. Ignore these types of statements.
    8. SERVICE LOCATION: Do NOT flag if the service location is missing, "Not Captured", or blank. Ignore location entirely.
    9. DATA INTERPRETATION: If you encounter negative numbers in the data (e.g., "-2"), treat them as positive numbers (e.g., "2").
    10. SIGNATURE VERIFICATION:
       - If a signature image is provided in this request, verify it is LEGIBLE and contains the provider's FULL NAME.
       - CRITERIA FOR LEGIBILITY: A signature is only "LEGIBLE" if you can clearly make out the provider's full first and last name in the cursive or printed signature image.
       - If the signature is an initial, an illegible scribble, a single line, a dot, or otherwise does not clearly represent the provider's full name, flag as "ILLEGIBLE" and Risk Level 5.

    OUTPUT JSON ONLY:
    {{
        "risk": (int 1-5),
        "reason": "Short summary.",
        "feedback": "Feedback for provider.",
        "Signature_Status": "LEGIBLE" | "ILLEGIBLE" | "MISSING"
    }}
    """

    # Retry Loop
    for i in range(3):
        res = _call_gemini(prompt, image_b64=sig_base64)
        if res.get('risk', 0) > 0:
            return res
        time.sleep(1)

    return {"risk": 0, "reason": "AI Failed", "feedback": ""}

def analyze_ai_bcba(entry_data, text, sig_base64=None):
    if not AI_API_KEY: return {"risk": 0, "reason": "AI Disabled", "feedback": ""}

    cpt = str(entry_data.get('Service_Code', 'Unknown'))
    duration = entry_data.get('Time_Range', 'Unknown')
    billed_date = entry_data.get('Date', 'Unknown')

    dob = entry_data.get('CAT_DOB', 'N/A')
    diagnosis = entry_data.get('CAT_Diagnosis', 'N/A')

    prompt = f"""
    ACT AS: An Insurance Compliance Auditor.
    TASK: Perform a COMPREHENSIVE AUDIT of this ABA session note text.
    RISK SCALE: 1 (Compliant) to 5 (Critical Failure).

    BILLING CONTEXT:
    Date: {billed_date}
    CPT: {cpt}
    Duration: {duration}
    Client DOB: {dob}
    Diagnosis: {diagnosis}

    SESSION NOTE TEXT:
    {text}

    INSTRUCTIONS:
    1. DATE VERIFICATION (Priority #1):
       - The session is BILLED for: {billed_date}.
       - The clinical note text says it occurred on: (Extract date from text).
       - If these two dates do not match -> RISK 5 (Critical Date Mismatch).
    2. SIGNATURE TEMPORAL LOGIC:
       - Check the signature timestamp (e.g., "Fri. Feb 06, 2026 at 1:41PM").
       - FUTURE DATING CHECK: Only flag as "Signed before session ended" if the signature occurred on the SAME DAY as the session and the time is earlier than the session end time.
       - IMPORTANT: If the signature occurred on a LATER day (e.g., Session on Feb 5, Signed on Feb 6), it is NOT "signed early" or "future dated," even if the clock time is lower (e.g., signed at 1:00 AM on the 6th is AFTER 11:00 PM on the 5th).
    3. Clinical Necessity: Does it describe behavioral interventions?
    4. Telehealth: If CPT indicate telehealth, must state "live two-way video".
        5. CPT Specifics:
           - 97155 (Protocol Mod): Do NOT flag for describing indirect work (e.g., updating BIP/QABF, summarizing data, treatment planning). Assume it is valid protocol modification.
           - 97151 (Assessment), 97156 (Parent Training).
        6. DIAGNOSIS PHRASING: Do NOT flag if the text contains phrasing like "client claims diagnosis" or similar statements regarding the diagnosis. Ignore these types of statements.
        7. SERVICE LOCATION: Do NOT flag if the service location is missing, "Not Captured", or blank. Ignore location entirely.
        8. DATA INTERPRETATION: If you encounter negative numbers in the data (e.g., "-2"), treat them as positive numbers (e.g., "2").
        9. SIGNATURE VERIFICATION:
           - If a signature image is provided in this request, verify it is LEGIBLE.       - CRITERIA FOR LEGIBILITY: A signature is only "LEGIBLE" if you can clearly make out the provider's name (or a significant portion of it) in the cursive or printed signature image.
       - If the signature is an illegible scribble, a single line, a dot, or otherwise does not clearly represent the provider's name, flag as "ILLEGIBLE" and Risk Level 5.

    OUTPUT JSON ONLY:
    {{
        "risk": (int 1-5),
        "reason": "Short summary.",
        "feedback": "Feedback for provider.",
        "Signature_Status": "LEGIBLE" | "ILLEGIBLE" | "MISSING"
    }}
    """
    return _call_gemini(prompt, image_b64=sig_base64)

def _call_gemini(prompt, image_b64=None):
    import random
    # Create a new session per request for thread safety in high-concurrency environments
    session = requests.Session()
    retries = Retry(total=5, backoff_factor=1, status_forcelist=[500, 502, 503, 504]) # Removed 429 from here to handle it manually with longer backoff
    session.mount('https://', HTTPAdapter(max_retries=retries))

    # Robust retry logic for AI Connection Errors and 429 Rate Limits
    for attempt in range(15): # Increased from 5 to 15 to handle heavy 429 throttling
        try:
            url = f"https://aiplatform.googleapis.com/v1beta1/projects/{GCP_PROJECT_ID}/locations/global/publishers/google/models/{MODEL_ID}:generateContent?key={AI_API_KEY}"

            parts = [{"text": prompt}]
            if image_b64:
                parts.append({
                    "inlineData": {
                        "mimeType": "image/png",
                        "data": image_b64
                    }
                })

            payload = {"contents": [{"role": "user", "parts": parts}]}
            res = session.post(url, json=payload, verify=False, timeout=60)

            if res.status_code == 200:
                resp_json = res.json()
                if 'candidates' in resp_json and resp_json['candidates']:
                    txt = resp_json['candidates'][0]['content']['parts'][0]['text']
                    txt = txt.replace("```json", "").replace("```", "").strip()
                    return json.loads(txt)

            if res.status_code == 429:
                # Exponential backoff with jitter for 429 Rate Limit
                sleep_time = (2 ** attempt) + random.uniform(1, 5)
                # Cap the maximum sleep time to 60 seconds
                sleep_time = min(sleep_time, 60)
                print(f"[AI] Attempt {attempt+1} failed (Status 429). Throttling for {sleep_time:.2f}s...")
                time.sleep(sleep_time)
            else:
                print(f"[AI] Attempt {attempt+1} failed (Status {res.status_code}). Retrying in 2s...")
                time.sleep(2)
        except Exception as e:
            print(f"[AI] Connection Error on attempt {attempt+1}: {e}")
            time.sleep(3)

    return {"risk": 0, "reason": "AI Connection Error (Max Retries Reached)", "feedback": ""}

# ==========================================
# MULTIPROCESSING WORKER (RBT AUDIT)
# ==========================================
# This function is executed in independent child processes to parallelize
# the clinical audit of Catalyst SOAP notes. It manages:
# 1. Individual Selenium driver initialization and login
# 2. Iterating through assigned chunks of billing entries
# 3. Clinical flag detection and AI analysis
# 4. Result reporting to the main controller queue
def worker_task(worker_id, df_chunk, mapping, provider_emails, site_managers, queue_log, queue_data, driver_path, progress_counter, total_rows, ensora_user, ensora_pass, test_mode=False, location_name="RBT", driver_lock=None, stagger_delay=0):
    """
    Main execution loop for a single RBT audit worker.
    Staggered startup ensures Catalyst server is not overwhelmed by simultaneous logins.
    """
    # Ensure helper functions can see the email list in this process
    global PROVIDER_EMAILS, SITE_MANAGERS, TEST_MODE
    PROVIDER_EMAILS = provider_emails
    SITE_MANAGERS = site_managers
    TEST_MODE = test_mode

    # Stagger startups using the localized delay
    time.sleep(stagger_delay)

    driver = None
    wait = None

    def w_log(msg, type="INFO", payload=None, item_id=None):
        prog = ""
        with progress_counter.get_lock():
            prog = f"[{progress_counter.value}/{total_rows}] "

        id_tag = f" [ID:{item_id}]" if item_id else ""

        # Add Location prefix to message for clarity
        log_msg = f"[{location_name}] {prog}[Win {worker_id}]{id_tag} {msg}"
        data = {'time': datetime.now().strftime('%H:%M:%S'), 'msg': log_msg, 'type': type}
        if payload: data['extracted'] = payload
        queue_log.put(data)
        print(log_msg)

    def is_already_audited(billing_id):
        try:
            conn = sqlite3.connect(DB_FILE, timeout=60)
            c = conn.cursor()
            today = datetime.now().strftime('%Y-%m-%d')
            c.execute("SELECT 1 FROM audited_ids WHERE id = ? AND audit_date = ?", (str(billing_id), today))
            res = c.fetchone()
            conn.close()
            return res is not None
        except: return False

    def mark_audited(billing_id):
        try:
            conn = sqlite3.connect(DB_FILE, timeout=60)
            c = conn.cursor()
            today = datetime.now().strftime('%Y-%m-%d')
            c.execute("INSERT OR IGNORE INTO audited_ids (id, audit_date, audit_type) VALUES (?, ?, ?)",
                      (str(billing_id), today, "RBT"))
            conn.commit()
            conn.close()
        except: pass

    def get_cc_list(site):
        if not site: return []
        # Normalize: lowercase and strip all whitespace
        norm_site = str(site).lower().replace(" ", "")

        # Create a normalized lookup map on the fly
        for key, value in SITE_MANAGERS.items():
            if key.lower().replace(" ", "") == norm_site:
                mgrs = value
                if isinstance(mgrs, str): return [mgrs]
                return list(mgrs)
        return []

    def initialize_driver_and_login(headless=True):
        nonlocal driver, wait

        # Maintenance / Failure Loop
        for attempt in range(20): # Retry for up to 10 hours
            try:
                # Use Global Lock to ensure only ONE worker launches/logs in at a time
                # This prevents connection reset / thundering herd issues on Catalyst
                if driver_lock:
                    w_log("Waiting for driver initialization slot...", "info")
                    driver_lock.acquire()

                # Always start fresh on retry
                if driver:
                    try:
                        driver.quit()
                        time.sleep(2)
                    except: pass

                # Random stagger for login
                time.sleep(secrets.choice([1, 2, 3, 5, 8]))

                # RAM-aware guard: wait if system memory is critically low
                for _ram_wait in range(12):  # up to 60 seconds
                    ram_pct = psutil.virtual_memory().percent
                    if ram_pct < 85:
                        break
                    w_log(f"RAM at {ram_pct}%. Waiting 5s before launching Chrome...", "warning")
                    time.sleep(5)

                options = webdriver.ChromeOptions()
                options.page_load_strategy = 'eager'
                options.add_argument("--audit-bot-id=ota-main")
                options.add_argument("--start-maximized")
                options.add_argument("--no-sandbox")
                options.add_argument("--disable-dev-shm-usage")
                options.add_argument("--disable-gpu")
                options.add_argument("--disable-software-rasterizer")
                options.add_argument("--disable-extensions")
                options.add_argument("--disable-browser-side-navigation")
                options.add_argument("--disable-infobars")
                options.add_argument("--disable-notifications")
                options.add_argument("--disable-dev-shm-usage")
                options.add_argument("--disable-background-networking")
                options.add_argument("--disable-background-timer-throttling")
                options.add_argument("--disable-backgrounding-occluded-windows")
                options.add_argument("--disable-breakpad")
                options.add_argument("--disable-client-side-phishing-detection")
                options.add_argument("--disable-default-apps")
                options.add_argument("--disable-hang-monitor")
                options.add_argument("--disable-popup-blocking")
                options.add_argument("--disable-prompt-on-repost")
                options.add_argument("--disable-sync")
                options.add_argument("--metrics-recording-only")
                options.add_argument("--no-first-run")
                options.add_argument("--safebrowsing-disable-auto-update")
                options.add_argument("--password-store=basic")
                options.add_argument("--use-mock-keychain")
                options.add_argument("--disable-blink-features=AutomationControlled")

                # Block Images via Prefs
                prefs = {
                    "profile.managed_default_content_settings.images": 2,
                    "profile.default_content_setting_values.notifications": 2,
                }
                options.add_experimental_option("prefs", prefs)
                options.add_experimental_option('excludeSwitches', ['enable-automation'])
                options.add_experimental_option('useAutomationExtension', False)

                # Extreme Headless Optimization (Saves ~100MB RAM per worker)
                options.add_argument("--disable-gpu-compositing")
                options.add_argument("--disable-canvas-aa")
                options.add_argument("--disable-2d-canvas-clip-aa")
                options.add_argument("--disable-gl-drawing-for-tests")

                options.add_argument("--blink-settings=imagesEnabled=false")
                options.add_argument("--log-level=3")

                if headless:
                    # Using old headless for stability (headless=new often crashes on Windows OOM/High load)
                    options.add_argument("--headless")
                    options.add_argument("--window-size=1920,1080")

                # Wait for RAM to free up before launching a new browser
                for _ in range(MAX_RAM_WAIT_ITERATIONS):
                    if psutil.virtual_memory().percent < RAM_INIT_THRESHOLD:
                        break
                    w_log(f"RAM at {psutil.virtual_memory().percent}%. Waiting for memory before driver init...", "warning")
                    time.sleep(RAM_WAIT_INTERVAL_SECONDS)

                # Robust Driver Install - use pre-validated DRIVER_PATH from startup
                service = None
                for i in range(3):  # Reduced attempts since driver is pre-validated
                    try:
                        if i == 0:
                            # Use the pre-validated path from startup
                            service = Service(DRIVER_PATH)
                        elif i == 1:
                            # Check for specific backup file
                            backup_path = os.path.join(SCRIPT_DIR, "chromedriver_backup.exe")
                            if os.path.exists(backup_path):
                                service = Service(backup_path)
                            else:
                                time.sleep(5)
                                continue
                        else:
                            # Last attempt with delay
                            service = Service(DRIVER_PATH)
                            time.sleep(5)

                        if os.name == 'nt' and service: service.creationflags = subprocess.CREATE_NO_WINDOW

                        driver = webdriver.Chrome(service=service, options=options)

                        # --- AGGRESSIVE RESOURCE BLOCKING VIA CDP ---
                        try:
                            # We leave images (.png, .jpg) unblocked here because the bot needs to screenshot the signature!
                            # We block fonts, CSS, and tracker scripts to speed up the heavy SPA loads.
                            driver.execute_cdp_cmd("Network.setBlockedURLs", {
                                "urls": [
                                    "*.css", "*.woff", "*.woff2", "*.ttf",
                                    "*google-analytics*", "*doubleclick*", "*hotjar*", "*intercom*"
                                ]
                            })
                            driver.execute_cdp_cmd("Network.enable", {})
                        except: pass

                        break # Success!
                    except Exception as e:
                        err_lower = str(e).lower()
                        if "session not created" in err_lower or "chrome failed to start" in err_lower:
                            ram_pct = psutil.virtual_memory().percent
                            if ram_pct > 80:
                                w_log(f"Driver Init Failed (Attempt {i+1}). Likely OOM (RAM: {ram_pct}%). Waiting 15s...", "warning")
                                time.sleep(15)
                            else:
                                w_log(f"Driver Init Failed (Attempt {i+1}). Retrying...", "warning")
                        else:
                            w_log(f"Driver Init Error (Attempt {i+1}): {e}", "warning")

                        if i == 2: raise e  # Changed from 4 to 2 since we now have 3 attempts
                        time.sleep(2)

                wait = WebDriverWait(driver, 45)
                driver.set_page_load_timeout(180)
                driver.set_script_timeout(180)

                try:
                    driver.get("https://secure.datafinch.com")
                except Exception as ge:
                    w_log(f"Initial Load Error: {ge}", "warning")
                    raise ge

                # Check Maintenance
                if "maintenance" in driver.title.lower() or "be back soon" in driver.page_source.lower():
                    w_log(f"Catalyst Maintenance Detected. Sleeping 30 mins (Attempt {attempt+1})...", "warning")
                    if driver_lock: driver_lock.release()
                    time.sleep(1800)
                    continue

                wait.until(EC.element_to_be_clickable((By.ID, "Username"))).send_keys(ensora_user)
                p_field = driver.find_element(By.ID, "Password")
                p_field.clear()
                p_field.send_keys(ensora_pass)
                driver.find_element(By.CSS_SELECTOR, "button.login-button").click()
                wait.until(EC.presence_of_element_located((By.ID, "mainTabsMenu")))

                # Release lock after successful login
                if driver_lock: driver_lock.release()
                return True
            except Exception as e:
                # Ensure lock is released even on failure
                if driver_lock:
                    try: driver_lock.release()
                    except: pass

                err_msg = str(e)
                # Differentiate between technical hangs and site errors
                if any(x in err_msg.lower() for x in ["timeout", "connection", "localhost", "invalid session id", "disconnected", "tab crashed", "httpconnectionpool", "connection aborted", "10054", "10061"]):
                    w_log(f"Browser Crash/Hang Detected (Win {worker_id}). Recreating driver in 60s... [Err: {err_msg[:40]}]", "warning")
                    time.sleep(60)
                else:
                    w_log(f"Catalyst Load/Login Failed: {e}. Retrying in 5 mins (Attempt {attempt+1})...", "warning")
                    time.sleep(300)

        return False

    # Init with default headless
    is_headless = True
    if not initialize_driver_and_login(headless=is_headless):
        w_log("Setup Failed", "error")
        return

    current_active_client_id = None
    processed_count = 0
    worker_crash_count = 0 # Track restarts per worker
    last_crash_time = 0 # Track time of last crash
    driver_dead = False
    failed_clients = set() # Track clients that completely failed context switch

    try:
        for idx, row in df_chunk.iterrows():
            billing_id = str(row.get('Id'))
            client_id = str(row.get('ClientId')).split('.')[0]
            map_data = mapping.get(client_id)
            name = map_data['name'] if map_data else "Unknown"

            # CHECKPOINT: Skip if already audited today
            if is_already_audited(billing_id):
                with progress_counter.get_lock(): progress_counter.value += 1
                processed_count += 1
                continue

            # SKIP IF CLIENT FAILED PREVIOUSLY
            if client_id in failed_clients:
                res = row.to_dict()
                res["CAT_Status"] = "CONTEXT SWITCH FAILED (SKIPPED)"
                res["Risk_Level"] = 5
                res["Ensora_Site"] = map_data.get('site', 'N/A') if map_data else 'N/A'
                queue_data.put({'extracted': res})
                processed_count += 1
                with progress_counter.get_lock(): progress_counter.value += 1
                mark_audited(billing_id)
                continue

            # Anti-Thundering Herd Sleep
            time.sleep(secrets.choice([1, 2, 3]))

            if driver_dead:
                res = row.to_dict()
                res["CAT_Status"] = "WORKER DEAD: Driver Crash"
                res["Risk_Level"] = 5
                res["Ensora_Site"] = map_data.get('site', 'N/A') if map_data else 'N/A'
                queue_data.put({'extracted': res})
                processed_count += 1
                with progress_counter.get_lock(): progress_counter.value += 1
                continue

            # CPU Throttling
            try:
                if psutil.cpu_percent() > 90:
                    w_log("CPU > 90%. Throttling for 5 seconds...", "warning")
                    time.sleep(5)
            except: pass

            if processed_count > 0 and processed_count % BROWSER_RECYCLE_INTERVAL == 0:
                w_log(f"Recycling browser ({BROWSER_RECYCLE_INTERVAL}-row limit)...", "info")
                initialize_driver_and_login()
                current_active_client_id = None

            MAX_TEMP_WIN_RETRIES = 3
            retry_count = 0
            max_retries = 3
            row_success = False
            _last_exc = None
            _in_temp_phase = False
            _temp_phase_count = 0
            _temp_handle = None
            try:
                win_main_handle = driver.window_handles[-1]
            except:
                win_main_handle = None

            while retry_count < max_retries:
                try:
                    # --- AUTO RE-LOGIN CHECK ---
                    try:
                        is_login_page = False
                        if "login" in driver.current_url.lower(): is_login_page = True
                        elif len(driver.find_elements(By.ID, "Username")) > 0: is_login_page = True
                        elif len(driver.find_elements(By.ID, "Password")) > 0: is_login_page = True

                        if is_login_page:
                            w_log("Detected logout state. Re-authenticating...", "warning", item_id=str(row.get('Id')))
                            if not initialize_driver_and_login(headless=is_headless):
                                w_log("Re-login failed.", "error", item_id=str(row.get('Id')))
                                break # Skip to retry logic
                            current_active_client_id = None # Force context switch
                    except: pass

                    # --- CHECK FOR PRE-FLAGGED COMPLIANCE ISSUES ---
                    overlap_type = row.get('Overlap_Issue', "")
                    if overlap_type:
                        res = row.to_dict()
                        res["CAT_Status"] = f"COMPLIANCE FAILURE: {overlap_type}"
                        res["Risk_Level"] = 5
                        res["AI_Reason"] = f"CRITICAL: {overlap_type.replace('OVERLAP', '').strip()} Overlap Detected."

                        # Lookup site for report routing
                        _cid = str(row.get('ClientId')).split('.')[0]
                        _map = mapping.get(_cid)
                        res["Ensora_Site"] = _map.get('site', 'N/A') if _map else "N/A"

                        queue_data.put({'extracted': res})
                        # Send specific alert for overlap?
                        if "PROVIDER" in overlap_type:
                            send_chat_card("PROVIDER OVERLAP", f"{row.get('ClientFirstName')} {row.get('ClientLastName')}",
                                         f"{row.get('ProviderFirstName')} {row.get('ProviderLastName')}",
                                         str(row.get('DateOfService')).split(" ")[0], row.get('TimeWorkedFrom'), row.get('ProcedureCode'),
                                         str(row.get('Id')), "", 5, "Double Billing Detected", "Provider has overlapping sessions.")
                        row_success = True
                        break

                    # --- BAD DATA FILTERING ---
                    c_first = str(row.get('ClientFirstName', '')).lower()
                    c_last = str(row.get('ClientLastName', '')).lower()
                    if "delete" in c_first or "delete" in c_last or "test" in c_first or "test" in c_last or "inactive" in c_first or "inactive" in c_last:
                        w_log(f"Skipping {row.get('ClientFirstName', 'Client')} (Invalid Name/Test/Inactive)", "warning", item_id=str(row.get('Id')))
                        row_success = True
                        break

                    # --- PAYOR FILTERING ---
                    payor = str(row.get('PayorName', '')).lower()
                    if "scholarship" in payor:
                        w_log(f"Skipping {row.get('ClientFirstName', 'Client')} (Scholarship)", "info", item_id=str(row.get('Id')))
                        row_success = True
                        break

                    if not map_data:
                        res = row.to_dict()
                        res.update({"CAT_Status": "ID NOT FOUND", "Risk_Level": 5, "Ensora_Site": "N/A"})
                        queue_data.put({'extracted': res})
                        row_success = True
                        break

                    # Context Switch (Robust V1 Logic)
                    if client_id != current_active_client_id:
                        target_last = name.split(',')[0].strip()
                        switch_success = False
                        for attempt in range(5):
                            try:
                                wait.until(EC.element_to_be_clickable((By.ID, "searchfield_chosen"))).click()
                                inp = driver.find_element(By.CSS_SELECTOR, "#searchfield_chosen .chosen-search input")
                                inp.clear(); inp.send_keys(name); time.sleep(1.5)

                                # Default: Just press Enter (old reliable method)
                                inp.send_keys(Keys.ENTER)

                                try:
                                    go_btn = driver.find_element(By.ID, "search")
                                    driver.execute_script("arguments[0].click();", go_btn)
                                except: pass

                                # Verify switch happened
                                wait.until(lambda d: target_last in d.find_element(By.ID, "organizationName").text)

                                # Check for Read-Only Mode (If we accidentally hit Enter on the Inactive duplicate)
                                time.sleep(1)
                                announcements = driver.find_elements(By.CSS_SELECTOR, "div.announcement h3")
                                is_read_only = any("read-only mode" in a.text.lower() for a in announcements)

                                if is_read_only:
                                    w_log(f"Hit Read-Only profile for {name}. Searching for active duplicate...", "warning")
                                    wait.until(EC.element_to_be_clickable((By.ID, "searchfield_chosen"))).click()
                                    inp = driver.find_element(By.CSS_SELECTOR, "#searchfield_chosen .chosen-search input")
                                    inp.clear(); inp.send_keys(name); time.sleep(1.5)

                                    # Look at results and click the one that is NOT inactive
                                    results = driver.find_elements(By.CSS_SELECTOR, "#searchfield_chosen ul.chosen-results li.active-result")
                                    clicked = False
                                    for r in results:
                                        r_class = r.get_attribute("class")
                                        r_text = r.text
                                        if "inactive-student" not in r_class and "[inactive]" not in r_text.lower() and "delete" not in r_text.lower():
                                            if target_last.lower() in r_text.lower():
                                                driver.execute_script("arguments[0].click();", r)
                                                # ALSO trigger enter so the form submits
                                                inp.send_keys(Keys.ENTER)
                                                clicked = True
                                                break

                                    if not clicked:
                                        inp.send_keys(Keys.DOWN)
                                        inp.send_keys(Keys.ENTER)

                                    try:
                                        go_btn = driver.find_element(By.ID, "search")
                                        driver.execute_script("arguments[0].click();", go_btn)
                                    except: pass
                                    wait.until(lambda d: target_last in d.find_element(By.ID, "organizationName").text)

                                switch_success = True
                                current_active_client_id = client_id
                                break
                            except:
                                time.sleep(2)

                        if not switch_success:
                            raise Exception("CONTEXT SWITCH FAILED")

                    # --- INACTIVE PATIENT CHECK ---
                    # Ensure we don't audit Read-Only / Deleted patients if they are loaded
                    try:
                        time.sleep(1) # Give the page a moment to load the banner
                        announcements = driver.find_elements(By.CSS_SELECTOR, "div.announcement h3")
                        if any("read-only mode" in a.text.lower() for a in announcements) or "delete" in name.lower() or "inactive" in name.lower():
                            w_log(f"Skipping {name} - Marked as Inactive/Read-Only in Catalyst.", "warning", item_id=str(row.get('Id')))
                            res = row.to_dict()
                            res["CAT_Status"] = "INACTIVE PATIENT"
                            res["Risk_Level"] = 1
                            res["AI_Reason"] = "Patient is inactive or deleted in Catalyst."
                            res["Ensora_Site"] = map_data.get('site', 'N/A') if map_data else "N/A"
                            queue_data.put({'extracted': res})
                            row_success = True
                            break
                    except: pass

                    # Ensure main tab is on SOAP Notes
                    try:
                        on_doc_page = "Documentation" in driver.current_url
                        tab_clicked = False

                        if on_doc_page:
                            try:
                                tab = driver.find_element(By.CSS_SELECTOR, "a[data-tab='SOAPNotes']")
                                if "active" not in tab.get_attribute("class"):
                                    driver.execute_script("arguments[0].click();", tab)
                                tab_clicked = True
                            except: pass

                        if not on_doc_page or not tab_clicked:
                            driver.get("https://secure.datafinch.com/Documentation")
                            wait.until(EC.element_to_be_clickable((By.CSS_SELECTOR, "a[data-tab='SOAPNotes']"))).click()
                    except:
                        # Fallback
                        driver.get("https://secure.datafinch.com/Documentation")
                        try: wait.until(EC.element_to_be_clickable((By.CSS_SELECTOR, "a[data-tab='SOAPNotes']"))).click()
                        except: pass

                    time.sleep(1.5)

                    # Wait for the Catalyst ajax-loader spinner to disappear before reading note content
                    try:
                        WebDriverWait(driver, 15).until(
                            EC.invisibility_of_element_located((By.CSS_SELECTOR, '#contentArea img[src*="ajax-loader"]'))
                        )
                    except TimeoutException:
                        pass  # Proceed anyway after timeout

                    try:
                        # Wait for grid
                        wait.until(EC.presence_of_element_located((By.CLASS_NAME, "soapNoteResponseData")))

                        # Search Note
                        dos_clean = str(row.get('DateOfService')).split(" ")[0]
                        cr_s = parse_time_robust(row.get('TimeWorkedFrom'))

                        best_match = None

                        # STALE ELEMENT RETRY LOOP
                        for stale_attempt in range(3):
                            try:
                                rows_els = driver.find_elements(By.CLASS_NAME, "soapNoteResponseData")
                                if not rows_els:
                                    time.sleep(2) # Give it a second to load if empty
                                    continue

                                candidate_matches = []
                                cr_p_last = str(row.get('ProviderLastName', '')).lower().strip()

                                for i in range(len(rows_els)):
                                    try:
                                        # Re-find element to avoid stale reference if loop takes time
                                        current_row = driver.find_elements(By.CLASS_NAME, "soapNoteResponseData")[i]
                                        cells = current_row.find_elements(By.TAG_NAME, "td")
                                        if len(cells) < 5: continue

                                        cat_date = cells[2].text.strip()
                                        cat_prov = cells[3].text.strip().lower() # Capture provider
                                        cat_time = cells[4].text.strip()

                                        # Date Check
                                        date_match = False
                                        if dos_clean in cat_date: date_match = True
                                        try:
                                            if pd.to_datetime(cat_date).date() == pd.to_datetime(dos_clean).date():
                                                date_match = True
                                        except: pass

                                        if date_match:
                                            # Provider Matching (Primary)
                                            # Allow match if provider name is in the string
                                            prov_match = False
                                            if cr_p_last and cr_p_last in cat_prov:
                                                prov_match = True

                                            cat_s = parse_time_robust(cat_time)

                                            # Calculate Difference (Explicitly check for None to avoid 0-is-false bug)
                                            if cr_s is not None and cat_s is not None:
                                                diff = abs(cr_s - cat_s)
                                            else:
                                                diff = 999

                                            # Score: Provider Match is prioritized (diff - 1000)
                                            score = diff
                                            if prov_match: score -= 1000 # High priority for correct provider

                                            candidate_matches.append({"index": i, "diff": diff, "score": score, "raw": cat_time, "date": cat_date, "prov": cat_prov})
                                            if diff == 0 and prov_match: break # Exact match found, stop looking
                                    except Exception: continue # Skip bad row

                                if candidate_matches:
                                    # Sort by score (Provider matches first, then by time proximity)
                                    candidate_matches.sort(key=lambda x: x["score"])

                                    # SAFEGUARD: If closest match (by score) is still too far (> 14 mins), skip it.
                                    # This handles the "Right client, Right provider, wrong session" scenario.
                                    if candidate_matches[0]["diff"] <= 14:
                                        best_match = candidate_matches[0]
                                    else:
                                        w_log(f"Note found for {name} but time gap is too large ({candidate_matches[0]['diff']} min). Treating as MISSING.", "warning")
                                    break # Found it, exit retry loop

                            except Exception:
                                time.sleep(1) # Wait before retry
                                continue

                        
                        if not best_match:
                            w_log(f"Initial check failed for {name}. Resizing window and re-checking...", "warning")
                            try:
                                driver.set_window_size(1920, 1920)
                                driver.refresh()
                                time.sleep(3) # Let CSS and fonts load completely
                                # Wait for the Catalyst ajax-loader spinner to disappear before re-checking
                                try:
                                    WebDriverWait(driver, 15).until(
                                        EC.invisibility_of_element_located((By.CSS_SELECTOR, '#contentArea img[src*="ajax-loader"]'))
                                    )
                                except TimeoutException:
                                    pass  # Proceed anyway after timeout
                                wait.until(EC.presence_of_element_located((By.CLASS_NAME, "soapNoteResponseData")))
                                time.sleep(2)
                                
                                # One last search attempt
                                rows_els = driver.find_elements(By.CLASS_NAME, "soapNoteResponseData")
                                candidate_matches = []
                                cr_p_last = str(row.get('ProviderLastName', '')).lower().strip()

                                for i in range(len(rows_els)):
                                    try:
                                        current_row = driver.find_elements(By.CLASS_NAME, "soapNoteResponseData")[i]
                                        cells = current_row.find_elements(By.TAG_NAME, "td")
                                        if len(cells) < 5: continue

                                        cat_date = cells[2].text.strip()
                                        cat_prov = cells[3].text.strip().lower()
                                        cat_time = cells[4].text.strip()

                                        date_match = False
                                        if dos_clean in cat_date: date_match = True
                                        try:
                                            if pd.to_datetime(cat_date).date() == pd.to_datetime(dos_clean).date():
                                                date_match = True
                                        except: pass

                                        if date_match:
                                            prov_match = True if cr_p_last and cr_p_last in cat_prov else False
                                            cat_s = parse_time_robust(cat_time)
                                            diff = abs(cr_s - cat_s) if cr_s is not None and cat_s is not None else 999
                                            score = diff - 1000 if prov_match else diff

                                            candidate_matches.append({"index": i, "diff": diff, "score": score, "raw": cat_time, "date": cat_date, "prov": cat_prov})
                                            if diff == 0 and prov_match: break
                                    except Exception: continue

                                if candidate_matches:
                                    candidate_matches.sort(key=lambda x: x["score"])
                                    if candidate_matches[0]["diff"] <= 14:
                                        best_match = candidate_matches[0]
                                        w_log(f"Second check succeeded for {name}!", "success")
                            except Exception: pass

                        if best_match:
                            # Re-find for click
                            rows_els = driver.find_elements(By.CLASS_NAME, "soapNoteResponseData")
                            driver.execute_script("arguments[0].click();", rows_els[best_match["index"]].find_elements(By.TAG_NAME, "td")[1])
                            wait.until(EC.presence_of_element_located((By.ID, "targetEntryForm")))
                            time.sleep(1.5)

                            # Wait for iframe/page to stabilize before extracting
                            time.sleep(IFRAME_STABILIZATION_DELAY)
                            extractor = CatalystExtractor(driver.page_source)
                            res = extractor.extract()

                            # Handle Base64 Signature (Save to Disk)
                            sig_base64_for_ai = None
                            if "CAT_Signature" in res and str(res["CAT_Signature"]).startswith("data:image"):
                                try:
                                    import base64
                                    # Format: data:image/png;base64,.....
                                    header, encoded = res["CAT_Signature"].split(",", 1)
                                    sig_base64_for_ai = encoded # Keep for AI
                                    sig_data = base64.b64decode(encoded)

                                    if not os.path.exists(SCREENSHOT_DIR): os.makedirs(SCREENSHOT_DIR)
                                    sig_fname = f"sig_{billing_id}.png"
                                    sig_path = os.path.join(SCREENSHOT_DIR, sig_fname)

                                    with open(sig_path, "wb") as f:
                                        f.write(sig_data)

                                    res["CAT_Signature"] = sig_fname # Store filename
                                    res["Signature_Path"] = sig_path
                                except Exception as e:
                                    w_log(f"Signature Save Error: {e}", "warning")
                                    res["CAT_Signature"] = "Error Saving Sig"

                            res.update(row.to_dict())

                            # Add Metadata from Grid Match
                            res["CAT_Date"] = best_match.get("date", "N/A")
                            res["CAT_Session_Time"] = best_match.get("raw", "N/A")
                            res["CAT_Provider"] = best_match.get("prov", "N/A")
                            res["Catalyst_Mapped_Name"] = name
                            res["Ensora_Site"] = map_data.get('site', 'N/A')

                            # Calculate Density
                            skill_data = str(res.get('CAT_Skill_Data', ''))
                            res["Objective_Target_Count"] = len([line for line in skill_data.split('\n') if 'Target:' in line])

                            # AI Analysis
                            ai = analyze_ai_rbt(res, sig_base64=sig_base64_for_ai)
                            res["Risk_Level"] = ai.get('risk', 0)
                            res["AI_Reason"] = ai.get('reason', '')
                            res["AI_Feedback"] = ai.get('feedback', '')

                            # V1 Feature: Specific Data Extraction
                            res["ADL_Status"] = ai.get('ADL_Status', 'N/A')
                            res["Educational_Status"] = ai.get('Educational_Status', 'N/A')
                            res["Signature_Status"] = ai.get('Signature_Status', 'N/A')

                            # ADL Risk Floor Enforcement
                            _adl_status = str(res.get("ADL_Status", "NO")).upper().strip()
                            _current_risk = int(res.get("Risk_Level", 1))
                            if _adl_status == "YES" and _current_risk < 4:
                                res["Risk_Level"] = 4
                                res["AI_Reason"] = (str(res.get("AI_Reason", "")).strip() + " [AUTO-ESCALATED: ADL content detected in narrative.]").strip()
                            elif _adl_status == "QUESTIONABLE" and _current_risk < 3:
                                res["Risk_Level"] = 3
                                _existing_reason = str(res.get("AI_Reason", "")).strip()
                                _adl_note = "ADL status was flagged as QUESTIONABLE — risk level has been elevated to Level 3."
                                res["AI_Reason"] = (_existing_reason + " | " + _adl_note) if _existing_reason else _adl_note

                            res["CAT_Status"] = f"RISK {res['Risk_Level']}"

                            sent_to_queue = False
                            # TIME MISMATCH CHECK
                            time_flag = ""
                            time_diff_msg = ""
                            try:
                                def _t_to_m_flag(t_str):
                                    if not t_str: return None
                                    try:
                                        t_str = str(t_str).replace('\xa0', ' ').strip()
                                        for dash in ['\u2013', '\u2014', '-']: t_str = t_str.replace(dash, '-')
                                        t_str = t_str.split("-")[0].strip()
                                        dt = datetime.strptime(t_str, "%I:%M %p")
                                        return dt.hour * 60 + dt.minute
                                    except: return None

                                cr_s_m = _t_to_m_flag(row.get('TimeWorkedFrom'))
                                cr_e_m = _t_to_m_flag(row.get('TimeWorkedTo'))

                                cat_time_clean = best_match.get("raw", "").replace('\xa0', ' ').strip()
                                for dash in ['\u2013', '\u2014', '-']: cat_time_clean = cat_time_clean.replace(dash, '-')
                                cat_parts = cat_time_clean.split("-")

                                cat_s_m = _t_to_m_flag(cat_parts[0]) if len(cat_parts) > 0 else None
                                cat_e_m = _t_to_m_flag(cat_parts[1]) if len(cat_parts) > 1 else None

                                mismatch = False
                                if cr_s_m and cat_s_m and abs(cr_s_m - cat_s_m) > 2: mismatch = True
                                if cr_e_m and cat_e_m and abs(cr_e_m - cat_e_m) > 2: mismatch = True

                                if mismatch:
                                    time_flag = " [TIME MISMATCH]"
                                    res["CAT_Status"] += time_flag

                                    if not sent_to_queue:
                                        queue_data.put({'extracted': res})
                                        sent_to_queue = True

                                    time_diff_msg = f"There was a time mismatch detected by the automated audit bot on {dos_clean}, where your session in Central Reach shows {row.get('TimeWorkedFrom')}-{row.get('TimeWorkedTo')} and Ensora shows {best_match.get('raw')}."

                                    # Send Notification
                                    site = map_data.get('site', 'Unknown')

                                    # Enhanced Email Body for Risk Level 3+
                                    email_body = time_diff_msg
                                    if res["Risk_Level"] >= 3:
                                        email_body = f"""
                                        <div style="font-family: Arial, sans-serif; color: #333;">
                                            <div style="background-color: #fee2e2; border: 1px solid #ef4444; padding: 15px; border-radius: 8px; margin-bottom: 20px;">
                                                <h3 style="color: #b91c1c; margin-top: 0;">Time Mismatch Detected</h3>
                                                <p style="margin: 5px 0;">{time_diff_msg}</p>
                                                <hr style="border: 0; border-top: 1px solid #fecaca; margin: 10px 0;">
                                                <p style="margin: 5px 0;"><b>Additional Risk Flag (Level {res['Risk_Level']}):</b> {res['AI_Reason']}</p>
                                            </div>

                                            <div style="margin-bottom: 20px;">
                                                <h4 style="border-bottom: 2px solid #3b82f6; padding-bottom: 5px; color: #1e293b;">Auditor Feedback</h4>
                                                <p style="line-height: 1.5; background-color: #eff6ff; padding: 10px; border-radius: 4px; border: 1px solid #dbeafe;">{res['AI_Feedback']}</p>
                                            </div>

                                            <div style="background-color: #f8fafc; padding: 15px; border-radius: 8px; border: 1px solid #e2e8f0;">
                                                <h4 style="margin-top: 0; color: #475569; border-bottom: 1px solid #cbd5e1; padding-bottom: 5px;">Your Submitted Narrative</h4>
                                                <div style="font-family: monospace; white-space: pre-wrap; font-size: 0.85em; color: #334155;">{str(res.get('CAT_Narrative_Notes', 'No narrative text found.')).replace(chr(10), '<br>')}</div>
                                            </div>

                                            <div style="background-color: #f8fafc; padding: 15px; border-radius: 8px; border: 1px solid #e2e8f0; margin-top: 20px;">
                                                <h4 style="margin-top: 0; color: #475569; border-bottom: 1px solid #cbd5e1; padding-bottom: 5px;">Skill Acquisition Data</h4>
                                                <div style="font-family: monospace; white-space: pre-wrap; font-size: 0.85em; color: #334155;">{str(res.get('CAT_Skill_Data', 'No skill data found.')).replace(chr(10), '<br>')}</div>
                                            </div>
                                        </div>
                                        """

                                    # send_chat_card("TIME MISMATCH", name, f"{row.get('ProviderFirstName')} {row.get('ProviderLastName')}",
                                    #              dos_clean, f"{row.get('TimeWorkedFrom')} - {row.get('TimeWorkedTo')}", row.get('ProcedureCode'), billing_id, "",
                                    #              res["Risk_Level"], "Time Mismatch Detected", time_diff_msg)

                                    w_log(f"Sending Time Mismatch Email to {row.get('ProviderId')}...", "info", item_id=billing_id)
                                    email_res = send_provider_email(row.get('ProviderId'), f"{row.get('ProviderFirstName')} {row.get('ProviderLastName')}",
                                                      name, "Time Mismatch", email_body, cc_list=[], email_queue=queue_data, billing_id=billing_id)
                                    w_log(f"Email Result: {email_res}", "info" if "Sent" in email_res else "error", item_id=billing_id)
                            except: pass

                            # --- V1: Place of Service (POS) Mismatch Logic ---
                            pos_flag = ""
                            try:
                                cr_pos = str(row.get('LocationDescription', '')).strip().lower()
                                cat_pos = str(res.get('CAT_Place_Of_Service', '')).strip().lower()

                                # Normalization: "Daycare" in Catalyst == "Other Place of Service" in CR
                                if cat_pos == "daycare":
                                    if "other place of service" in cr_pos:
                                        pass # Match
                                    else:
                                        pos_flag = " [POS MISMATCH]"
                                elif cat_pos != "not found" and cat_pos not in cr_pos and cr_pos not in cat_pos:
                                    pos_flag = " [POS MISMATCH]"
                            except: pass

                            if pos_flag:
                                res["CAT_Status"] += pos_flag

                                if not sent_to_queue:
                                    queue_data.put({'extracted': res})
                                    sent_to_queue = True

                                # Send Chat Alert for POS Mismatch
                                msg_pos = f"CR Location: {row.get('LocationDescription')} | Ensora POS: {res.get('CAT_Place_Of_Service')}"
                                send_chat_card("POS MISMATCH", name, f"{row.get('ProviderFirstName')} {row.get('ProviderLastName')}",
                                             dos_clean, f"{row.get('TimeWorkedFrom')} - {row.get('TimeWorkedTo')}", row.get('ProcedureCode'), billing_id, "",
                                             res["Risk_Level"], "Place of Service Mismatch", msg_pos)

                                # No Email for POS Mismatch per request

                            # Notifications
                            if res["Risk_Level"] >= 3 and not time_flag: # Don't double alert if already alerted for time mismatch
                                if not sent_to_queue:
                                    queue_data.put({'extracted': res})
                                    sent_to_queue = True

                                # send_chat_card("HIGH RISK NOTE", name, f"{row.get('ProviderFirstName')} {row.get('ProviderLastName')}",
                                #              dos_clean, row.get('TimeWorkedFrom'), row.get('ProcedureCode'), billing_id, "",
                                #              res["Risk_Level"], res["AI_Reason"], res["AI_Feedback"])

                                site = map_data.get('site', 'Unknown')
                                cc_emails = get_cc_list(site)

                                # Rich HTML Body
                                quality_msg = f"""
                                <div style="font-family: Arial, sans-serif; color: #333;">
                                    <div style="background-color: #fee2e2; border: 1px solid #ef4444; padding: 15px; border-radius: 8px; margin-bottom: 20px;">
                                        <h3 style="color: #b91c1c; margin-top: 0;">Compliance Flag (Risk Level {res['Risk_Level']})</h3>
                                        <p style="margin: 5px 0;"><b>Client:</b> {row.get('ClientFirstName')} {row.get('ClientLastName')}</p>
                                        <p style="margin: 5px 0;"><b>Date:</b> {dos_clean}</p>
                                        <p style="margin: 5px 0;"><b>Time:</b> {row.get('TimeWorkedFrom')} - {row.get('TimeWorkedTo')}</p>
                                    </div>

                                    <div style="margin-bottom: 20px;">
                                        <h4 style="border-bottom: 2px solid #3b82f6; padding-bottom: 5px; color: #1e293b;">Auditor Feedback</h4>
                                        <p style="line-height: 1.5; background-color: #eff6ff; padding: 10px; border-radius: 4px; border: 1px solid #dbeafe;">{res['AI_Feedback']}</p>
                                    </div>

                                    <div style="background-color: #f8fafc; padding: 15px; border-radius: 8px; border: 1px solid #e2e8f0;">
                                        <h4 style="margin-top: 0; color: #475569; border-bottom: 1px solid #cbd5e1; padding-bottom: 5px;">Your Submitted Narrative</h4>
                                        <div style="font-family: monospace; white-space: pre-wrap; font-size: 0.85em; color: #334155;">{str(res.get('CAT_Narrative_Notes', 'No narrative text found.')).replace(chr(10), '<br>')}</div>
                                    </div>

                                    <div style="background-color: #f8fafc; padding: 15px; border-radius: 8px; border: 1px solid #e2e8f0; margin-top: 20px;">
                                        <h4 style="margin-top: 0; color: #475569; border-bottom: 1px solid #cbd5e1; padding-bottom: 5px;">Skill Acquisition Data</h4>
                                        <div style="font-family: monospace; white-space: pre-wrap; font-size: 0.85em; color: #334155;">{str(res.get('CAT_Skill_Data', 'No skill data found.')).replace(chr(10), '<br>')}</div>
                                    </div>

                                    <div style="background-color: #f8fafc; padding: 15px; border-radius: 8px; border: 1px solid #e2e8f0; margin-top: 20px;">
                                        <h4 style="margin-top: 0; color: #475569; border-bottom: 1px solid #cbd5e1; padding-bottom: 5px;">Behavior Data</h4>
                                        <div style="font-family: monospace; white-space: pre-wrap; font-size: 0.85em; color: #334155;">{str(res.get('CAT_Behaviors', 'No behavior data found.')).replace(chr(10), '<br>')}</div>
                                    </div>
                                </div>
                                """

                                w_log(f"Sending High Risk Email to {row.get('ProviderId')}...", "info", item_id=billing_id)
                                email_res = send_provider_email(row.get('ProviderId'), f"{row.get('ProviderFirstName')} {row.get('ProviderLastName')}",
                                                  name, "High Risk Note", quality_msg, cc_list=[], email_queue=queue_data, billing_id=billing_id)
                                w_log(f"Email Result: {email_res}", "info" if "Sent" in email_res else "error", item_id=billing_id)

                            # CRITICAL FIX: Navigate back BEFORE finalizing the row.
                            # If driver.back() fails, the retry loop catches it.
                            # We only want to log success and break if we successfully return to the list.
                            driver.back()

                            if not sent_to_queue:
                                queue_data.put({'extracted': res})

                            w_log(f"Audited: {name}", "success", payload=res, item_id=billing_id)
                            row_success = True
                            break
                        else:
                            # Missing Note Logic
                            screenshot_path = None
                            try:
                                driver.execute_script("window.scrollTo(0, 0);")
                                if not os.path.exists(SCREENSHOT_DIR): os.makedirs(SCREENSHOT_DIR)
                                screenshot_path = os.path.join(SCREENSHOT_DIR, f"missing_{billing_id}.png")
                                driver.save_screenshot(screenshot_path)
                            except: pass

                            link = upload_to_drive_global(screenshot_path) if screenshot_path else ""

                            res = row.to_dict()
                            res.update({
                                "CAT_Status": "NOTE MISSING",
                                "Risk_Level": 6,
                                "Catalyst_Mapped_Name": name,
                                "Screenshot_Link": link,
                                "Ensora_Site": map_data.get('site', 'Unknown')
                            })

                            # WRAP IN 'extracted' TO ENSURE LISTENER SAVES IT
                            queue_data.put({'extracted': res})
                            w_log(f"Missing: {name}", "error", payload=res, item_id=billing_id)

                            # Notify
                            msg = f"A billable timesheet was submitted for {row.get('TimeWorkedFrom')} - {row.get('TimeWorkedTo')} on {dos_clean}, but no matching clinical documentation was found in Ensora for this client. Please verify that a note exists for this specific date and time and please submit it."
                            # send_chat_card("NOTE MISSING", name, f"{row.get('ProviderFirstName')} {row.get('ProviderLastName')}",
                            #             dos_clean, row.get('TimeWorkedFrom'), row.get('ProcedureCode'), billing_id, link, 6, "Note Not Found", msg)

                            # CC Managers logic
                            site = map_data.get('site', 'Unknown')
                            cc_emails = get_cc_list(site)

                            w_log(f"Sending Missing Note Email to {row.get('ProviderId')}...", "info", item_id=billing_id)
                            email_res = send_provider_email(row.get('ProviderId'), f"{row.get('ProviderFirstName')} {row.get('ProviderLastName')}",                            name, "Missing Note", msg, screenshot_path, cc_list=[], email_queue=queue_data, billing_id=billing_id)
                            w_log(f"Email Result: {email_res}", "info" if "Sent" in email_res else "error", item_id=billing_id)

                            row_success = True
                            break

                    finally:
                        pass # Window stays open

                except Exception as e:
                    retry_count += 1

                    if retry_count < max_retries:
                         _phase_tag = "Win 0" if _in_temp_phase else f"Win {worker_id}"
                         w_log(f"[{_phase_tag}] Retry {retry_count}/{max_retries} for {name} due to: {e}", "warning")

                         # V1 Feature: Specific Crash Recovery "Reset Navigation"
                         try:
                             driver.get("https://secure.datafinch.com")
                             time.sleep(3)
                         except:
                             try: driver.refresh(); time.sleep(3)
                             except: pass

                         # Crash Recovery
                         err_str = str(e).lower()
                         fatal_errors = ["invalid session", "disconnected", "symbols not available", "stacktrace", "chrome instance exited", "localhost", "connection", "timeout", "tab crashed", "httpconnectionpool", "connection aborted", "10054", "10061", "target frame detached", "no such frame", "chrome not reachable"]

                         if any(x in err_str for x in fatal_errors):
                             w_log(f"FATAL BROWSER CRASH ({err_str[:40]}...). Restarting driver...", "warning")
                             try:
                                 if initialize_driver_and_login(headless=is_headless):
                                     current_active_client_id = None
                                     continue # Retry this row with fresh driver
                             except: pass

                             w_log("Driver Restart Failed. Exiting worker.", "error")
                             driver_dead = True
                             break
                    else:
                         cpu = psutil.cpu_percent()
                         ram = psutil.virtual_memory().percent
                         _last_exc = e

                         if not _in_temp_phase:
                             # Win2 retries exhausted — escalate to temp Window 0
                             w_log(f"[Win {worker_id}] {max_retries} consecutive Win2 failures for {name}: {e} | CPU: {cpu}% | RAM: {ram}%. Escalating to temp Window 0...", "warning")

                             # DIAGNOSTIC SCREENSHOT (V1 Feature)
                             try:
                                diag_fname = f"DIAGNOSTIC_WIN{worker_id}_{int(time.time())}.png"
                                diag_path = os.path.join(SCREENSHOT_DIR, diag_fname)
                                driver.save_screenshot(diag_path)
                                w_log(f"Diagnostic screenshot saved: {diag_fname}", "info")
                             except: pass

                         if _temp_phase_count < MAX_TEMP_WIN_RETRIES:
                             # Close existing temp window before opening a new one
                             if _in_temp_phase and _temp_handle:
                                 try:
                                     if _temp_handle in driver.window_handles:
                                         driver.switch_to.window(_temp_handle)
                                         driver.close()
                                 except: pass
                                 try:
                                     if win_main_handle and win_main_handle in driver.window_handles:
                                         driver.switch_to.window(win_main_handle)
                                     elif driver.window_handles:
                                         driver.switch_to.window(driver.window_handles[-1])
                                 except: pass
                                 _temp_handle = None

                             # Open a fresh temp Window 0 for isolated retry
                             try:
                                 driver.execute_script("window.open('about:blank', '_blank');")
                                 _temp_handle = driver.window_handles[-1]
                                 driver.switch_to.window(_temp_handle)
                                 driver.get("https://secure.datafinch.com")
                                 current_active_client_id = None
                                 _in_temp_phase = True
                                 _temp_phase_count += 1
                                 retry_count = 0  # Reset retries for temp window
                                 w_log(f"[Win 0] Temp window opened for {name} (attempt {_temp_phase_count}/{MAX_TEMP_WIN_RETRIES}). Retrying...", "warning")
                             except Exception as _te:
                                 w_log(f"[Win 0] Failed to open temp window: {_te}. Marking as Row Error.", "error")
                                 if _last_exc and "CONTEXT SWITCH FAILED" in str(_last_exc):
                                     failed_clients.add(client_id)
                                 res = row.to_dict()
                                 res["CAT_Status"] = f"WORKER ERROR: {str(_last_exc)[:30]}" if _last_exc else "WORKER ERROR"
                                 res["Risk_Level"] = 5
                                 res["Ensora_Site"] = map_data.get('site', 'N/A') if map_data else 'N/A'
                                 queue_data.put({'extracted': res})
                                 row_success = True
                                 break
                         else:
                             # All Win2 + temp window retries exhausted — final failure
                             w_log(f"[Win 0] All temp retries exhausted for {name}: {e} | CPU: {cpu}% | RAM: {ram}%. Marking as Row Error.", "error")

                             # Reset to clean state for next row
                             try: driver.get("https://secure.datafinch.com")
                             except: pass

                             if _last_exc and "CONTEXT SWITCH FAILED" in str(_last_exc):
                                 failed_clients.add(client_id)

                             # Ensure error is logged to report
                             res = row.to_dict()
                             res["CAT_Status"] = f"WORKER ERROR: {str(_last_exc)[:30]}" if _last_exc else "WORKER ERROR"
                             res["Risk_Level"] = 5
                             res["Ensora_Site"] = map_data.get('site', 'N/A') if map_data else 'N/A'
                             queue_data.put({'extracted': res})

                             # Set row_success to True to prevent infinite loop on poison rows
                             row_success = True
                             break

            # Temp window cleanup — close if still open after the retry loop
            if _temp_handle:
                try:
                    if _temp_handle in driver.window_handles:
                        driver.switch_to.window(_temp_handle)
                        driver.close()
                except: pass
                try:
                    if win_main_handle and win_main_handle in driver.window_handles:
                        driver.switch_to.window(win_main_handle)
                    elif driver.window_handles:
                        driver.switch_to.window(driver.window_handles[-1])
                except: pass
                _temp_handle = None


            processed_count += 1
            with progress_counter.get_lock(): progress_counter.value += 1
            if row_success:
                mark_audited(billing_id)

    except Exception as e:
        import traceback
        w_log(f"FATAL WORKER CRASH: {e}\n{traceback.format_exc()}", "error")
    finally:
        if driver:
            try: driver.quit()
            except: pass

# ==========================================
# MAP UPDATE CLASS
# ==========================================
class CatalystMapper:
    def __init__(self, log_queue=None):
        self.log_queue = log_queue
        self.driver = None

    def log(self, msg, type="INFO"):
        print(f"[Mapper] {msg}")
        if self.log_queue:
            self.log_queue.put({'time': datetime.now().strftime('%H:%M:%S'), 'msg': f"[Mapper] {msg}", 'type': type})

    def run_mapping(self):
        try:
            self.log("Initializing Map Update...", "info")

            # Clean old downloads
            for f in glob.glob(os.path.join(RBT_DOWNLOADS, "*.xlsx")):
                try: os.remove(f)
                except: pass

            options = webdriver.ChromeOptions()
            options.page_load_strategy = 'eager'
            options.add_argument("--audit-bot-id=ota-main")
            options.add_argument("--start-maximized")
            options.add_argument("--no-sandbox")
            options.add_argument("--disable-dev-shm-usage")
            options.add_argument("--disable-gpu")
            options.add_argument("--disable-extensions")
            options.add_argument("--disable-blink-features=AutomationControlled")

            prefs = {"download.default_directory": RBT_DOWNLOADS, "download.prompt_for_download": False}
            options.add_experimental_option("prefs", prefs)
            options.add_experimental_option('excludeSwitches', ['enable-automation'])
            options.add_experimental_option('useAutomationExtension', False)

            # Use pre-validated DRIVER_PATH from startup
            service = Service(DRIVER_PATH)
            if not os.path.exists(DRIVER_PATH):
                # Fallback to backup if available
                backup_path = os.path.join(SCRIPT_DIR, "chromedriver_backup.exe")
                if os.path.exists(backup_path):
                    service = Service(backup_path)

            if os.name == 'nt': service.creationflags = subprocess.CREATE_NO_WINDOW
            self.driver = webdriver.Chrome(service=service, options=options)
            wait = WebDriverWait(self.driver, 45)

            # Login
            self.driver.get("https://secure.datafinch.com")
            wait.until(EC.presence_of_element_located((By.ID, "Username"))).send_keys(ENSORA_USER)
            self.driver.find_element(By.ID, "Password").send_keys(ENSORA_PASS + Keys.ENTER)
            wait.until(EC.presence_of_element_located((By.ID, "mainTabsMenu")))

            # Navigate to Admin
            self.driver.get("https://secure.datafinch.com/Administration")

            # Expand Default Site & Click Students
            tree_expander = wait.until(EC.presence_of_element_located((By.XPATH, "//b[text()='Default Site']/parent::span/preceding-sibling::span[contains(@class, 'tree-hit')]")))
            if "tree-collapsed" in tree_expander.get_attribute("class"):
                self.driver.execute_script("arguments[0].click();", tree_expander)
                time.sleep(2)

            students_link = self.driver.find_element(By.XPATH, "//b[text()='Default Site']/parent::span/parent::div/following-sibling::ul//a[text()='Students']")
            self.driver.execute_script("arguments[0].click();", students_link)

            # Export
            export_btn = wait.until(EC.element_to_be_clickable((By.XPATH, "//a[contains(@href, 'ExportStudentList')]")))
            self.driver.execute_script("arguments[0].click();", export_btn)

            # Wait for Download
            self.log("Waiting for file...", "info")
            dl_file = None
            for i in range(120):
                files = glob.glob(os.path.join(RBT_DOWNLOADS, "*.xlsx"))
                if files:
                    dl_file = max(files, key=os.path.getmtime)
                    break

                # Retry click at 45s mark
                if i == 45:
                    self.log("Download stalling. Re-clicking export...", "warning")
                    try: self.driver.execute_script("arguments[0].click();", export_btn)
                    except: pass

                time.sleep(1)

            if not dl_file:
                self.log("Download Timed Out.", "error")
                return False

            # Process
            self.log(f"Processing {os.path.basename(dl_file)}...", "info")
            df = pd.read_excel(dl_file)
            df = df.replace({np.nan: None})
            student_map = {}
            for _, row in df.iterrows():
                try:
                    raw_code = str(row.iloc[2]) # Column C
                    match = re.search(r'ID:\s*(\d+)', raw_code)
                    if match:
                        cid = match.group(1)
                        student_map[cid] = {
                            "name": f"{str(row.iloc[1]).strip()}, {str(row.iloc[0]).strip()}",
                            "site": str(row.iloc[11]).strip(),
                            "active": str(row.iloc[13]).strip()
                        }
                except: continue

            # Save
            with open(MAP_FILE, 'w') as f:
                json.dump(student_map, f, indent=4)

            self.log(f"Map updated! {len(student_map)} students found.", "success")
            return True

        except Exception as e:
            self.log(f"Map Update Failed: {str(e)}", "error")
            return False
        finally:
            if self.driver: self.driver.quit()

    def fix_missing_ids(self, missing_list):
        """
        Attempts to fix missing IDs by searching for the student and updating
        their Student Code and Custom Field 0 with the CR ID.
        missing_list: [{'name': 'First Last', 'id': '12345'}, ...]
        """
        if not missing_list: return False

        self.log(f"Attempting to fix {len(missing_list)} missing Catalyst IDs...", "info")

        try:
            options = webdriver.ChromeOptions()

            options.add_argument("--audit-bot-id=ota-fixer")
            options.add_argument("--start-maximized")
            options.add_argument("--no-sandbox")
            options.add_argument("--disable-dev-shm-usage")
            options.add_argument("--disable-blink-features=AutomationControlled")
            options.add_experimental_option('excludeSwitches', ['enable-automation'])
            options.add_experimental_option('useAutomationExtension', False)

            service = Service(DRIVER_PATH)
            if os.name == 'nt': service.creationflags = subprocess.CREATE_NO_WINDOW
            self.driver = webdriver.Chrome(service=service, options=options)
            wait = WebDriverWait(self.driver, 20)

            # Login
            self.driver.get("https://secure.datafinch.com")
            wait.until(EC.presence_of_element_located((By.ID, "Username"))).send_keys(ENSORA_USER)
            self.driver.find_element(By.ID, "Password").send_keys(ENSORA_PASS + Keys.ENTER)
            wait.until(EC.presence_of_element_located((By.ID, "mainTabsMenu")))

            fixed_clients = []

            for student in missing_list:
                name = student['name'] # Expected: "First Last"
                cid = student['id']

                try:
                    self.log(f"Fixing: {name} (ID: {cid})...", "info")

                    # 1. Search
                    # Handle Modals first
                    try:
                        btns = self.driver.find_elements(By.XPATH, "//div[@id='cwConfirm']//button | //div[@id='cwAlert']//button")
                        for btn in btns:
                            if btn.is_displayed(): btn.click()
                    except: pass

                    search_trigger = wait.until(EC.element_to_be_clickable((By.ID, "searchfield_chosen")))
                    search_trigger.click()

                    search_box = wait.until(EC.visibility_of_element_located((By.CSS_SELECTOR, "#searchfield_chosen .chosen-search input")))
                    search_box.clear()

                    # Try "Last, First" for better accuracy if possible, otherwise Name provided
                    search_query = name
                    parts = name.strip().split(" ")
                    if len(parts) >= 2:
                        search_query = f"{parts[-1]}, {parts[0]}"
                        target_last = parts[-1].lower()
                    else:
                        target_last = name.lower()

                    search_box.send_keys(search_query)
                    time.sleep(1.5)

                    # Look at dropdown results and click the correct active student
                    results = self.driver.find_elements(By.CSS_SELECTOR, "#searchfield_chosen ul.chosen-results li.active-result")
                    clicked = False
                    for r in results:
                        r_class = r.get_attribute("class")
                        r_text = r.text
                        if "inactive-student" not in r_class and "[inactive]" not in r_text.lower() and "delete" not in r_text.lower():
                            if target_last in r_text.lower():
                                self.driver.execute_script("arguments[0].click();", r)
                                search_box.send_keys(Keys.ENTER)
                                clicked = True
                                break
                    
                    if not clicked:
                        search_box.send_keys(Keys.DOWN)
                        search_box.send_keys(Keys.ENTER)
                        try:
                            go_btn = self.driver.find_element(By.ID, "search")
                            self.driver.execute_script("arguments[0].click();", go_btn)
                        except: pass

                    time.sleep(2)

                    # 2. Check Results (Fuzzy Match Logic)
                    setup_url = "https://secure.datafinch.com/Setup"
                    self.driver.get(setup_url)

                    try:
                        wait.until(EC.url_contains("/Setup"))

                        # VALIDATION: Check Org Name to ensure correct client
                        org_name_el = wait.until(EC.presence_of_element_located((By.ID, "organizationName")))
                        org_text = org_name_el.text.upper()

                        # Check if any part of the name is in the org name
                        parts = name.upper().replace(",", "").split(" ")
                        # Require at least two parts (First/Last) to match for safety
                        match_count = sum(1 for p in parts if p and p in org_text)

                        if match_count < 2:
                            self.log(f"Not found (Name mismatch: '{org_text}' vs '{name}'). Skipping.", "warning")
                            continue

                    except Exception as e:
                        self.log(f"Could not verify Setup for {name}: {e}. Skipping.", "warning")
                        continue

                    # 3. Update Fields
                    formatted_code = f"{name} (ID: {cid})"

                    code_f = wait.until(EC.presence_of_element_located((By.ID, "StudentCode")))
                    # Check if it already has the ID (safety)
                    curr_val = code_f.get_attribute('value')
                    if str(cid) in curr_val:
                        self.log(f"ID {cid} already present in Student Code. Skipping save.", "info")
                        fixed_clients.append(student) # Treat as fixed/verified
                        continue

                    code_f.send_keys(Keys.CONTROL + "a" + Keys.BACKSPACE)
                    code_f.send_keys(formatted_code)

                    id_f = self.driver.find_element(By.ID, "CustomFields_0__Value")
                    id_f.send_keys(Keys.CONTROL + "a" + Keys.BACKSPACE)
                    id_f.send_keys(cid)

                    # 4. Save
                    save_btn = self.driver.find_element(By.XPATH, "//input[@value='Save Changes']")
                    self.driver.execute_script("arguments[0].scrollIntoView(true);", save_btn)
                    save_btn.click()

                    time.sleep(1.5)
                    self.log(f"Successfully updated {name}.", "success")
                    fixed_clients.append(student)

                except Exception as e:
                    self.log(f"Failed to fix {name}: {e}", "error")
                    self.driver.get("https://secure.datafinch.com") # Reset to home

            return fixed_clients

        except Exception as e:
            self.log(f"Fixer Error: {e}", "error")
            return []
        finally:
            if self.driver: self.driver.quit()

def scheduling_worker_task(worker_id, df_chunk, mapping, provider_emails, site_managers, queue_log, queue_data, driver_path, progress_counter, total_rows, ensora_user, ensora_pass):
    global PROVIDER_EMAILS, SITE_MANAGERS
    PROVIDER_EMAILS = provider_emails
    SITE_MANAGERS = site_managers

    time.sleep(worker_id * 1.5)
    driver = None
    wait = None

    def w_log(msg, type="INFO"):
        prog = ""
        try: prog = f"[{progress_counter.value}/{total_rows}] "
        except: pass
        log_msg = f"[SCHEDULING] {prog}[Worker {worker_id}] {msg}"
        queue_log.put({'time': datetime.now().strftime('%H:%M:%S'), 'msg': log_msg, 'type': type})
        print(log_msg)

    def initialize_driver(headless=True):
        nonlocal driver, wait
        if driver:
            try: driver.quit()
            except: pass

        options = webdriver.ChromeOptions()

        options.add_argument("--audit-bot-id=ota-sched")
        options.add_argument("--start-maximized")
        options.add_argument("--window-size=1920,1920")
        options.add_argument("--no-sandbox")
        options.add_argument("--disable-dev-shm-usage")
        options.add_argument("--disable-gpu")
        options.add_argument("--disable-blink-features=AutomationControlled")
        options.add_experimental_option('excludeSwitches', ['enable-automation'])
        options.add_experimental_option('useAutomationExtension', False)
        if headless:
            options.add_argument("--headless=new")

        service = Service(driver_path)
        if os.name == 'nt': service.creationflags = subprocess.CREATE_NO_WINDOW

        driver = webdriver.Chrome(service=service, options=options)
        wait = WebDriverWait(driver, 30)

        # Login
        try:
            driver.get("https://secure.datafinch.com")
            wait.until(EC.presence_of_element_located((By.ID, "Username"))).send_keys(ensora_user)
            driver.find_element(By.ID, "Password").send_keys(ensora_pass + Keys.ENTER)
            wait.until(EC.presence_of_element_located((By.ID, "mainTabsMenu")))
            return True
        except Exception as e:
            w_log(f"Login Failed: {e}", "error")
            return False

    if not initialize_driver(): return

    current_client_id = None

    try:
        for idx, row in df_chunk.iterrows():
            res = {'Id': row.get('Id', 'Unknown')}  # Safety init before retry loop
            for _sched_attempt in range(3):  # up to 2 retries (3 total attempts)
              try:
                client_id_raw = str(row.get('ClientId')).strip()
                if not client_id_raw or client_id_raw.lower() == 'nan' or client_id_raw == 'None':
                    break  # Silently skip empty rows

                client_id = client_id_raw.split('.')[0]
                map_data = mapping.get(client_id)

                if not map_data:
                    w_log(f"Client ID {client_id} not found in map. Skipping.", "warning")
                    break

                name = map_data['name']

                # Context Switch
                if client_id != current_client_id:
                    try:
                        wait.until(EC.element_to_be_clickable((By.ID, "searchfield_chosen"))).click()
                        inp = driver.find_element(By.CSS_SELECTOR, "#searchfield_chosen .chosen-search input")
                        inp.clear(); inp.send_keys(name); time.sleep(1)

                        # Default: Just press Enter
                        inp.send_keys(Keys.ENTER)

                        try: driver.find_element(By.ID, "search").click()
                        except: pass
                        time.sleep(2)

                        # Check for Read-Only Mode (If we accidentally hit Enter on the Inactive duplicate)
                        announcements = driver.find_elements(By.CSS_SELECTOR, "div.announcement h3")
                        is_read_only = any("read-only mode" in a.text.lower() for a in announcements)

                        if is_read_only:
                            w_log(f"Hit Read-Only profile for {name}. Searching for active duplicate...", "warning")
                            wait.until(EC.element_to_be_clickable((By.ID, "searchfield_chosen"))).click()
                            inp = driver.find_element(By.CSS_SELECTOR, "#searchfield_chosen .chosen-search input")
                            inp.clear(); inp.send_keys(name); time.sleep(1.5)

                            results = driver.find_elements(By.CSS_SELECTOR, "#searchfield_chosen ul.chosen-results li.active-result")
                            clicked = False
                            target_last = name.split(',')[0].strip()
                            for r in results:
                                r_class = r.get_attribute("class")
                                r_text = r.text
                                if "inactive-student" not in r_class and "[inactive]" not in r_text.lower() and "delete" not in r_text.lower():
                                    if target_last.lower() in r_text.lower():
                                        driver.execute_script("arguments[0].click();", r)
                                        # ALSO trigger enter so the form submits
                                        inp.send_keys(Keys.ENTER)
                                        clicked = True
                                        break

                            if not clicked:
                                inp.send_keys(Keys.DOWN)
                                inp.send_keys(Keys.ENTER)

                            try: driver.find_element(By.ID, "search").click()
                            except: pass
                            time.sleep(2)

                        current_client_id = client_id
                    except:
                        w_log(f"Context Switch Failed for {name}", "error")
                        initialize_driver() # Reset
                        continue

                # Check Note
                driver.get("https://secure.datafinch.com/Documentation")
                try: wait.until(EC.element_to_be_clickable((By.CSS_SELECTOR, "a[data-tab='SOAPNotes']"))).click()
                except: pass

                # Wait for the Catalyst ajax-loader spinner to disappear before reading note content
                try:
                    WebDriverWait(driver, 15).until(
                        EC.invisibility_of_element_located((By.CSS_SELECTOR, '#contentArea img[src*="ajax-loader"]'))
                    )
                except TimeoutException:
                    pass  # Proceed anyway after timeout

                wait.until(EC.presence_of_element_located((By.CLASS_NAME, "soapNoteResponseData")))

                # Search Logic
                dos_str = str(row.get('DateOfService'))
                t_start = str(row.get('TimeWorkedFrom'))
                t_end = str(row.get('TimeWorkedTo'))

                # Robust Date Parsing
                try:
                    target_date = pd.to_datetime(dos_str).date()
                except:
                    target_date = None

                target_min = parse_time_robust(t_start)
                note_found = False
                res = row.to_dict() # Initialize here
                res['Ensora_Site'] = map_data.get('site', 'Unknown')

                rows_els = driver.find_elements(By.CLASS_NAME, "soapNoteResponseData")
                for r_el in rows_els[:15]: # Check top 15
                    try:
                        cells = r_el.find_elements(By.TAG_NAME, "td")
                        if len(cells) < 5: continue
                        cat_date_str = cells[2].text.strip()
                        cat_time = cells[4].text.strip()

                        # Date Match
                        date_match = False
                        if dos_str in cat_date_str: date_match = True
                        else:
                            try:
                                if pd.to_datetime(cat_date_str).date() == target_date:
                                    date_match = True
                            except: pass

                        if date_match:
                            cat_min = parse_time_robust(cat_time)

                            if target_min is not None and cat_min is not None:
                                if abs(target_min - cat_min) < 30: # 30 min tolerance
                                    note_found = True

                                    # EXTRACT & AUDIT
                                    try:
                                        # Click into note
                                        driver.execute_script("arguments[0].click();", r_el.find_elements(By.TAG_NAME, "td")[1])
                                        wait.until(EC.presence_of_element_located((By.ID, "targetEntryForm")))
                                        time.sleep(1.5)

                                        # Extract
                                        # Wait for iframe/page to stabilize before extracting
                                        time.sleep(IFRAME_STABILIZATION_DELAY)
                                        extractor = CatalystExtractor(driver.page_source)
                                        ext_data = extractor.extract()

                                        # Handle Signature for AI
                                        sig_b64 = None
                                        sig_path_on_disk = None
                                        if "CAT_Signature" in ext_data and str(ext_data["CAT_Signature"]).startswith("data:image"):
                                            try:
                                                import base64
                                                header, encoded = ext_data["CAT_Signature"].split(",", 1)
                                                sig_b64 = encoded

                                                # Save to disk for email attachment
                                                sig_fname = f"sig_sched_{row.get('Id')}.png"
                                                sig_path_on_disk = os.path.join(SCREENSHOT_DIR, sig_fname)
                                                with open(sig_path_on_disk, "wb") as f:
                                                    f.write(base64.b64decode(encoded))
                                                ext_data["Signature_Path"] = sig_path_on_disk
                                            except: pass

                                        # AI Audit
                                        ext_data.update(row.to_dict())
                                        # Add calculated density for RBT AI
                                        skill_data = str(ext_data.get('CAT_Skill_Data', ''))
                                        ext_data["Objective_Target_Count"] = len([line for line in skill_data.split('\n') if 'Target:' in line])

                                        ai_res = analyze_ai_rbt(ext_data, sig_base64=sig_b64)

                                        # Merge Results
                                        res.update(ext_data)
                                        res['AI_Risk'] = ai_res.get('risk', 0)
                                        res['AI_Reason'] = ai_res.get('reason', '')
                                        res['AI_Feedback'] = ai_res.get('feedback', '')
                                        res['ADL_Status'] = ai_res.get('ADL_Status', 'N/A')
                                        res['Educational_Status'] = ai_res.get('Educational_Status', 'N/A')

                                        # ADL Risk Floor Enforcement
                                        _adl_status = str(res.get('ADL_Status', 'NO')).upper().strip()
                                        _current_risk = int(res.get('AI_Risk', 1))
                                        if _adl_status == "YES" and _current_risk < 4:
                                            res['AI_Risk'] = 4
                                            res['AI_Reason'] = (str(res.get('AI_Reason', '')).strip() + " [AUTO-ESCALATED: ADL content detected in narrative.]").strip()
                                        elif _adl_status == "QUESTIONABLE" and _current_risk < 3:
                                            res['AI_Risk'] = 3
                                            _existing_reason = str(res.get('AI_Reason', '')).strip()
                                            _adl_note = "ADL status was flagged as QUESTIONABLE — risk level has been elevated to Level 3."
                                            res['AI_Reason'] = (_existing_reason + " | " + _adl_note) if _existing_reason else _adl_note

                                        driver.back()
                                        time.sleep(1) # Stability
                                    except Exception as e:
                                        w_log(f"Extraction Error: {e}", "warning")
                                        try: driver.back(); time.sleep(1)
                                        except: pass

                                    break
                    except: pass

                if not note_found:
                    w_log(f"Initial scheduling check failed for {row.get('ClientFirstName')} {row.get('ClientLastName')}. Resizing window and re-checking...", "warning")
                    try:
                        driver.set_window_size(1920, 1920)
                        driver.refresh()
                        time.sleep(3)
                        # Wait for the Catalyst ajax-loader spinner to disappear before re-checking
                        try:
                            WebDriverWait(driver, 15).until(
                                EC.invisibility_of_element_located((By.CSS_SELECTOR, '#contentArea img[src*="ajax-loader"]'))
                            )
                        except TimeoutException:
                            pass  # Proceed anyway after timeout
                        wait.until(EC.presence_of_element_located((By.CLASS_NAME, "soapNoteResponseData")))
                        time.sleep(2)
                        
                        rows_els = driver.find_elements(By.CLASS_NAME, "soapNoteResponseData")
                        for i in range(len(rows_els)):
                            try:
                                r_el = driver.find_elements(By.CLASS_NAME, "soapNoteResponseData")[i]
                                cells = r_el.find_elements(By.TAG_NAME, "td")
                                if len(cells) < 5: continue
                                cat_date_str = cells[2].text.strip()
                                cat_time = cells[4].text.strip()
                                date_match = False
                                if dos_str in cat_date_str: date_match = True
                                else:
                                    try:
                                        if pd.to_datetime(cat_date_str).date() == target_date: date_match = True
                                    except: pass
                                if date_match:
                                    cat_min = parse_time_robust(cat_time)
                                    if target_min is not None and cat_min is not None:
                                        if abs(target_min - cat_min) < 30:
                                            note_found = True
                                            w_log("Note found on second check!", "success")
                                            break
                            except: pass
                    except: pass

                # Final Status Set
                res['CAT_Status'] = "NOTE FOUND" if note_found else "NOTE MISSING"
                res['Risk_Level'] = 7
                res['Audit_Timestamp'] = datetime.now().strftime('%H:%M:%S')

                # Screenshot on Missing
                if not note_found:
                    try:
                        # Click SOAP Notes subtab to ensure the correct view is captured
                        try:
                            wait.until(EC.element_to_be_clickable((By.CSS_SELECTOR, "a[data-tab='SOAPNotes']"))).click()
                            time.sleep(1)
                        except Exception as tab_e:
                            w_log(f"SOAP Notes tab click failed (screenshot may show wrong view): {tab_e}", "warning")
                        driver.execute_script("window.scrollTo(0, 0);")
                        fname = f"sched_missing_{row.get('Id')}_{int(time.time())}.png"
                        path = os.path.join(SCREENSHOT_DIR, fname)
                        driver.save_screenshot(path)
                        res['Screenshot_Filename'] = fname
                    except Exception as e:
                        w_log(f"Screenshot Error: {e}", "warning")

                # --- EMAIL LOGIC ---
                prov_id = str(row.get('ProviderId')).split('.')[0]
                prov_name = f"{row.get('ProviderFirstName')} {row.get('ProviderLastName')}"
                client_name = f"{row.get('ClientFirstName')} {row.get('ClientLastName')}"

                email_body = ""
                issue_type = ""
                scr_path = None

                if note_found:
                    issue_type = "Unconverted Session (Note Found)"

                    if res.get('AI_Risk', 0) >= 3:
                        # RICH HTML BODY FOR RISK
                        email_body = f"""
                        <div style="font-family: Arial, sans-serif; color: #333;">
                            <p>Our system detected an <b>unconverted session</b> on your schedule for <b>{client_name}</b> on <b>{dos_str}</b> ({t_start} - {t_end}).</p>
                            <p>A matching SOAP Note was found, but it has been flagged for compliance issues.</p>
                            <p><b>Please convert this session in CentralReach immediately, but first review the following audit feedback:</b></p>

                            <div style="background-color: #fee2e2; border: 1px solid #ef4444; padding: 15px; border-radius: 8px; margin: 20px 0;">
                                <h3 style="color: #b91c1c; margin-top: 0;">Compliance Flag</h3>
                                <p style="margin: 5px 0;"><b>Issue:</b> {res.get('AI_Reason')}</p>
                                <p style="margin: 5px 0;"><b>Auditor Feedback:</b> {res.get('AI_Feedback')}</p>
                            </div>

                            <div style="background-color: #f8fafc; padding: 15px; border-radius: 8px; border: 1px solid #e2e8f0;">
                                <h4 style="margin-top: 0; color: #475569; border-bottom: 1px solid #cbd5e1; padding-bottom: 5px;">Extracted Narrative</h4>
                                <div style="font-family: monospace; white-space: pre-wrap; font-size: 0.85em; color: #334155;">{str(res.get('CAT_Narrative_Notes', 'No narrative text found.')).replace(chr(10), '<br>')}</div>
                            </div>

                            <div style="background-color: #f8fafc; padding: 15px; border-radius: 8px; border: 1px solid #e2e8f0; margin-top: 20px;">
                                <h4 style="margin-top: 0; color: #475569; border-bottom: 1px solid #cbd5e1; padding-bottom: 5px;">Skill Acquisition Data</h4>
                                <div style="font-family: monospace; white-space: pre-wrap; font-size: 0.85em; color: #334155;">{str(res.get('CAT_Skill_Data', 'No skill data found.')).replace(chr(10), '<br>')}</div>
                            </div>

                            <div style="background-color: #f8fafc; padding: 15px; border-radius: 8px; border: 1px solid #e2e8f0; margin-top: 20px;">
                                <h4 style="margin-top: 0; color: #475569; border-bottom: 1px solid #cbd5e1; padding-bottom: 5px;">Behavior Data</h4>
                                <div style="font-family: monospace; white-space: pre-wrap; font-size: 0.85em; color: #334155;">{str(res.get('CAT_Behaviors', 'No behavior data found.')).replace(chr(10), '<br>')}</div>
                            </div>
                        </div>
                        """
                        # Attachment
                        if res.get('Signature_Path'):
                            scr_path = res['Signature_Path']
                    else:
                        # STANDARD BODY
                        email_body = f"""
                        <p>Our system detected an <b>unconverted session</b> on your schedule for <b>{client_name}</b> on <b>{dos_str}</b> ({t_start} - {t_end}).</p>
                        <p>A matching SOAP Note was found in Catalyst/Ensora.</p>
                        <p><b>Please convert this session in CentralReach immediately.</b></p>
                        """
                else:
                    issue_type = "Unconverted Session (No Note)"
                    if 'Screenshot_Filename' in res:
                        scr_path = os.path.join(SCREENSHOT_DIR, res['Screenshot_Filename'])

                    email_body = f"""
                    <p>Our system detected an <b>unconverted session</b> on your schedule for <b>{client_name}</b> on <b>{dos_str}</b> ({t_start} - {t_end}).</p>
                    <p><b>No matching SOAP Note was found.</b></p>
                    <p>If this session occurred, please submit your documentation and convert the appointment.</p>
                    <p>If this session did NOT occur, please remove it from your schedule or mark it as cancelled.</p>
                    """

                queue_data.put({'extracted': res})

                # Queue Email
                w_log(f"Queuing Email to {prov_id}...", "info")
                send_provider_email(prov_id, prov_name, client_name, issue_type, email_body, screenshot_path=scr_path, email_queue=queue_data, billing_id=None)

                w_log(f"Processed {client_name}: {res['CAT_Status']}", "success" if note_found else "warning")

                with progress_counter.get_lock():
                    progress_counter.value += 1

                break  # Row processed successfully — exit retry loop

              except Exception as e:
                if _sched_attempt < 2:
                    w_log(f"Row {res.get('Id', 'Unknown')} failed (attempt {_sched_attempt + 1}): {e}. Retrying in {ROW_RETRY_DELAY}s...", "warning")
                    time.sleep(ROW_RETRY_DELAY)
                    try:
                        driver.refresh()
                    except Exception:
                        initialize_driver()
                    time.sleep(2)
                else:
                    w_log(f"Row Error on ID {res.get('Id', 'Unknown')}: {e}", "error")
                    try: driver.get("https://secure.datafinch.com")
                    except: initialize_driver()

    except Exception as e:
        w_log(f"Worker Crash: {e}", "error")
    finally:
        if driver: driver.quit()

# ==========================================
# UNIFIED AUDIT CONTROLLER
# ==========================================
# This is the main orchestration class that manages the audit lifecycle, including:
# 1. Background worker coordination (BCBA, RBT, Scheduling)
# 2. CentralReach session persistence (Session Keeper)
# 3. Real-time log/event streaming to the Flask UI
# 4. Report generation and dispatch
class UnifiedAuditController:
    def __init__(self):
        """Initializes queues, history buffers, and starts background listeners/workers."""
        self.bcba_queue = multiprocessing.Queue()
        self.rbt_queue = multiprocessing.Queue()
        self.scheduling_queue = multiprocessing.Queue()
        self.bcba_history = []
        self.rbt_history = []
        self.scheduling_history = []
        self.full_log_history = [] + GLOBAL_LOG_BUFFER # Consolidated log entries for the UI dashboard
        self.driver = None # Shared Selenium Driver instance
        self.driver_lock = threading.Lock() # Lock for shared driver operations
        self.is_early_run = False
        self.mapping = {} # Client/Provider ID mappings for automation
        self.scheduled_time = "00:05 (Daily)"
        self.last_run_date = None
        self.is_auditing = False # Global lock to prevent overlapping audit runs
        self._load_map()
        self._load_session()

        # Start Listeners: Consume events from worker processes and update the UI history
        threading.Thread(target=self._listener_bcba, daemon=True).start()
        threading.Thread(target=self._listener_rbt, daemon=True).start()
        threading.Thread(target=self._listener_scheduling, daemon=True).start()

        # Start Email Worker: Consumes a thread-safe queue to send individual provider notifications
        threading.Thread(target=background_email_sender, daemon=True).start()

        # Start Session Keeper: Maintains a live login session with CentralReach
        # threading.Thread(target=self._session_keeper, daemon=True).start()

    def _session_keeper(self):
        """Keeps the CentralReach session alive. (Disabled to prevent invalid session id crashes)"""
        pass

    def _listener_scheduling(self):
        while True:
            try:
                while not self.scheduling_queue.empty():
                    item = self.scheduling_queue.get()

                    # BRIDGE EMAIL TASKS
                    if item.get('type') == 'SEND_EMAIL':
                        PENDING_EMAIL_QUEUE.put(item)
                        msg = f">>> [Bridge] Queued Email for {item.get('provider_id')} (Type: {item.get('type')})"
                        print(msg)
                        self.full_log_history.append({'time': datetime.now().strftime('%H:%M:%S'), 'msg': msg, 'type': 'info'})
                        continue

                    if item.get('msg'):
                        self.full_log_history.append(item)

                    if item.get('extracted'):
                        self.scheduling_history.append(item)

                    # Keep history manageable
                    if len(self.scheduling_history) > 1000:
                        self.scheduling_history = self.scheduling_history[-1000:]
                time.sleep(0.1)
            except: pass

    def force_report(self, report_type, target_location="all"):
        """Manually trigger report generation and emailing based on current history."""
        try:
            msg = []
            if report_type in ["bcba", "both"]:
                self.log_bcba("Manual Trigger: Generating BCBA Report...", "warning")
                bcba_results = [x['extracted'] for x in self.bcba_history if isinstance(x, dict) and x.get('extracted')]
                if bcba_results:
                    self._save_bcba_report(bcba_results)
                    msg.append("BCBA Report Sent")
                else:
                    msg.append("No BCBA Data to Report")

                # Also generate logs
                self._generate_and_send_logs()
                msg.append("Logs Sent")

            if report_type in ["rbt", "both"]:
                self.log_rbt("Manual Trigger: Generating RBT Report...", "warning")
                # RBT history contains logs and data.
                rbt_results = [x['extracted'] for x in self.rbt_history if isinstance(x, dict) and x.get('extracted')]
                if rbt_results:
                    self._save_rbt_report(rbt_results, finalize=True, target_location=target_location)
                    msg.append(f"RBT Report Sent ({target_location})")
                else:
                    msg.append("No RBT Data to Report")

            return True, ", ".join(msg)
        except Exception as e:
            return False, str(e)

    # (DB Init Removed)

    def _load_session(self):
        if os.path.exists(SESSION_FILE):
            try:
                today_str = datetime.now().strftime('%Y-%m-%d')
                with open(SESSION_FILE, 'r') as f:
                    data = json.load(f)

                    # Extract config
                    config = None
                    if isinstance(data, list):
                         config = next((i for i in data if isinstance(i, dict) and i.get('type') == 'config'), None)
                    elif isinstance(data, dict):
                         config = data

                    if config:
                         self.scheduled_time = config.get('scheduled_time', "00:05 (Daily)")
                         self.last_run_date = config.get('last_run_date')

                    # ONLY RESTORE HISTORY IF IT IS FROM TODAY
                    if self.last_run_date == today_str:
                        if isinstance(data, list):
                             self.bcba_history = []
                             self.rbt_history = []
                             self.full_log_history = []

                             for item in data:
                                 if item.get('type') == 'config': continue

                                 # Restore global log
                                 if item.get('msg'):
                                     self.full_log_history.append(item)

                                 msg = str(item.get('msg', ''))
                                 if '[BCBA]' in msg:
                                     self.bcba_history.append(item)
                                 elif '[RBT]' in msg: # Matches both [RBT] and [RBT-Location]
                                     self.rbt_history.append(item)
                                 elif item.get('extracted'):
                                    # Fallback: Try to guess based on fields if msg missing
                                    ex = item['extracted']
                                    if 'Note_Text' in ex: self.bcba_history.append(item) # BCBA has Note_Text
                                    else: self.rbt_history.append(item) # RBT default
                    else:
                        global_log(f">>> [SESSION] Day rolled over from {self.last_run_date}. Clearing history cache.")
                        self.bcba_history = []
                        self.rbt_history = []
                        self.scheduling_history = []
                        self.full_log_history = []
                        self.last_run_date = today_str # Update to today
            except: pass

    def _save_session(self):
        try:
            # We save a list that includes history + a config object
            # Combine histories for persistence (optional, but good for UI restore)
            combined_history = list(self.bcba_history) + list(self.rbt_history)

            # Remove old config if present
            combined_history = [i for i in combined_history if i.get('type') != 'config']

            # Add current config
            combined_history.append({
                'type': 'config',
                'scheduled_time': self.scheduled_time,
                'last_run_date': self.last_run_date
            })

            def safe_serialize(obj):
                if isinstance(obj, float) and np.isnan(obj): return None
                return str(obj)

            with open(SESSION_FILE, 'w') as f:
                json.dump(combined_history, f, default=safe_serialize)
        except Exception as e:
            print(f"Session save error: {e}")

    def _load_map(self):
        if os.path.exists(MAP_FILE):
            try:
                with open(MAP_FILE, 'r') as f: self.mapping = json.load(f)
            except: pass

    def _listener_bcba(self):
        buffer = []
        all_results = []

        while True:
            try:
                while not self.bcba_queue.empty():
                    item = self.bcba_queue.get()

                    if item.get('msg'):
                        if item.get('msg') == "FINALIZE_BCBA_RUN":
                            self._save_bcba_report(all_results, finalize=True)
                            all_results = []
                            continue

                        self.bcba_history.append(item)
                        self.full_log_history.append(item) # Add to global log

                    if item.get('extracted'):
                        ex = item['extracted']
                        buffer.append(ex)
                        all_results.append(ex)

                        bid = str(ex.get('Entry_ID'))
                        self.bcba_history = [x for x in self.bcba_history if not (isinstance(x, dict) and x.get('extracted') and str(x['extracted'].get('Entry_ID')) == bid)]
                        self.bcba_history.append(item)

                        # --- Level 1 Skip Tracking ---
                        try:
                            rl = int(ex.get('Risk_Score', 0))
                            reason = str(ex.get('Risk_Reason', '')).upper()
                            if rl == 1 and "MISMATCH" not in reason:
                                import sqlite3
                                l1_db_path = os.path.join(BASE_FOLDER, "level1_skips_bcba.db")
                                conn = sqlite3.connect(l1_db_path, timeout=60)
                                c = conn.cursor()
                                c.execute("CREATE TABLE IF NOT EXISTS level1_skips (id TEXT PRIMARY KEY)")
                                c.execute("INSERT OR IGNORE INTO level1_skips (id) VALUES (?)", (bid,))
                                conn.commit()
                                conn.close()
                        except Exception as e:
                            pass

                if len(buffer) >= 20:
                    self._save_bcba_report(all_results, finalize=False)
                    buffer = []

                # Keep last 2000 items
                if len(self.bcba_history) > 2000:
                    self.bcba_history = self.bcba_history[-2000:]

                time.sleep(0.1)
            except: pass

    def _listener_rbt(self):
        buffer = []
        all_results = []
        conn = None

        while True:
            try:
                while not self.rbt_queue.empty():
                    item = self.rbt_queue.get()

                    # BRIDGE EMAIL TASKS
                    if item.get('type') == 'SEND_EMAIL':
                        PENDING_EMAIL_QUEUE.put(item)
                        msg = f">>> [Bridge] Queued Email for {item.get('provider_id')} (Type: {item.get('type')})"
                        print(msg)
                        self.full_log_history.append({'time': datetime.now().strftime('%H:%M:%S'), 'msg': msg, 'type': 'info'})
                        continue

                    # Pass-through for compliance data
                    if item.get('type') == 'compliance_data':
                        self.rbt_history.append(item)
                        continue

                    # Only add to LOG history if it's a log entry
                    if item.get('msg'):
                        self.rbt_history.append(item)
                        self.full_log_history.append(item)

                    if item.get('msg') == "FINALIZE_RUN":
                        # self._save_rbt_report(all_results, finalize=True) # Report handled per-location
                        self._save_rbt_report(all_results, finalize=False)
                        all_results = []
                        continue

                    if item.get('type') == 'missing_email':
                        val = item.get('provider')
                        if val and val not in MISSING_EMAILS:
                            MISSING_EMAILS.append(val)
                        continue

                    if item.get('extracted'):
                        ex = item['extracted']
                        ex['Audit_Timestamp'] = time.time()
                        buffer.append(ex)
                        all_results.append(ex)

                        # DEDUPLICATE HISTORY: Remove old entries with same ID to keep UI clean
                        bid = str(ex.get('Id'))
                        self.rbt_history = [x for x in self.rbt_history if not (isinstance(x, dict) and x.get('extracted') and str(x['extracted'].get('Id')) == bid)]

                        self.rbt_history.append(item) # Add to history for streaming and verification

                        # --- Level 1 Skip Tracking ---
                        try:
                            rl = int(ex.get('Risk_Level', 0))
                            status = str(ex.get('CAT_Status', '')).upper()

                            if rl == 1 and "TIME MISMATCH" not in status:
                                import sqlite3
                                l1_db_path = os.path.join(BASE_FOLDER, "level1_skips.db")
                                conn = sqlite3.connect(l1_db_path, timeout=60)
                                c = conn.cursor()
                                c.execute("CREATE TABLE IF NOT EXISTS level1_skips (id TEXT PRIMARY KEY)")
                                c.execute("INSERT OR IGNORE INTO level1_skips (id) VALUES (?)", (bid,))
                                conn.commit()
                                conn.close()
                        except Exception as e:
                            pass

                # Save Temp Batch every 20 items
                if len(buffer) >= 20:
                    self._save_rbt_report(all_results, finalize=False)
                    buffer = []

                if len(self.rbt_history) > 5000: self.rbt_history = self.rbt_history[-5000:]
                time.sleep(0.1)
            except: pass

    def _save_rbt_report(self, results, finalize=False, target_location="all", custom_email=None):
        if not results: return
        try:
            # Create working copy from provided results
            df = pd.DataFrame(results)

            # DEDUPLICATION: Ensure one row per Billing ID
            if 'Id' in df.columns:
                df.drop_duplicates(subset=['Id'], keep='last', inplace=True)

            # Ensure Numeric Risk for Styling
            if 'Risk_Level' in df.columns:
                df['Risk_Level'] = pd.to_numeric(df['Risk_Level'], errors='coerce').fillna(0).astype(int)

            # Truncate long strings to fit Excel cell limit
            for col in df.columns:
                if df[col].dtype == 'object':
                    df[col] = df[col].astype(str).str.slice(0, 32000)

            if finalize:
                # Column Renaming Map
                rename_map = {
                    'TimeWorkedFrom': 'CR Start Time', 'TimeWorkedTo': 'CR End Time',
                    'ADL_Status': 'ADL Flag', 'Educational_Status': 'Educational Flag',
                    'Signature_Status': 'Signature Status', 'POS_Status': 'Place of Service Match',
                    'Screenshot_Drive_Link': 'Screenshot_Link', 'CAT_Signature': 'Signature File'
                }

                desired_order = [
                    'Risk_Level', 'CAT_Status', 'DateOfService', 'CR Start Time', 'CR End Time',
                    'ClientFirstName', 'ClientLastName', 'ProviderFirstName', 'ProviderLastName',
                    'ProcedureCode', 'AI_Reason', 'CAT_Narrative_Notes', 'CAT_Skill_Data',
                    'CAT_Behaviors', 'Objective_Target_Count', 'ADL Flag', 'Educational Flag',
                    'Signature Status', 'PayorName', 'Full_Address', 'Conflict_ID',
                    'Catalyst_Mapped_Name', 'Ensora_Site', 'Is_AI_Note', 'Template_Type',
                    'CAT_Place_Of_Service', 'CAT_Goals', 'CAT_Barriers', 'CAT_Techniques',
                    'CAT_Client_Response', 'CAT_Progress', 'CAT_Atypical', 'CAT_SCDs',
                    'CAT_RRBs', 'Id', 'ClientId', 'LocationDescription', 'CAT_Date',
                    'CAT_Session_Time', 'CAT_Provider', 'Educational', 'Place of Service Match',
                    'Catalyst_Site', 'Screenshot_Link', 'Signature File'
                ]

                # Process per Site
                unique_sites = df['Ensora_Site'].unique() if 'Ensora_Site' in df.columns else ['Unknown']

                if target_location != "all":
                    unique_sites = [s for s in unique_sites if str(s).strip() == str(target_location).strip()]

                for site in unique_sites:
                    if not site or str(site).lower() == 'nan': continue

                    # 1. Filter current session results for this site
                    site_df = df[df['Ensora_Site'] == site].copy()

                    # 2. LEVEL 6 VERIFICATION (Sync Check)
                    # Use history logs as the 'Source of Truth' for what should be there
                    expected_missing = len([x for x in self.rbt_history if x.get('msg') and f"[{site}]" in x['msg'] and "Missing:" in x['msg']])
                    actual_missing = len(site_df[site_df['Risk_Level'] == 6]) if not site_df.empty else 0

                    if actual_missing < expected_missing:
                        self.log_rbt(f"🚨 SYNC DELAY: {site} expected {expected_missing} Missing Notes, but only found {actual_missing}. Re-syncing...", "warning")
                        time.sleep(4)
                        # Pull the latest data directly from the history list (which we fixed to include extracted items)
                        latest_loc_results = []
                        for item in self.rbt_history:
                            if isinstance(item, dict) and item.get('extracted'):
                                ex = item['extracted']
                                if str(ex.get('Ensora_Site', '')).strip() == str(site).strip():
                                    latest_loc_results.append(ex)

                        site_df = pd.DataFrame(latest_loc_results)
                        if 'Risk_Level' in site_df.columns:
                            site_df['Risk_Level'] = pd.to_numeric(site_df['Risk_Level'], errors='coerce').fillna(0).astype(int)

                        actual_missing = len(site_df[site_df['Risk_Level'] == 6]) if not site_df.empty else 0
                        self.log_rbt(f"🔄 Re-sync complete for {site}. New count: {actual_missing}/{expected_missing}", "info")

                    if not site_df.empty:
                        self.log_rbt(f"✅ Verified: {site} report contains {len(site_df)} items ({actual_missing} Missing Notes).", "success")

                        fn = os.path.join(RBT_FOLDER, f"AUDIT_{site}_{datetime.now().strftime('%Y%m%d')}.xlsx")

                        # Formatting and Sorting
                        site_df.rename(columns=rename_map, inplace=True)
                        final_cols = [c for c in desired_order if c in site_df.columns]
                        site_df = site_df[final_cols]
                        site_df.sort_values(by='Risk_Level', ascending=False, inplace=True)

                        with pd.ExcelWriter(fn, engine='xlsxwriter') as writer:
                            site_df.to_excel(writer, index=False, sheet_name='Audit Data')
                            wb, ws = writer.book, writer.sheets['Audit Data']
                            ws.freeze_panes(1, 0)
                            ws.autofilter(0, 0, len(site_df), len(site_df.columns) - 1)
                            ws.set_default_row(20)

                            fmt_6 = wb.add_format({'bg_color': '#8B0000', 'font_color': '#FFFFFF'})
                            fmt_5 = wb.add_format({'bg_color': '#FF0000', 'font_color': '#FFFFFF'})
                            fmt_4 = wb.add_format({'bg_color': '#FFA500'})
                            fmt_3 = wb.add_format({'bg_color': '#FFFF00'})
                            fmt_2 = wb.add_format({'bg_color': '#ADD8E6'})
                            fmt_1 = wb.add_format({'bg_color': '#90EE90'})

                            if 'Risk_Level' in site_df.columns:
                                r_idx = site_df.columns.get_loc('Risk_Level')
                                r_letter = chr(65 + r_idx) if r_idx < 26 else 'Z'
                                for level, fmt in [(6, fmt_6), (5, fmt_5), (4, fmt_4), (3, fmt_3), (2, fmt_2), (1, fmt_1)]:
                                    ws.conditional_format(1, 0, len(site_df), len(site_df.columns) - 1, {
                                        'type': 'formula', 'criteria': f'=${r_letter}2={level}', 'format': fmt
                                    })

                        # Recipients and Delivery
                        if custom_email:
                            recipients = [custom_email]
                        else:
                            recipients = REPORT_RECEIVERS.copy()
                            managers = SITE_MANAGERS.get(site, [])
                            if not managers:
                                norm_loc = str(site).replace(" ", "").upper()
                                for k, v in SITE_MANAGERS.items():
                                    if str(k).replace(" ", "").upper() == norm_loc:
                                        managers = v; break
                            if isinstance(managers, str): managers = [managers]
                            for m in managers:
                                if m and m.strip() and m not in recipients: recipients.append(m.strip())

                        drive_link = upload_to_drive_global(fn)

                        # Only attach file if drive upload failed
                        attachment = fn if "Upload Failed" in drive_link else None

                        send_report_email(
                            recipients,
                            f"Site Audit Report: {site}",
                            f"The automated clinical documentation audit for {site} is complete. Please access the report via the link below:\n\n{drive_link}",
                            drive_link=drive_link,
                            attachment_path=attachment
                        )
            else:
                # Simple Temp Save
                fn = os.path.join(RBT_FOLDER, "LIVE_RBT_REPORT.xlsx")
                try:
                    df.to_excel(fn, index=False)
                except PermissionError:
                    fallback_fn = os.path.join(RBT_FOLDER, f"LIVE_RBT_REPORT_{int(time.time())}.xlsx")
                    self.log_rbt(f"LIVE_RBT_REPORT is locked (likely open in Excel). Saved as {fallback_fn} instead.", "warning")
                    try: df.to_excel(fallback_fn, index=False)
                    except: pass
        except Exception as e:
            print(f"RBT Report Error: {e}")

    def _save_bcba_report(self, results, finalize=True):
        if not results: return
        try:
            fn = os.path.join(BCBA_FOLDER, f"BCBA_AUDIT_REPORT_{datetime.now().strftime('%Y%m%d')}.xlsx")
            df = pd.DataFrame(results)

            # Rename for Clarity
            if 'Date' in df.columns:
                df.rename(columns={
                    'Date': 'Timesheet_Date',
                    'Time_Range': 'Timesheet_Time',
                    'Start_Time': 'Note_Start_Time',
                    'End_Time': 'Note_End_Time',
                    'Note_Date_Found': 'Note_Date'
                }, inplace=True)

            # COLUMN ORDERING
            new_order = [
                'Service_Code', 'Risk_Score', 'Risk_Reason', 'Signature_Status', 'Note_Text', 'AI_Feedback',
                'Timesheet_Date', 'Timesheet_Time', 'Note_Date', 'Note_Start_Time', 'Note_End_Time',
                'Provider_Name', 'Provider_ID', 'Client_Name', 'Client_ID', 'Entry_ID', 'Payor', 'Location'
            ]
            existing = [c for c in new_order if c in df.columns]
            df = df[existing]

            # Ensure Risk_Score is numeric
            if 'Risk_Score' in df.columns:
                df['Risk_Score'] = pd.to_numeric(df['Risk_Score'], errors='coerce').fillna(0).astype(int)

            # SORT BY RISK
            df = df.sort_values(by='Risk_Score', ascending=False)

            # SAVE WITH FORMATTING
            with pd.ExcelWriter(fn, engine='xlsxwriter') as writer:
                df.to_excel(writer, index=False, sheet_name='BCBA Audit')
                wb = writer.book
                ws = writer.sheets['BCBA Audit']

                # Freeze Top Row & Add AutoFilter
                ws.freeze_panes(1, 0)
                ws.autofilter(0, 0, len(df), len(df.columns) - 1)

                # Formats
                fmt_red = wb.add_format({'bg_color': '#FFC7CE', 'font_color': '#9C0006'})
                fmt_orange = wb.add_format({'bg_color': '#FFEB9C', 'font_color': '#9C6500'})
                fmt_green = wb.add_format({'bg_color': '#C6EFCE', 'font_color': '#006100'})

                # Apply Risk Level Formatting
                if 'Risk_Score' in df.columns:
                    r_idx = df.columns.get_loc('Risk_Score')
                    r_letter = chr(65 + r_idx) if r_idx < 26 else 'Z'
                    ws.conditional_format(1, 0, len(df), len(df.columns)-1, {
                        'type': 'formula', 'criteria': f'=${r_letter}2>=4', 'format': fmt_red
                    })
                    ws.conditional_format(1, 0, len(df), len(df.columns)-1, {
                        'type': 'formula', 'criteria': f'=${r_letter}2=3', 'format': fmt_orange
                    })
                    ws.conditional_format(1, 0, len(df), len(df.columns)-1, {
                        'type': 'formula', 'criteria': f'=${r_letter}2<=2', 'format': fmt_green
                    })

            if finalize:
                drive_link = upload_to_drive_global(fn)

                # Add Managers for BCBA Report
                bcba_recipients = REPORT_RECEIVERS.copy()
                bcba_recipients.extend(["nicholas.dodds@ontargetaba.com", "brittany.baird@ontargetaba.com"])

                send_report_email(
                    bcba_recipients,
                    f"BCBA Audit Report - {getattr(self, 'audit_date', datetime.now().strftime('%Y-%m-%d'))}",
                    "The automated BCBA billing audit has completed. Please find the report linked below via Google Drive.",
                    drive_link=drive_link
                )
                self.log_bcba("Report Generated and Emailed.", "success")
            else:
                self.log_bcba("Progress saved locally.", "info")

        except Exception as e:
            self.log_bcba(f"Reporting Error: {e}", "error")

    def log_bcba(self, msg, type="info", payload=None):
        data = {'time': datetime.now().strftime('%H:%M:%S'), 'msg': msg, 'type': type}
        if payload: data['extracted'] = payload
        self.bcba_queue.put(data)
        print(f"[BCBA] {msg}")

    def log_rbt(self, msg, type="info", payload=None):
        data = {'time': datetime.now().strftime('%H:%M:%S'), 'msg': msg, 'type': type}
        if payload: data['extracted'] = payload
        self.rbt_queue.put(data)
        print(f"[RBT] {msg}")

    # --- SHARED LOGIN LOGIC ---
    def setup_driver_and_login(self):
        if self.driver:
            try:
                self.log_bcba("Checking existing shared driver session...", "info")
                # Check if it's still alive and logged in
                _ = self.driver.current_url
                self.driver.get("https://members.centralreach.com/")
                time.sleep(2)
                if "login.centralreach" not in self.driver.current_url.lower():
                    self.log_bcba("Shared driver is already active and logged in. Reusing session.", "success")
                    return True
                else:
                    self.log_bcba("Session expired or logged out. Re-authenticating...", "warning")
            except Exception as e:
                self.log_bcba(f"Existing driver unresponsive ({e}). Relaunching...", "warning")
                try: self.driver.quit()
                except: pass
                self.driver = None

        self.log_bcba("Launching Shared Driver...", "info")

        BOT_PROFILE = os.path.join(SCRIPT_DIR, "bot_profile")

        def create_driver(clean_profile=False, force_update_driver=False):
            options = webdriver.ChromeOptions()
            options.page_load_strategy = 'eager'
            options.add_argument("--audit-bot-id=ota-unified")
            options.add_argument("--start-maximized")
            options.add_argument("--remote-debugging-port=9222") # Stability Fix
            options.add_argument("--no-sandbox")
            options.add_argument("--disable-dev-shm-usage")
            options.add_argument("--disable-blink-features=AutomationControlled")

            # CapSolver extension is pre-installed in the bot_profile directory
            if not clean_profile:
                options.add_argument(f"--user-data-dir={BOT_PROFILE}")
            else:
                # Use a temp profile if main is corrupted
                temp_profile = os.path.join(SCRIPT_DIR, "temp_profile_" + str(int(time.time())))
                options.add_argument(f"--user-data-dir={temp_profile}")

            # Set Download Preferences
            prefs = {"download.default_directory": RBT_DOWNLOADS, "download.prompt_for_download": False}
            options.add_experimental_option("prefs", prefs)
            options.add_experimental_option('excludeSwitches', ['enable-automation'])
            options.add_experimental_option('useAutomationExtension', False)

            # Robust Service Creation - use pre-validated DRIVER_PATH
            # force_update_driver parameter is now ignored since driver is updated at startup
            service = Service(DRIVER_PATH)
            if not os.path.exists(DRIVER_PATH):
                # Fallback to backup if main driver is missing
                backup_path = os.path.join(SCRIPT_DIR, "chromedriver_backup.exe")
                if os.path.exists(backup_path):
                    service = Service(backup_path)
                else:
                    raise FileNotFoundError(f"ChromeDriver not found at {DRIVER_PATH}")

            if os.name == 'nt': service.creationflags = subprocess.CREATE_NO_WINDOW

            return webdriver.Chrome(service=service, options=options)

        # Multi-attempt retry with automatic driver updates and profile recovery
        driver_created = False
        for attempt in range(4):
            try:
                if attempt == 0:
                    # Attempt 1: Standard Profile with Local Driver
                    kill_orphan_chrome()
                    clean_profile_locks(BOT_PROFILE)
                    wait_for_port_free(9222)
                    self.driver = create_driver(clean_profile=False, force_update_driver=False)
                elif attempt == 1:
                    # Attempt 2: Standard Profile with Updated Driver (version mismatch fix)
                    self.log_bcba("Updating ChromeDriver to match browser version...", "warning")
                    kill_orphan_chrome()
                    wait_for_port_free(9222)
                    self.driver = create_driver(clean_profile=False, force_update_driver=True)
                elif attempt == 2:
                    # Attempt 3: Clean Profile with Local Driver (profile corruption recovery)
                    self.log_bcba("Retrying with TEMPORARY profile...", "warning")
                    kill_orphan_chrome()
                    wait_for_port_free(9222)
                    self.driver = create_driver(clean_profile=True, force_update_driver=False)
                else:
                    # Attempt 4: Clean Profile with Updated Driver (combined recovery)
                    self.log_bcba("Final attempt: Clean profile + Updated driver...", "warning")
                    kill_orphan_chrome()
                    wait_for_port_free(9222)
                    self.driver = create_driver(clean_profile=True, force_update_driver=True)

                driver_created = True
                break
            except Exception as e:
                error_str = str(e).lower()
                self.log_bcba(f"Driver Crash with Profile (Attempt {attempt + 1}): {e}", "warning")

                # Check if this is a version mismatch error
                if "session not created" in error_str or "sessionnotcreatedexception" in error_str:
                    if "version" in error_str or "chromedriver" in error_str:
                        # Version mismatch detected - skip to driver update attempt
                        if attempt == 0:
                            continue

                # If this is the last attempt, log critical failure
                if attempt == 3:
                    self.log_bcba(f"Critical Driver Failure after all attempts: {e}", "error")
                    return False

                time.sleep(2)  # Brief pause between attempts

        if not driver_created:
            self.log_bcba("Failed to create driver after all attempts", "error")
            return False

        wait = WebDriverWait(self.driver, 45)

        # Cleanup Tabs
        if len(self.driver.window_handles) > 1:
            for h in self.driver.window_handles[1:]:
                self.driver.switch_to.window(h)
                self.driver.close()
            self.driver.switch_to.window(self.driver.window_handles[0])

        # Login
        self.log_bcba("Logging into CentralReach...", "info")
        self.driver.get("https://login.centralreach.com/login")

        # PERSISTENT SESSION: Clearing cookies and cache to reset Captcha state while keeping the profile
        try:
            self.log_bcba("Clearing session cookies/cache to reset Captcha state...", "info")
            self.driver.delete_all_cookies()
            try:
                self.driver.execute_script("window.localStorage.clear();")
                self.driver.execute_script("window.sessionStorage.clear();")
            except: pass
            time.sleep(1)
            self.driver.refresh()
            time.sleep(3)
        except Exception as e:
            self.log_bcba(f"Session cleanup warning: {e}", "warning")

        # Force focus
        try:
            self.driver.execute_script("window.focus();")
            self.driver.find_element(By.TAG_NAME, "body").click()
        except: pass

        for i in range(60):
            try:
                curr = self.driver.current_url
            except Exception as e:
                self.log_bcba(f"Browser window was closed or disconnected ({e}). Restarting driver...", "warning")
                return self.setup_driver_and_login() # Recursively restart

            # --- MAINTENANCE CHECK ---
            if "maintenance.centralreach.com" in curr:
                self.log_bcba("🚧 MAINTENANCE MODE DETECTED. Entering standby for 2 hours...", "warning")
                time.sleep(7200) # Wait 2 hours
                self.driver.get("https://login.centralreach.com/login") # Retry load
                continue

            if "members.centralreach.com" in curr:
                self.log_bcba("Login Successful!", "success")
                return True

            # --- RECAPTCHA FAILURE CHECK ---
            try:
                page_text = self.driver.find_element(By.TAG_NAME, "body").text.lower()
                if "recaptcha validation failed" in page_text:
                    self.log_bcba("⚠️ ReCaptcha Validation Failed. Token might be expired or flagged. Refreshing page for fresh start...", "warning")
                    self.driver.refresh()
                    time.sleep(3)
                    continue
            except: pass

            # Recaptcha Check
            if "Recaptcha=Visible" in curr:
                self.log_bcba("Captcha Detected. Waiting for extension...", "warning")
                self._wait_for_captcha(self.driver)

            # Fill Fields (Initial)
            if i == 0 or (i > 5 and "login" in curr.lower()):
                if i > 5: self.log_bcba("Still on login page. Retrying credentials...", "warning")
                try:
                    # USERNAME STAGE
                    u = self.driver.find_elements(By.ID, "Username")
                    if u and u[0].is_displayed():
                        u[0].click() # Force Focus
                        u[0].clear()
                        u[0].send_keys(CR_USER)
                        time.sleep(0.5)
                        u[0].send_keys(Keys.ENTER)
                        # Explicit Click Backup
                        try:
                            btn = self.driver.find_element(By.CSS_SELECTOR, "button[type='submit']")
                            self.driver.execute_script("arguments[0].click();", btn)
                        except: pass

                    time.sleep(1.5) # Wait for transition

                    # PASSWORD STAGE
                    p = self.driver.find_elements(By.ID, "Password")
                    if p and p[0].is_displayed():
                        p[0].click() # Force Focus
                        p[0].clear()
                        p[0].send_keys(CR_PASS)
                        time.sleep(0.5)

                        # Validate Field Content
                        if not p[0].get_attribute('value'):
                             self.log_bcba("Password field empty. Retrying via JS...", "warning")
                             self.driver.execute_script("arguments[0].value = arguments[1];", p[0], CR_PASS)
                             time.sleep(0.5)

                        p[0].send_keys(Keys.ENTER)
                        try:
                            btn = self.driver.find_element(By.CSS_SELECTOR, "button[type='submit']")
                            self.driver.execute_script("arguments[0].click();", btn)
                        except: pass
                except: pass
            time.sleep(1)

        return False

    def _wait_for_captcha(self, driver):
        start = time.time()
        self.log_rbt("[CR Bot] Waiting for visual verification (Checkmark)...", 'info')

        while time.time() - start < 150:
            try:
                # 1. Check if we already moved past login (Auto-submit success)
                if "login" not in driver.current_url.lower():
                    return True

                # 2. Look for ReCaptcha Iframe
                iframes = driver.find_elements(By.TAG_NAME, "iframe")
                for iframe in iframes:
                    try:
                        src = iframe.get_attribute("src") or ""
                        if "google.com/recaptcha" in src and "anchor" in src:
                            driver.switch_to.frame(iframe)

                            anchor = driver.find_element(By.ID, "recaptcha-anchor")
                            is_checked = anchor.get_attribute("aria-checked")

                            driver.switch_to.default_content()

                            if is_checked == "true":
                                self.log_rbt("[CR Bot] Checkmark detected! Submitting...", 'success')
                                time.sleep(1.0)
                                # Ensure password is still filled before submitting
                                try:
                                    pass_field = driver.find_element(By.ID, "Password")
                                    if not pass_field.get_attribute("value"):
                                        pass_field.send_keys(CR_PASS)
                                except: pass

                                # FORCE SUBMIT: Click the login button again to advance
                                try:
                                    submit_btn = driver.find_element(By.CSS_SELECTOR, "button[type='submit']")
                                    driver.execute_script("arguments[0].click();", submit_btn)
                                    self.log_rbt("[CR Bot] Manual submit triggered after Captcha.", 'info')
                                except: pass
                                return True
                    except:
                        try: driver.switch_to.default_content()
                        except: pass

            except Exception as e:
                try: driver.switch_to.default_content()
                except: pass

            time.sleep(2)

        return False

    # --- RBT EXPORT LOGIC (Adapted) ---
    def run_rbt_export(self):
        self.log_rbt("Starting RBT Data Export (using shared driver)...", "info")
        driver = self.driver
        wait = WebDriverWait(driver, 30)

        # Validate we are actually on CentralReach before scraping
        try:
            if "members.centralreach.com" not in driver.current_url:
                self.log_rbt("Driver not on members.centralreach.com. Forcing navigation...", "warning")
                driver.get("https://members.centralreach.com/")
                time.sleep(3)

                if "members.centralreach.com" not in driver.current_url:
                    self.log_rbt("Navigation failed. Forcing full re-login sequence...", "error")
                    if not self.setup_driver_and_login():
                        self.log_rbt("Fatal Login Failure. Aborting RBT Export.", "error")
                        return None
                    driver = self.driver # update reference
        except Exception as e:
            self.log_rbt(f"Failed to verify URL before RBT export: {e}", "error")
            return None

        # Navigate to Grid (Dynamic Range)
        now = datetime.now()
        # Calculate Most Recent Sunday (Today if today is Sunday)
        days_to_sunday = (now.weekday() + 1) % 7
        recent_sunday = now - timedelta(days=days_to_sunday)

        if now.weekday() in [2, 3, 4, 5]: # Wed - Sat
            start_date_dt = recent_sunday - timedelta(days=14) # 2 Sundays ago
        else: # Sun, Mon, Tue
            start_date_dt = recent_sunday - timedelta(days=21) # 3 Sundays ago

        if getattr(self, 'is_early_run', False) or (now.hour > 18 or (now.hour == 18 and now.minute >= 30)):
            end_date_dt = now
        else:
            end_date_dt = now - timedelta(days=1)

        start_d = start_date_dt.strftime('%Y-%m-%d')
        end_d = end_date_dt.strftime('%Y-%m-%d')
        # TEST MODE OVERRIDE
        if TEST_MODE:
            self.log_rbt("[TEST MODE] Overriding RBT Export range to YESTERDAY only.", "warning")
            start_d = (now - timedelta(days=1)).strftime('%Y-%m-%d')
            end_d = start_d

        url = f"https://members.centralreach.com/#billingmanager/billing/?startdate={start_d}&enddate={end_d}&codeLabelIdIncluded=73335" # RBT Codes

        for attempt in range(1, 4):
            try:
                if attempt > 1: self.log_rbt(f"Export Retry {attempt}/3...", "warning")

                # Explicit Navigation/Redirection
                driver.get(url)

                # Force focus to body to ensure active tab
                try: driver.find_element(By.TAG_NAME, "body").click()
                except: pass

                time.sleep(8)

                # Export
                try:
                    export_btn = wait.until(EC.element_to_be_clickable((By.XPATH, "//button[@title='Export']")))
                    driver.execute_script("arguments[0].click();", export_btn)
                except:
                    self.log_rbt("Export button not found/clickable. Checking URL...", "warning")
                    # If we aren't on the billing grid, re-navigate instead of just refreshing
                    if "login" in driver.current_url.lower():
                        self.log_rbt("Session expired. Navigating back via re-login...", "error")
                        if not self.setup_driver_and_login():
                            self.log_rbt("Fatal Login Failure during export retry.", "error")
                            return None
                        driver = self.driver
                        driver.get(url)
                    elif "billing" not in driver.current_url or "codeLabelIdIncluded" not in driver.current_url:
                        self.log_rbt("URL mismatch detected. Re-navigating to Billing Grid...", "warning")
                        driver.get(url)
                    else:
                        driver.refresh()
                    time.sleep(8)
                    continue

                time.sleep(1)

                try:
                    csv_opt = driver.find_element(By.XPATH, "//a[contains(text(), 'CSV')]")
                    driver.execute_script("arguments[0].click();", csv_opt)
                except:
                    self.log_rbt("CSV option not found.", "warning")
                    continue

                self.log_rbt("Export triggered. Waiting for generation...", "info")
                time.sleep(20)

                # Download from Files
                today = datetime.now().strftime('%m/%d/%Y')
                files_url = f"https://members.centralreach.com/#resources/?creationDate=bt%7C{urllib.parse.quote(today)}%7C{urllib.parse.quote(today)}&createdByContactId={CR_CONTACT_ID}"
                driver.get(files_url)

                # Wait for File Row
                try:
                    id_cell = wait.until(EC.presence_of_element_located((By.CSS_SELECTOR, "div[col-id='id']")))
                    res_id = id_cell.text.strip()
                except:
                    self.log_rbt("File not found in Resources. Export may have timed out.", "warning")
                    continue

                # Go to Details & Download
                driver.get(f"https://members.centralreach.com/#resources/details/?id={res_id}")
                dl_btn = wait.until(EC.element_to_be_clickable((By.CSS_SELECTOR, "button[data-testid='resource-downloadfile-button']")))
                driver.execute_script("arguments[0].click();", dl_btn)

                s3_link = wait.until(EC.presence_of_element_located((By.XPATH, "//a[contains(@href, 's3.amazonaws.com')]"))).get_attribute("href")

                # Use REQUESTS with Selenium Cookies & Retries
                session = requests.Session()
                for cookie in driver.get_cookies():
                    session.cookies.set(cookie['name'], cookie['value'])

                retries = Retry(total=5, backoff_factor=1, status_forcelist=[500, 502, 503, 504])
                session.mount('https://', HTTPAdapter(max_retries=retries))

                r = session.get(s3_link, stream=True, timeout=60)
                fname = os.path.join(RBT_DOWNLOADS, f"rbt_export_{int(time.time())}.csv")
                with open(fname, 'wb') as f:
                    for chunk in r.iter_content(chunk_size=8192):
                        f.write(chunk)

                self.log_rbt(f"File downloaded: {os.path.basename(fname)}", "success")
                return fname

            except Exception as e:
                self.log_rbt(f"Export Error (Attempt {attempt}): {e}", "error")

                # Check for fatal crash and restart driver
                err_str = str(e).lower()
                fatal_errors = ["disconnected", "symbols not available", "invalid session", "target window already closed", "localhost", "connection", "timeout"]
                if any(x in err_str for x in fatal_errors):
                    self.log_rbt("Fatal Driver Crash Detected during export. Restarting Driver...", "warning")
                    # Try to quit old one
                    try: driver.quit()
                    except: pass

                    if self.setup_driver_and_login():
                        driver = self.driver # Update local reference
                        wait = WebDriverWait(driver, 30) # Update waiter
                        self.log_rbt("Driver Restarted Successfully.", "success")
                    else:
                        self.log_rbt("Driver Restart Failed. Aborting export.", "error")
                        break # Fatal failure
                else:
                    try: driver.refresh()
                    except: pass

                time.sleep(5)

        self.log_rbt("RBT Export Failed after 3 attempts.", "error")
        return None

    def _handle_maintenance(self, driver):
        """Standby logic for CR Maintenance mode"""
        self.log_rbt("[CR Bot] Waiting 4 hours before first retry...", 'warning')
        time.sleep(4 * 60 * 60) # 4 Hours

        while True:
            self.log_rbt("[CR Bot] Checking if maintenance is over...", 'info')
            driver.get("https://login.centralreach.com/login")
            time.sleep(5)
            if "maintenance.centralreach.com" not in driver.current_url:
                self.log_rbt("[CR Bot] Maintenance over. Resuming sequence...", 'success')
                break
            self.log_rbt("[CR Bot] Still in maintenance. Waiting 30 minutes...", 'warning')
            time.sleep(30 * 60) # 30 Minutes

    def attempt_captcha_solve(self, driver):
        try:
            capsolver.api_key = CAPSOLVER_KEY

            # Notify Chat
            if GOOGLE_CHAT_WEBHOOK:
                try: requests.post(GOOGLE_CHAT_WEBHOOK, json={"text": "⚠️ CAPTCHA DETECTED in CR Bot! Attempting to solve..."}, verify=False, timeout=10)
                except: pass

            self.log_rbt("[CR Bot] CAPTCHA DETECTED. Attempting to solve...", 'warning')

            # Find Site Key
            site_key = None
            try:
                # Try standard class first
                el = driver.find_element(By.CLASS_NAME, "g-recaptcha")
                site_key = el.get_attribute("data-sitekey")
            except:
                # Try finding any element with data-sitekey
                try:
                    el = driver.find_element(By.XPATH, "//*[@data-sitekey]")
                    site_key = el.get_attribute("data-sitekey")
                except: pass

            if not site_key:
                self.log_rbt("[CR Bot] Could not find data-sitekey.", 'error')
                return False

            self.log_rbt(f"[CR Bot] Site Key found: {site_key}. Sending to CapSolver...", 'info')

            solution = capsolver.solve({
                "type": "ReCaptchaV2TaskProxyless",
                "websiteKey": site_key,
                "websiteURL": driver.current_url
            })

            token = solution.get('gRecaptchaResponse')
            if not token:
                self.log_rbt("[CR Bot] CapSolver returned no token.", 'error')
                return False

            self.log_rbt("[CR Bot] Token received! Injecting...", 'success')

            # Inject
            driver.execute_script(f'document.getElementById("g-recaptcha-response").innerHTML = "{token}";')
            time.sleep(1)

            # Click Submit/Login
            clicked = False
            submit_btns = driver.find_elements(By.CSS_SELECTOR, "button[type='submit']")
            if submit_btns:
                driver.execute_script("arguments[0].click();", submit_btns[0])
                clicked = True
            else:
                # Try id="login" or "submit"
                try:
                     driver.find_element(By.ID, "login").click()
                     clicked = True
                except: pass

            if not clicked:
                self.log_rbt("[CR Bot] Could not find submit button after solving.", 'error')
                return False

            # Notify Success
            if GOOGLE_CHAT_WEBHOOK:
                try: requests.post(GOOGLE_CHAT_WEBHOOK, json={"text": "✅ CAPTCHA SOLVED by Bot!"}, verify=False, timeout=10)
                except: pass

            return True

        except Exception as e:
            self.log_rbt(f"[CR Bot] Captcha Solve Error: {e}", 'error')
            return False

    def run_cr_download(self):
        """
        Automated CentralReach CSV Downloader (Direct Link)
        """
        # Clean old CSVs to force wait for new file
        for f in glob.glob(os.path.join(RBT_DOWNLOADS, "*.csv")):
            try: os.remove(f)
            except: pass

        # Setup driver
        BOT_PROFILE = os.path.join(SCRIPT_DIR, "bot_profile")

        options = webdriver.ChromeOptions()

        options.add_argument("--audit-bot-id=ota-main") # Tag for safe cleanup
        options.add_argument("--start-maximized")
        options.add_argument("--no-sandbox")
        options.add_argument("--disable-dev-shm-usage")
        options.add_argument("--disable-gpu")
        options.add_argument("--disable-blink-features=AutomationControlled")

        # CapSolver extension is pre-installed in the bot_profile directory
        options.add_argument(f"--user-data-dir={BOT_PROFILE}")

        prefs = {"download.default_directory": RBT_DOWNLOADS, "download.prompt_for_download": False}
        options.add_experimental_option("prefs", prefs)
        options.add_experimental_option('excludeSwitches', ['enable-automation'])
        options.add_experimental_option('useAutomationExtension', False)

        # Use pre-validated DRIVER_PATH from startup (no need for automatic driver management)
        service = Service(DRIVER_PATH)
        if not os.path.exists(DRIVER_PATH):
            # Fallback to backup if available
            backup_path = os.path.join(SCRIPT_DIR, "chromedriver_backup.exe")
            if os.path.exists(backup_path):
                service = Service(backup_path)

        if os.name == 'nt':
             service.creationflags = subprocess.CREATE_NO_WINDOW

        driver = webdriver.Chrome(service=service, options=options)

        driver.set_page_load_timeout(90)
        wait = WebDriverWait(driver, 45)

        try:
            # 1. LOGIN LOGIC
            now = datetime.now()
            weekday = now.weekday()  # 0=Monday, 1=Tuesday, ...

            # Calculate Most Recent Sunday
            days_to_sunday = (weekday + 1) % 7
            recent_sunday = now - timedelta(days=days_to_sunday)

            if weekday in [2, 3, 4, 5]: # Wed - Sat
                start_date_dt = recent_sunday - timedelta(days=14) # 2 Sundays ago
            else: # Sun, Mon, Tue
                start_date_dt = recent_sunday - timedelta(days=21) # 3 Sundays ago

            if getattr(self, 'is_early_run', False) or (now.hour > 18 or (now.hour == 18 and now.minute >= 30)):
                end_date_dt = now
            else:
                end_date_dt = now - timedelta(days=1)

                        # TEST MODE OVERRIDE: Only fetch yesterday            if TEST_MODE:
                self.log_rbt("[TEST MODE] Overriding date range to YESTERDAY only.", "warning")
                start_date_dt = now - timedelta(days=1)
                end_date_dt = now - timedelta(days=1)

            start_date = start_date_dt.strftime('%Y-%m-%d')
            end_date = end_date_dt.strftime('%Y-%m-%d')
            grid_url = f"https://members.centralreach.com/#billingmanager/billing/?startdate={start_date}&enddate={end_date}&codeLabelIdIncluded=73335"

            self.log_rbt(f"[CR Bot] Starting Multi-Stage Login for range {start_date} to {end_date}...", 'info')

            login_success = False

            # --- STAGE 1: URL-Aware Multi-Stage Login ---
            login_success = False

            # PERSISTENT SESSION: Clearing cookies and cache while keeping the profile for extensions
            driver.get("https://login.centralreach.com/login")
            time.sleep(3)
            driver.delete_all_cookies()
            try:
                driver.execute_script("window.localStorage.clear();")
                driver.execute_script("window.sessionStorage.clear();")
            except: pass

            for login_attempt in range(1, 41): # High retry count for captcha cycling
                curr_url = driver.current_url

                # MAINTENANCE CHECK
                if "maintenance.centralreach.com" in curr_url:
                    self.log_rbt("[CR Bot] 🚧 MAINTENANCE MODE DETECTED. Entering standby...", 'warning')
                    self._handle_maintenance(driver)
                    # Refresh context
                    curr_url = driver.current_url

                # STATE A: Need to enter Username
                if "Username=" not in curr_url or "hideRecaptchaWarning=False" in curr_url:
                    if curr_url == "data:,": driver.get("https://login.centralreach.com/login")
                    try:
                        self.log_rbt(f"[CR Bot] Username Stage (Attempt {login_attempt})...", 'info')
                        user_field = wait.until(EC.element_to_be_clickable((By.ID, "Username")))

                        # Human-like interaction: Click, wait, then type
                        user_field.click()
                        time.sleep(0.5)
                        user_field.clear()

                        for char in CR_USER:
                            user_field.send_keys(char)
                            time.sleep(secrets.choice([0.03, 0.05, 0.08, 0.12]))

                        time.sleep(0.7)
                        user_field.send_keys(Keys.ENTER)
                        time.sleep(3)
                    except: pass

                # STATE B: Captcha Blocked (Visible)
                elif "Recaptcha=Visible" in curr_url:
                    self.log_rbt("[CR Bot] Captcha Detected. Waiting for extension to solve...", 'warning')
                    if self._wait_for_captcha(driver):
                         time.sleep(2)
                         continue

                    self.log_rbt("[CR Bot] Extension timeout or failure. Resetting attempt...", 'warning')

                    # Only clear cookies every 10 tries
                    if login_attempt % 10 == 0:
                        self.log_rbt("[CR Bot] Clearing cookies (periodic reset)...", 'info')
                        driver.delete_all_cookies()

                    time.sleep(3)
                    try:
                        back_link = driver.find_element(By.CSS_SELECTOR, "#user-info a")
                        driver.execute_script("arguments[0].click();", back_link)
                    except:
                        driver.get("https://login.centralreach.com/login")
                    time.sleep(4)

                # STATE C: Password Stage (Including Recaptcha=Invisible)
                elif "Username=" in curr_url or "Recaptcha=Invisible" in curr_url:
                    try:
                        # Look for Password Field
                        p_f = driver.find_elements(By.ID, "Password")

                        if p_f and p_f[0].is_displayed():
                            self.log_rbt("[CR Bot] Password field found. Authenticating...", 'success')
                            p_f[0].click()
                            p_f[0].clear()
                            p_f[0].send_keys(CR_PASS + Keys.ENTER)
                            time.sleep(8) # Wait for login to process

                            # Verify login success by trying to hit the grid
                            driver.get(grid_url)
                            time.sleep(5)
                            curr_url = driver.current_url

                            # CRITICAL: Check for maintenance redirect AFTER login
                            if "maintenance.centralreach.com" in curr_url:
                                self.log_rbt("[CR Bot] 🚧 MAINTENANCE REDIRECT AFTER LOGIN. Entering standby...", 'warning')
                                self._handle_maintenance(driver)
                                continue # Restart login loop after maintenance

                            if "login" not in curr_url.lower():
                                self.log_rbt("[CR Bot] Login Successful!", 'success')
                                login_success = True
                                break
                            else:
                                self.log_rbt("[CR Bot] Still on login page after password. Retrying...", 'warning')
                        elif "Recaptcha=Invisible" in curr_url:
                             # Try to force focus if invisible but field not found yet
                             self.log_rbt("[CR Bot] Recaptcha is Invisible. Waiting for password field...", 'info')
                    except: pass

                time.sleep(1)

            if not login_success:
                return "Login Failed - Max URL-aware attempts reached."

            # 2. EXPORT LOGIC
            self.log_rbt("[CR Bot] Searching for Export Button...", 'info')
            export_clicked = False
            for _ in range(6):
                try:
                    # Find Export Button
                    export_btn = wait.until(EC.presence_of_element_located((By.XPATH, "//button[@title='Export']")))
                    if export_btn.is_displayed():
                        self.log_rbt("[CR Bot] Exporting CSV from CentralReach...", 'info')
                        driver.execute_script("arguments[0].click();", export_btn)
                        time.sleep(1)
                        # Click CSV
                        self.log_rbt("[CR Bot] Selecting CSV format...", 'info')
                        csv_opt = driver.find_element(By.XPATH, "//a[contains(text(), 'CSV')]")
                        driver.execute_script("arguments[0].click();", csv_opt)
                        export_clicked = True
                        break
                    time.sleep(2)
                except:
                    self.log_rbt("[CR Bot] Export button not found yet, refreshing grid...", 'info')
                    driver.refresh(); time.sleep(5)

            if not export_clicked: return "Export Button Not Found"

            # Wait for generation
            self.log_rbt("[CR Bot] Export Triggered. Waiting 25s for file generation...", 'info')
            time.sleep(25)

            # 3. DOWNLOAD LOGIC
            today = datetime.now().strftime('%m/%d/%Y')
            files_url = f"https://members.centralreach.com/#resources/?creationDate=bt%7C{urllib.parse.quote(today)}%7C{urllib.parse.quote(today)}&createdByContactId={CR_CONTACT_ID}"
            self.log_rbt(f"[CR Bot] Checking Files section...", 'info')
            driver.get(files_url)

            # Find ID
            id_cell = wait.until(EC.presence_of_element_located((By.CSS_SELECTOR, "div[col-id='id']")))
            res_id = id_cell.text.strip()
            self.log_rbt(f"[CR Bot] File ready: Resource ID {res_id}", 'success')

            # Go to Details
            driver.get(f"https://members.centralreach.com/#resources/details/?id={res_id}")

            # Click Download
            self.log_rbt("[CR Bot] Clicking Download button...", 'info')
            dl_btn = wait.until(EC.element_to_be_clickable((By.CSS_SELECTOR, "button[data-testid='resource-downloadfile-button']")))
            driver.execute_script("arguments[0].click();", dl_btn)

            # Get S3 Link
            self.log_rbt("[CR Bot] Capturing S3 download link...", 'info')
            s3_link = wait.until(EC.presence_of_element_located((By.XPATH, "//a[contains(@href, 's3.amazonaws.com')]"))).get_attribute("href")
            driver.get(s3_link)

            # 4. VERIFY FILE
            self.log_rbt("[CR Bot] Verifying file on disk...", 'info')
            downloaded_file = None
            for _ in range(60): # Increased from 30 to 60
                files = glob.glob(os.path.join(RBT_DOWNLOADS, "*.csv"))
                if files and not any(f.endswith('.crdownload') for f in files):
                    downloaded_file = max(files, key=os.path.getmtime)
                    break
                time.sleep(1)

            driver.quit()

            if downloaded_file:
                # PROCESS IMMEDIATELY
                self.log_rbt(f"Success: {os.path.basename(downloaded_file)} downloaded. Starting RBT Processor...", 'success')

                # Start RBT Processing in a separate thread to match the flow
                threading.Thread(target=self.process_rbt_file, args=(downloaded_file,)).start()

                return "Success"
            else:
                self.log_rbt("[CR Bot] Download Timeout - File not found on disk.", 'error')
                return "Download Timeout"

        except Exception as e:
            try: driver.quit()
            except: pass
            self.log_rbt(f"[CR Bot] Critical Error: {str(e)}", 'error')
            return f"CR Error: {str(e)}"

    def _generate_and_send_logs(self):
        try:
            log_date = getattr(self, 'audit_date', datetime.now().strftime("%Y-%m-%d"))

            # CONSOLIDATED LOGS
            full_log_path = os.path.join(LOGS_DIR, f"FULL_AUDIT_LOG_{log_date}.txt")

            # Sort by time string if possible, otherwise keep order
            try:
                self.full_log_history.sort(key=lambda x: x.get('time', '00:00:00'))
            except: pass

            with open(full_log_path, 'w', encoding='utf-8') as f:
                f.write(f"=== UNIFIED AUDIT SESSION LOG: {log_date} ===\n")
                f.write(f"Generated: {datetime.now().strftime('%H:%M:%S')}\n")
                f.write("="*50 + "\n\n")

                for item in self.full_log_history:
                    # Format: [Time] Msg
                    line = f"[{item.get('time')}] {item.get('msg')}"
                    f.write(line + "\n")

            # Send Single File
            send_log_file(full_log_path)

            # Missing Emails Notification
            if MISSING_EMAILS:
                list_str = "\n".join([f"• {x}" for x in list(set(MISSING_EMAILS))])
                
                # Email to Admin
                try:
                    admin_body = f"The following providers had audit findings but no email address on file. Please update provider_emails.csv.\n\nProviders:\n{list_str}"
                    send_report_email(["nate.karr@ontargetaba.com"], "⚠️ OTA Audit: Missing Provider Emails", admin_body)
                except Exception as e:
                    self.log_bcba(f"Failed to send missing emails report: {e}", "error")

                if GOOGLE_CHAT_WEBHOOK:
                    payload = {
                        "cardsV2": [{
                            "card": {
                                "header": {
                                    "title": "⚠️ Missing Provider Emails",
                                    "subtitle": "Notifications Failed",
                                    "imageUrl": "https://fonts.gstatic.com/s/i/short-term/release/googlegss/warning/default/24px.svg"
                                },
                                "sections": [{
                                    "widgets": [
                                        {"textParagraph": {"text": "The following providers had audit findings but no email address on file. Please update `provider_emails.csv`."}},
                                        {"textParagraph": {"text": f"<b>Providers:</b>\n{list_str}"}}
                                    ]
                                }]
                            }
                        }]
                    }
                    try: requests.post(GOOGLE_CHAT_WEBHOOK, json=payload, headers={'Content-Type': 'application/json'}, verify=False, timeout=10)
                    except: pass

        except Exception as e:
            print(f"Log Generation Error: {e}")

    def save_snapshot(self):
        try:
            if not self.rbt_history and not self.bcba_history and not self.scheduling_history:
                return # Don't save empty sessions

            timestamp = datetime.now().strftime("%Y-%m-%d_%H-%M-%S")
            fname = f"Archive_{timestamp}.json"
            path = os.path.join(HISTORY_DIR, fname)

            data = {
                "timestamp": timestamp,
                "rbt": self.rbt_history,
                "bcba": self.bcba_history,
                "scheduling": self.scheduling_history,
                "full_log": self.full_log_history
            }

            def safe_serialize(obj):
                if isinstance(obj, float) and np.isnan(obj): return None
                return str(obj)

            with open(path, 'w') as f:
                json.dump(data, f, default=safe_serialize)

            self.log_rbt(f"Session Snapshot saved to: {fname}", "success")
        except Exception as e:
            self.log_rbt(f"Snapshot Failed: {e}", "error")

    def reset_session(self):
        """Archives current data and clears memory for a fresh run."""
        self.log_bcba("♻️ Performing Session Reset for new run...", "info")
        self.save_snapshot() # Archive old data first

        self.bcba_history = []
        self.rbt_history = []
        self.scheduling_history = []
        self.full_log_history = []
        self.is_auditing = False # Ensure lock is clear

        # Clear Queues
        while not self.bcba_queue.empty(): self.bcba_queue.get()
        while not self.rbt_queue.empty(): self.rbt_queue.get()
        while not self.scheduling_queue.empty(): self.scheduling_queue.get()

        self._save_session() # Clear persistent file
        self.log_bcba("Session Memory Cleared. Ready.", "success")

    # --- START SEQUENCES ---
# ==========================================
# FULL CONCURRENT AUDIT (RBT)
# ==========================================
# This is the primary orchestration loop for the RBT clinical audit.
# It performs the following:
# 1. Harvests billing entries from CentralReach (Billing Manager)
# 2. Partitions the workload by Ensora Location (Site)
# 3. Spawns parallel workers for each location to maximize throughput
# 4. Monitors worker health and restarts stalled processes (Watchdog)
# 5. Generates and emails location-specific Excel reports upon completion
    def start_full_concurrent_audit(self, is_scheduled=False, target_locations=None, scheduling_locations=None, run_bcba=True, run_rbt=True, run_scheduling=True, rbt_csv=None, scheduling_csv=None):
        """
        Main entry point for starting a comprehensive RBT audit.
        Includes robust error handling, memory-aware worker spawning, and progress tracking.
        """
        if target_locations is None: target_locations = []
        if scheduling_locations is None: scheduling_locations = []
        if self.is_auditing:
            self.log_bcba("⚠️ Audit already in progress. Skipping duplicate request.", "warning")
            return

        # Day rollover check
        today_str = getattr(self, 'audit_date', datetime.now().strftime('%Y-%m-%d'))
        if self.last_run_date and self.last_run_date != today_str:
            self.log_bcba(f"Day rolled over ({self.last_run_date} -> {today_str}). Performing Session Reset for new run...", "info")
            self.last_run_date = today_str
            self.bcba_history = []
            self.rbt_history = []
            self.scheduling_history = []
            self._save_session()
            cleanup_browsers(kill_all=True)
            self.log_bcba("Session Memory Cleared. Ready.", "success")

        self.last_run_date = today_str
        self._save_session()

        if is_scheduled:
            self.reset_session()
            # SAVE SCHEDULER RUN JSON
            try:
                now_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
                last_run_file = os.path.join(BASE_FOLDER, "scheduler_last_run.json")
                with open(last_run_file, 'w') as f:
                    json.dump({'last_success_date': today_str, 'last_run_time': now_str}, f)
            except Exception as e:
                self.log_bcba(f"Failed to save scheduler status: {e}", "error")

        self.is_auditing = True
        try:
            cleanup_browsers()
            cleanup_old_screenshots() # Free up disk space
            self.log_bcba("Starting Unified Audit Sequence (Shared Driver)...", "info")
            
            # 1. SHARED LOGIN (Skip if we have everything via CSV)
            needs_driver = run_bcba or (run_rbt and not rbt_csv) or (run_scheduling and not scheduling_csv)
            
            if needs_driver:
                if not self.setup_driver_and_login():
                    self.log_bcba("CentralReach Login Failed. Aborting Sequence.", "error")
                    return

            # 2. RBT EXPORT (Using Shared Driver)
            if run_rbt and not rbt_csv:
                self.current_phase = "IDLE"
                self.log_rbt("Phase 1: RBT Data Export", "info")
                csv_path = self.run_rbt_export()
            else:
                csv_path = rbt_csv
                if csv_path:
                    self.log_rbt(f"Phase 1: Using provided CSV {os.path.basename(csv_path)}", "success")

            # 3. SCHEDULING EXPORT (Using Shared Driver)
            if run_scheduling and not scheduling_csv:
                self.current_phase = "IDLE"
                self.log_bcba("Phase 2: Scheduling Data Export", "info")
                if not self.driver:
                    self.setup_driver_and_login()
                else:
                    try:
                        self.driver.refresh()
                        time.sleep(5)
                    except:
                        self.log_rbt("[SCHEDULING] Driver unresponsive. Re-launching...", "warning")
                        self.setup_driver_and_login()
                scheduling_csv = self.run_scheduling_export()

            # 4. CONCURRENT BCBA & (SCHEDULING -> RBT) AUDIT
            # We run the BCBA audit loop on the main thread (using the shared driver),
            # while running the Scheduling and RBT audits sequentially in a background thread.
            
            def scheduling_and_rbt_task():
                if run_scheduling:
                    if scheduling_csv:
                        self.log_bcba("Phase 3: Scheduling Audit (Concurrent)", "info")
                        try:
                            self.process_scheduling_file(scheduling_csv, target_locations=scheduling_locations)
                            self.log_rbt("[SCHEDULING] Processing complete. Generating Report...", "info")
                            total = len(self.scheduling_history)
                            missing = sum(1 for x in self.scheduling_history if x.get('extracted', {}).get('CAT_Status') == 'NOTE MISSING')
                            found = sum(1 for x in self.scheduling_history if x.get('extracted', {}).get('CAT_Status') == 'NOTE FOUND')
                            self.log_rbt(f"[SUMMARY] Total: {total} | Note Found: {found} | Note Missing: {missing}", "warning")
                            self._save_scheduling_report()
                            self.log_rbt("[SCHEDULING] Audit Complete.", "success")
                        except Exception as e:
                            self.log_rbt(f"[SCHEDULING] Error: {e}", "error")
                    else:
                        self.log_rbt("[SCHEDULING] Export Failed. Skipping Scheduling Audit.", "error")

                # 5. RBT AUDIT (Runs after Scheduling)
                if run_rbt:
                    self.current_phase = "RBT"
                    if csv_path:
                        self.log_rbt(f"Phase 4: RBT Audit Sequence for {csv_path}...", "success")
                        # This will spawn workers and block until finished
                        self.process_rbt_file(csv_path, target_locations=target_locations)
                        self.log_rbt("RBT Phase Complete.", "success")
                    else:
                        self.log_rbt("RBT Export Failed. Skipping RBT Audit Phase.", "error")

            # Start background thread for Scheduling & RBT
            bg_thread = None
            if run_scheduling or run_rbt:
                bg_thread = threading.Thread(target=scheduling_and_rbt_task)
                bg_thread.start()

            # Run BCBA on the main thread
            if run_bcba:
                self.current_phase = "BCBA"
                self.log_bcba("Phase 3: BCBA Audit Loop", "info")
                if not self.driver:
                    self.setup_driver_and_login()
                self.run_bcba_audit_loop()

            # Clean up shared driver immediately after BCBA/Exports are done
            if self.driver:
                try:
                    self.log_bcba("Closing CentralReach driver...", "info")
                    self.driver.quit()
                    self.driver = None
                except: pass

            # Wait for background tasks to finish
            if bg_thread:
                bg_thread.join()

            # 6. FINALIZE
            self.current_phase = "IDLE"
            self._generate_and_send_logs()
            self.save_snapshot() # <--- SAVE HISTORY

            # --- START EMAIL RETRY / VERIFY THREAD ---
            threading.Thread(target=verify_and_retry_emails, daemon=True).start()

        finally:
            self.is_auditing = False
            self.log_bcba("Audit Sequence Ended. Ready for next run.", "success")

    def process_bcba_item(self, entry_data):
        try:
            # Prepare Signature for AI
            sig_base64 = None
            if entry_data.get('Signature_Filename'):
                try:
                    import base64
                    path = os.path.join(SCREENSHOT_DIR, entry_data['Signature_Filename'])
                    if os.path.exists(path):
                        with open(path, "rb") as f:
                            sig_base64 = base64.b64encode(f.read()).decode('utf-8')
                except: pass

            # AI Analysis (Blocking Call)
            ai = analyze_ai_bcba(entry_data, entry_data.get('Note_Text', ''), sig_base64=sig_base64)
            entry_data['Risk_Score'] = ai.get('risk', 0)
            entry_data['AI_Feedback'] = ai.get('feedback', '')
            entry_data['Risk_Reason'] = ai.get('reason', '')
            entry_data['Signature_Status'] = ai.get('Signature_Status', 'N/A')

            # Date Mismatch Logic (moved here)
            if entry_data.get('Date_Mismatch'):
                entry_data['Risk_Score'] = 5
                entry_data['Risk_Reason'] = "CRITICAL: Date in note does not match timesheet. " + entry_data['Risk_Reason']

            if entry_data.get('Risk_Reason') != "AI Connection Error":
                # Normalize for DB View compatibility
                db_payload = entry_data.copy()
                db_payload['DateOfService'] = entry_data.get('Date')
                db_payload['Risk_Level'] = entry_data.get('Risk_Score')
                db_payload['ProcedureCode'] = entry_data.get('Service_Code')
                db_payload['TimeWorkedFrom'] = entry_data.get('Time_Range')
                db_payload['CAT_Status'] = f"BCBA RISK {entry_data.get('Risk_Score')}"
                db_payload['Id'] = entry_data.get('Entry_ID')

                c_parts = entry_data.get('Client_Name', 'Unknown').split(' ')
                db_payload['ClientFirstName'] = c_parts[0]
                db_payload['ClientLastName'] = " ".join(c_parts[1:]) if len(c_parts) > 1 else ""

                p_parts = entry_data.get('Provider_Name', 'Unknown').split(' ')
                db_payload['ProviderFirstName'] = p_parts[0]
                db_payload['ProviderLastName'] = " ".join(p_parts[1:]) if len(p_parts) > 1 else ""

                # (DB Save Removed)

                # --- EMAIL ALERTS ---
                prov_id = entry_data.get('Provider_ID')
                prov_name = entry_data.get('Provider_Name', 'Provider')
                client_name = entry_data.get('Client_Name', 'Client')

                # Extract Name from Signature for Email Greeting
                email_name = prov_name
                try:
                    if "Provider Signature:" in entry_data.get('Note_Text', ''):
                        parts = entry_data['Note_Text'].split("Provider Signature:")
                        if len(parts) > 1:
                            # Get first meaningful line after signature header
                            sig_candidates = [line.strip() for line in parts[1].split('\n') if line.strip()]
                            if sig_candidates:
                                sig_line = sig_candidates[0]
                                if "," in sig_line:
                                    email_name = sig_line.split(',')[0].strip()
                                else:
                                    email_name = sig_line
                except: pass

                if prov_id and prov_id != "Unknown":
                    email_sent = False

                    # Helper to build rich email body
                    def build_body(title, summary, color="#ef4444"):
                        return f"""
                        <div style="font-family: Arial, sans-serif;">
                            <div style="background-color: {color}1a; border: 1px solid {color}; padding: 15px; border-radius: 8px; margin-bottom: 20px;">
                                <h3 style="color: {color}; margin-top: 0;">{title}</h3>
                                <p>{summary}</p>
                            </div>

                            <div style="margin-bottom: 20px;">
                                <h4 style="border-bottom: 2px solid #3b82f6; padding-bottom: 5px; color: #1e293b;">AI Auditor Analysis</h4>
                                <p style="line-height: 1.5;">{str(entry_data.get('AI_Feedback', 'No feedback.')).replace(chr(10), '<br>')}</p>
                            </div>

                            <div style="background-color: #f8fafc; padding: 15px; border-radius: 8px; border: 1px solid #e2e8f0;">
                                <h4 style="margin-top: 0; color: #475569; border-bottom: 1px solid #cbd5e1; padding-bottom: 5px;">Extracted Clinical Note</h4>
                                <div style="font-family: monospace; white-space: pre-wrap; font-size: 0.85em; color: #334155;">
                                    {str(entry_data.get('Note_Text', 'No note text extracted.')).replace(chr(10), '<br>')}
                                </div>
                            </div>
                        </div>
                        """

                    # 1. Date Mismatch
                    if entry_data.get('Date_Mismatch'):
                        self.log_bcba(f"Sending Date Mismatch Email to {email_name}...", "info")
                        # Try to extract the date that WAS found
                        found_dates = re.findall(r'\d{1,2}/\d{1,2}/\d{2,4}', entry_data.get('Note_Text', ''))
                        note_date_display = found_dates[0] if found_dates else "None Detected"

                        body = build_body("CRITICAL: Date Mismatch",
                                        f"<b>Billed Date:</b> {entry_data.get('Date')}<br><b>Date Found in Note:</b> {note_date_display}<br><br>The system detected a discrepancy between the billed date and the documentation.")
                        send_provider_email(prov_id, email_name, client_name, "Date Mismatch Detected", body, cc_list=[], billing_id=entry_data.get('Entry_ID'))
                        email_sent = True

                    # 2. Risk Level >= 3
                    if not email_sent and entry_data.get('Risk_Score', 0) >= 3:
                        self.log_bcba(f"Sending High Risk Email to {email_name}...", "info")
                        risk = entry_data['Risk_Score']
                        color = "#ef4444" if risk >= 4 else "#f59e0b"
                        body = build_body(f"Compliance Risk Detected (Level {risk})",
                                        f"<b>Reason:</b> {entry_data.get('Risk_Reason', 'N/A')}", color)
                        send_provider_email(prov_id, email_name, client_name, f"Compliance Flag (Risk {risk})", body, cc_list=[], billing_id=entry_data.get('Entry_ID'))

                self.log_bcba(f"Audited {entry_data['Client_Name']} (ID: {entry_data.get('Entry_ID')}) - Risk {entry_data.get('Risk_Score', 0)}", "success", payload=db_payload)
                return entry_data
            else:
                self.log_bcba(f"AI Connection Error for {entry_data['Client_Name']}. Skipping save to allow retry.", "warning")
                return None
        except Exception as e:
            self.log_bcba(f"Analysis Error for {entry_data.get('Entry_ID')}: {e}", "error")
            return None

    def run_bcba_audit_loop(self, target_locations=None):
        """Wrapper to manage the BCBA audit state safely without altering massive indentation blocks."""
        self.current_phase = "BCBA"
        try:
            return self._run_bcba_audit_loop_inner(target_locations)
        finally:
            self.current_phase = "IDLE"

    def _run_bcba_audit_loop_inner(self, target_locations=None):
        if target_locations is None: target_locations = []
        driver = self.driver
        all_ids = []

        # Validate we are actually on CentralReach before scraping
        try:
            if "members.centralreach.com" not in driver.current_url:
                self.log_bcba("Driver not on members.centralreach.com. Forcing navigation...", "warning")
                driver.get("https://members.centralreach.com/")
                time.sleep(3)

                if "members.centralreach.com" not in driver.current_url:
                    self.log_bcba("Navigation failed. Forcing full re-login sequence...", "error")
                    if not self.setup_driver_and_login():
                        self.log_bcba("Fatal Login Failure. Skipping BCBA Phase.", "error")
                        return
                    driver = self.driver # update reference
        except Exception as e:
            self.log_bcba(f"Failed to verify URL before BCBA harvest: {e}", "error")
            return

        # Check Manual Queue
        q_path = os.path.join(BCBA_FOLDER, "audit_queue.json")
        if os.path.exists(q_path):
            try:
                with open(q_path, 'r') as f: all_ids = json.load(f)
                self.log_bcba(f"Loaded {len(all_ids)} IDs from manual queue.", "success")
                os.remove(q_path) # Clear queue
            except: pass

        # Harvest if no manual IDs
        if not all_ids:
            cpt_map = {'97151': '66189', '97155': '66192', '97156': '66193'}
            now = datetime.now()
            weekday = now.weekday() # 0=Monday

            # Calculate Most Recent Sunday
            days_to_sunday = (weekday + 1) % 7
            recent_sunday = now - timedelta(days=days_to_sunday)

            if weekday in [2, 3, 4, 5]: # Wed - Sat
                start_d = (recent_sunday - timedelta(days=14)).strftime('%Y-%m-%d') # 2 Sundays ago
            else: # Sun, Mon, Tue
                start_d = (recent_sunday - timedelta(days=21)).strftime('%Y-%m-%d') # 3 Sundays ago

            if getattr(self, 'is_early_run', False) or (now.hour > 18 or (now.hour == 18 and now.minute >= 30)):
                end_d = now.strftime('%Y-%m-%d')
            else:
                end_d = (now - timedelta(days=1)).strftime('%Y-%m-%d')

            # TEST MODE OVERRIDE
            if TEST_MODE:
                self.log_bcba("[TEST MODE] Overriding date range to YESTERDAY only.", "warning")
                start_d = (now - timedelta(days=1)).strftime('%Y-%m-%d')
                end_d = (now - timedelta(days=1)).strftime('%Y-%m-%d')

            for cpt, label_id in cpt_map.items():
                harvest_retry_count = 0
                max_harvest_retries = 3
                while harvest_retry_count < max_harvest_retries:
                    self.log_bcba(f"Harvesting {cpt} (Attempt {harvest_retry_count+1})...", "info")
                    driver.execute_script("window.open('');")
                    driver.switch_to.window(driver.window_handles[-1])
                    url = f"https://members.centralreach.com/#billingmanager/billing/?startdate={start_d}&enddate={end_d}&codeLabelIdIncluded={label_id}&pageSize=500"
                    driver.get(url)
                    
                    # Force focus to viewport
                    try:
                        driver.execute_script("window.focus();")
                        driver.find_element(By.ID, "header").click()
                    except: pass
                    
                    # Wait for Grid Load (Spinner Check)
                    self.log_bcba("Waiting for grid to render...", "info")
                    time.sleep(10) # Give the page time to initialize
                    try:
                        # First wait for the old kendo spinner if it exists
                        WebDriverWait(driver, 10).until(EC.invisibility_of_element_located((By.CSS_SELECTOR, ".k-loading-mask")))
                        # Then explicitly wait for the new Material UI spinner to disappear
                        WebDriverWait(driver, 30).until(EC.invisibility_of_element_located((By.CSS_SELECTOR, "svg.MuiCircularProgress-svg")))
                    except: pass
                    
                    # Extra buffer for grid paint
                    time.sleep(5)

                    # Sanity Check for CR Outage
                    try:
                        page_text = driver.find_element(By.TAG_NAME, "body").text
                        error_markers = ["500", "Service Unavailable", "Server Error", "Something went wrong", "Unexpected Error"]
                        if any(err in page_text for err in error_markers) and "billing-grid-row-" not in driver.page_source:
                            self.log_bcba(f"⚠️ CENTRALREACH ERROR DETECTED during {cpt} harvest. Site may be down.", "error")
                            driver.close()
                            driver.switch_to.window(driver.window_handles[0])
                            harvest_retry_count += 1
                            continue
                    except: pass

                    try:
                        rows = driver.find_elements(By.XPATH, "//tr[starts-with(@id, 'billing-grid-row-')]")
                        total_found = len(rows)
                        valid_ids = []
                        skipped_count = 0

                        for r in rows:
                            try:
                                # Pre-Filter: Skip Scholarship/Educational rows immediately
                                row_text = r.text.lower()
                                if "scholarship" in row_text or "educational" in row_text:
                                    skipped_count += 1
                                    continue
                                valid_ids.append(r.get_attribute('id').replace("billing-grid-row-", ""))
                            except: pass

                        if total_found == 0:
                            self.log_bcba(f"Found 0 total items for {cpt}. Reloading grid...", "warning")
                            driver.close()
                            driver.switch_to.window(driver.window_handles[0])
                            harvest_retry_count += 1
                            time.sleep(5)
                            continue
                        else:
                            all_ids.extend(valid_ids)
                            self.log_bcba(f"Found {total_found} total. Kept {len(valid_ids)} valid. Skipped {skipped_count} (Scholarship/Edu).", "success")
                            driver.close()
                            driver.switch_to.window(driver.window_handles[0])
                            break # Success, break retry loop
                    except Exception as e:
                        self.log_bcba(f"Error parsing grid: {e}", "error")
                        try:
                            driver.close()
                            driver.switch_to.window(driver.window_handles[0])
                        except Exception as cleanup_err:
                            self.log_bcba("Browser connection completely lost. Re-initializing driver...", "warning")
                            self.setup_driver_and_login()
                            driver = self.driver
                            
                        harvest_retry_count += 1
                        time.sleep(5)

        unique_ids = list(set(all_ids))

        # --- BCBA RISK LEVEL 1 SKIPPING ---
        try:
            import sqlite3
            l1_db_path = os.path.join(BASE_FOLDER, "level1_skips_bcba.db")
            conn = sqlite3.connect(l1_db_path, timeout=60)
            c = conn.cursor()
            c.execute("CREATE TABLE IF NOT EXISTS level1_skips (id TEXT PRIMARY KEY)")
            c.execute("SELECT id FROM level1_skips")
            skipped_ids = set([row[0] for row in c.fetchall()])
            conn.close()

            if skipped_ids:
                count_before = len(unique_ids)
                unique_ids = [uid for uid in unique_ids if str(uid) not in skipped_ids]
                l1_skipped = count_before - len(unique_ids)
                if l1_skipped > 0:
                    self.log_bcba(f"Filtering: Removed {l1_skipped} Risk Level 1 records from previous BCBA runs. (Workload: {len(unique_ids)})", "success")
        except Exception as e:
            self.log_bcba(f"Error filtering BCBA Risk Level 1 from DB: {e}", "error")

        self.log_bcba(f"Starting Content Audit for {len(unique_ids)} items...", "info")

        results = [] # Collection for report
        futures = []

        # Process Loop (Sequential extraction, Parallel analysis)
        with ThreadPoolExecutor(max_workers=10) as executor:
            for idx, entry_id in enumerate(unique_ids):
                if idx >= 1500: break
                for _bcba_attempt in range(3):  # up to 2 retries per entry
                 try:
                    self.log_bcba(f"[{idx+1}/{len(unique_ids)}] Extracting {entry_id}...", "info")
                    driver.execute_script("window.open('');")
                    driver.switch_to.window(driver.window_handles[-1])
                    driver.get(f"https://members.centralreach.com/#billingmanager/billing/?billingEntryId={entry_id}")

                    # Force focus to viewport
                    try:
                        driver.execute_script("window.focus();")
                        # Click safe header element to avoid 'Save Filter'
                        header = driver.find_element(By.ID, "header")
                        header.click()
                    except: pass

                    rid = f"billing-grid-row-{entry_id}"
                    try:
                        wait = WebDriverWait(driver, 20)
                        row_el = wait.until(EC.presence_of_element_located((By.ID, rid)))

                        entry_data = {"Entry_ID": entry_id}
                        cells = row_el.find_elements(By.TAG_NAME, "td")
                        if len(cells) > 12:
                            entry_data['Date'] = cells[6].text.strip()
                            entry_data['Time_Range'] = cells[7].text.strip()

                            # Client Name & ID
                            try:
                                c_link = cells[8].find_element(By.CSS_SELECTOR, "a.vcard")
                                entry_data['Client_Name'] = c_link.text.strip()
                                entry_data['Client_ID'] = c_link.get_attribute("contactid")
                            except:
                                entry_data['Client_Name'] = cells[8].text.strip()
                                entry_data['Client_ID'] = "Unknown"

                            entry_data['Payor'] = cells[9].text.strip()

                            # Provider Name & ID
                            try:
                                p_link = cells[10].find_element(By.CSS_SELECTOR, "a.vcard")
                                entry_data['Provider_Name'] = p_link.text.strip()
                                entry_data['Provider_ID'] = p_link.get_attribute("contactid")
                            except:
                                entry_data['Provider_Name'] = cells[10].text.strip()
                                entry_data['Provider_ID'] = "Unknown"

                            raw_code_text = cells[12].text.strip()
                            entry_data['Service_Code'] = raw_code_text.split(':')[0]
                            try: entry_data['Location'] = cells[13].find_element(By.TAG_NAME, "span").get_attribute("textContent").strip()
                            except: entry_data['Location'] = cells[13].text.strip()

                            # --- FILTERING ---
                            # 1. Location Filtering
                            if target_locations:
                                client_id = str(entry_data.get('Client_ID', '')).split('.')[0]
                                m_data = self.mapping.get(client_id)
                                ensora_site = m_data.get('site', 'Unknown') if m_data else 'Unknown'
                                if ensora_site not in target_locations:
                                    # We don't log every skip to avoid spam, just close and continue
                                    try:
                                        driver.close()
                                        driver.switch_to.window(driver.window_handles[0])
                                    except: pass
                                    continue

                            payor_lower = entry_data['Payor'].lower()
                            if "ohio autism scholarship" in payor_lower or "scholarship" in payor_lower:
                                self.log_bcba(f"Skipping {entry_id}: Scholarship Payor", "info")
                                try:
                                    driver.close()
                                    driver.switch_to.window(driver.window_handles[0])
                                except: pass
                                continue

                            if "educational" in raw_code_text.lower():
                                self.log_bcba(f"Skipping {entry_id}: Educational Code", "info")
                                try:
                                    driver.close()
                                    driver.switch_to.window(driver.window_handles[0])
                                except: pass
                                continue

                        # Preview
                        dropdown = row_el.find_element(By.CSS_SELECTOR, ".grid-dropdown-menu-2")
                        driver.execute_script("arguments[0].click();", dropdown)
                        preview_btn = wait.until(EC.element_to_be_clickable((By.CSS_SELECTOR, "a[data-toggle='timesheet-preview']")))
                        driver.execute_script("arguments[0].click();", preview_btn)
                        wait.until(EC.visibility_of_element_located((By.ID, "modal-entry-preview")))
                        time.sleep(1)

                        # --- OVERVIEW EXTRACTION ---
                        try:
                            ov = driver.find_element(By.ID, "preview-overview")
                            st = ov.find_element(By.XPATH, ".//span[contains(@data-bind, 'text: fields().formattedTimeWorkedFrom()')]").text
                            et = ov.find_element(By.XPATH, ".//span[contains(@data-bind, 'text: fields().formattedTimeWorkedTo()')]").text
                            entry_data['Start_Time'] = st
                            entry_data['End_Time'] = et
                        except:
                            entry_data['Start_Time'] = "N/A"
                            entry_data['End_Time'] = "N/A"

                        # Note Text
                        notes_tab = driver.find_element(By.CSS_SELECTOR, "a[href='#preview-notes']")
                        driver.execute_script("arguments[0].click();", notes_tab)
                        time.sleep(1)

                        note_items = driver.find_elements(By.CSS_SELECTOR, "#preview-notes .list-group-item")
                        if note_items:
                            driver.execute_script("arguments[0].click();", note_items[0])
                            time.sleep(2)

                            iframes = driver.find_elements(By.TAG_NAME, "iframe")
                            target_frame = next((f for f in iframes if "_ifr" in f.get_attribute("id") or "tiny" in f.get_attribute("id").lower()), None)
                            if target_frame:
                                driver.switch_to.frame(target_frame)
                                time.sleep(FRAME_SWITCH_STABILIZATION_DELAY)  # Let frame content stabilize
                                html_src = driver.page_source
                                soup = BeautifulSoup(html_src, 'html.parser')

                                # New Layout Extraction
                                def get_data_content(name):
                                    el = soup.find(attrs={"data-content": name})
                                    return el.get_text(strip=True) if el else None

                                entry_data['CAT_Client_Name'] = get_data_content("clientFullName")
                                entry_data['CAT_DOB'] = get_data_content("clientBirthDate")
                                entry_data['CAT_Service_Code'] = get_data_content("serviceCode")
                                entry_data['CAT_Service_Desc'] = get_data_content("serviceDescription")
                                entry_data['CAT_Attestation'] = get_data_content("formDropDown")
                                entry_data['CAT_Diagnosis'] = "N/A"

                                # Try to find Diagnosis specifically
                                diag_el = soup.find(string=re.compile(r"Diagnosis:", re.I))
                                if diag_el:
                                    # Check parent or current element
                                    txt = diag_el.parent.get_text(strip=True)
                                    if "Diagnosis:" in txt:
                                        entry_data['CAT_Diagnosis'] = txt.split("Diagnosis:", 1)[1].strip()
                                    else:
                                        entry_data['CAT_Diagnosis'] = txt

                                # Notes from RichTextArea
                                notes_el = soup.find(attrs={"data-content": "formRichTextArea"})
                                notes_text = ""
                                if notes_el:
                                    # Prefer the text inside the div if it exists
                                    notes_text = notes_el.get_text(separator="\n", strip=True)
                                    # Fallback to data-options if needed
                                    if not notes_text and notes_el.get('data-options'):
                                        try:
                                            opts = json.loads(notes_el['data-options'])
                                            if 'inputText' in opts:
                                                notes_text = BeautifulSoup(opts['inputText'], 'html.parser').get_text(separator="\n", strip=True)
                                        except: pass

                                full_text = driver.find_element(By.TAG_NAME, "body").text

                                # Build a clear structured header for the AI
                                structured_header = []
                                if entry_data.get('CAT_Service_Code'): structured_header.append(f"SERVICE PROVIDED: {entry_data['CAT_Service_Code']} - {entry_data.get('CAT_Service_Desc', '')}")
                                if entry_data.get('CAT_Attestation'): structured_header.append(f"SESSION ATTESTATION: {entry_data['CAT_Attestation']}")
                                if notes_text: structured_header.append(f"CLINICAL NOTES:\n{notes_text}")

                                if structured_header:
                                    full_text = "--- STRUCTURED DATA ---\n" + "\n".join(structured_header) + "\n\n--- FULL BODY TEXT ---\n" + full_text

                                entry_data['Note_Text'] = full_text

                                # Extract Signature Image
                                try:
                                    images = driver.find_elements(By.TAG_NAME, "img")
                                    for img in images:
                                        src = img.get_attribute("src")
                                        if src and "data:image" in src:
                                            import base64
                                            header, encoded = src.split(",", 1)
                                            data = base64.b64decode(encoded)
                                            fname = f"sig_bcba_{entry_id}.png"
                                            path = os.path.join(SCREENSHOT_DIR, fname)
                                            with open(path, "wb") as f:
                                                f.write(data)
                                            entry_data['Signature_Filename'] = fname
                                            break
                                except: pass

                                driver.switch_to.default_content()

                                # --- EXTRACT TIMES FROM NOTE ---
                                # Robust regex for 12:30pm, 4p, 4:00 P.M. etc.
                                found_times = re.findall(r"(\d{1,2}(?::\d{2})?\s*(?:AM|PM|am|pm|A\.M\.|P\.M\.|[apAP]))", full_text)

                                def normalize_extracted_time(t_str):
                                    try:
                                        t_str = t_str.lower().strip().replace(".", "")
                                        # Add :00 if missing (e.g., 4p -> 4:00p)
                                        if ":" not in t_str:
                                            match = re.search(r"(\d+)", t_str)
                                            if match:
                                                num = match.group(1)
                                                suffix = t_str.replace(num, "").strip()
                                                t_str = f"{num}:00{suffix}"

                                        # Validate Hour
                                        hour_match = re.search(r"^(\d{1,2})", t_str)
                                        if hour_match:
                                            h = int(hour_match.group(1))
                                            if h > 12: return "Invalid Time" # Reject 26:00, 13:00 etc. (Assuming 12h format)

                                        # Ensure AM/PM format
                                        if "p" in t_str and "pm" not in t_str: t_str = t_str.replace("p", " PM")
                                        elif "a" in t_str and "am" not in t_str: t_str = t_str.replace("a", " AM")

                                        return t_str.upper()
                                    except: return "Error"

                                # Filter out Invalid/Error times
                                valid_times = []
                                for t in found_times:
                                    norm = normalize_extracted_time(t)
                                    if "Invalid" not in norm and "Error" not in norm:
                                        valid_times.append(norm)

                                entry_data['Start_Time'] = valid_times[0] if len(valid_times) > 0 else "Not Found"
                                entry_data['End_Time'] = valid_times[1] if len(valid_times) > 1 else "Not Found"

                                # --- DATE MISMATCH CHECK ---
                                entry_data['Note_Date_Found'] = "Not Found" # Default
                                try:
                                    raw_date = entry_data['Date']
                                    # Handle m/d/yy (2 digit year) vs m/d/yyyy
                                    if len(raw_date.split('/')[-1]) == 2:
                                        ts_date = datetime.strptime(raw_date, "%m/%d/%y")
                                    else:
                                        ts_date = datetime.strptime(raw_date, "%m/%d/%Y")

                                    # Normalize for report
                                    entry_data['Date'] = ts_date.strftime("%m/%d/%Y")

                                    # Regex to find date in text
                                    date_regex = r"(\d{1,2}[/-]\d{1,2}[/-]\d{2,4})"
                                    note_dates = re.findall(date_regex, full_text)
                                    if note_dates:
                                        entry_data['Note_Date_Found'] = note_dates[0]

                                    check_fmts = [
                                        ts_date.strftime("%m/%d/%Y"),
                                        ts_date.strftime("%#m/%#d/%Y"),
                                        ts_date.strftime("%b %d, %Y"),
                                        ts_date.strftime("%m/%d/%y"),
                                        ts_date.strftime("%#m/%#d/%y")
                                    ]
                                    if not any(f in full_text for f in check_fmts):
                                        entry_data['Date_Mismatch'] = True
                                except: pass

                                # SUBMIT TO THREAD POOL FOR ANALYSIS
                                futures.append(executor.submit(self.process_bcba_item, entry_data))

                    except Exception as e:
                        self.log_bcba(f"Error processing {entry_id}: {e}", "error")

                    driver.close()
                    driver.switch_to.window(driver.window_handles[0])
                    break  # Entry processed successfully — exit retry loop
                 except Exception as e:
                    err_str = str(e).lower()
                    fatal_session_errors = FATAL_SESSION_ERRORS
                    is_session_fatal = any(x in err_str for x in fatal_session_errors)

                    if is_session_fatal and _bcba_attempt < 2:
                        self.log_bcba(f"Session lost on {entry_id} (attempt {_bcba_attempt + 1}). Re-initializing driver...", "warning")
                        try:
                            self.setup_driver_and_login()
                            driver = self.driver
                        except Exception as reinit_e:
                            self.log_bcba(f"Driver re-init failed: {reinit_e}. Skipping {entry_id}.", "error")
                            break
                    elif _bcba_attempt < 2:
                        self.log_bcba(f"Fatal error on {entry_id} (attempt {_bcba_attempt + 1}): {e}. Retrying...", "error")
                        try:
                            if len(driver.window_handles) > 1: driver.close()
                            driver.switch_to.window(driver.window_handles[0])
                        except: pass
                        time.sleep(2)
                    else:
                        self.log_bcba(f"Fatal error on {entry_id}: {e}", "error")
                        try:
                            if len(driver.window_handles) > 1: driver.close()
                            driver.switch_to.window(driver.window_handles[0])
                        except: pass

            # Wait for all futures to complete
            for future in as_completed(futures):
                res = future.result()
                if res: results.append(res)

        # FINAL REPORTING
        if results:
            self._save_bcba_report(results)

    def _check_ids_and_update_map(self):
        """Checks if current DF has IDs missing from the JSON map."""
        if self.df_audit is None or self.df_audit.empty: return

        # 1. Get unique IDs from the loaded CSV
        csv_ids = self.df_audit['ClientId'].astype(str).apply(lambda x: x.split('.')[0]).unique()

        # 2. Compare against loaded mapping
        missing_ids = [cid for cid in csv_ids if cid not in self.mapping]

        # 3. If missing found, try normal update first
        if missing_ids:
            self.log_rbt(f"⚠️ Found {len(missing_ids)} IDs not in Map. Attempting Map Update...", 'warning')
            mapper = CatalystMapper(self.rbt_queue)
            if mapper.run_mapping():
                self._load_map()

        # 4. Re-check after normal update
        missing_ids = [cid for cid in csv_ids if cid not in self.mapping]

        # 5. AUTO-FIX MISSING STUDENTS
        if missing_ids:
            self.log_rbt(f"⚠️ {len(missing_ids)} IDs still missing. Attempting AUTO-FIX...", 'warning')

            # Prepare Fix List
            fix_list = []
            for cid in missing_ids:
                try:
                    row = self.df_audit[self.df_audit['ClientId'].astype(str).str.contains(cid)].iloc[0]
                    first = str(row.get('ClientFirstName', '')).strip()
                    last = str(row.get('ClientLastName', '')).strip()
                    # Format Name like Catalyst Search (Last, First usually best, but code handles First Last)
                    name = f"{first} {last}"
                    fix_list.append({'name': name, 'id': cid})
                except: pass

            # Run Fixer
            mapper = CatalystMapper(self.rbt_queue)
            fixed_clients = mapper.fix_missing_ids(fix_list) # Now returns list of names or count

            if fixed_clients: # If True or List
                self.log_rbt(f"✅ Fixes applied! Running Final Map Update...", 'success')

                # NOTIFY SUCCESSFUL FIXES
                if GOOGLE_CHAT_WEBHOOK and isinstance(fixed_clients, list):
                    success_list_str = "\n".join([f"• {x['name']} (ID: {x['id']})" for x in fixed_clients])
                    payload = {
                        "cardsV2": [{
                            "card": {
                                "header": {
                                    "title": "✅ Ensora IDs Auto-Fixed",
                                    "subtitle": "System Update",
                                    "imageUrl": "https://fonts.gstatic.com/s/i/short-term/release/googlegss/done/default/24px.svg"
                                },
                                "sections": [{
                                    "widgets": [
                                        {"textParagraph": {"text": "The bot automatically found and updated the following students in Ensora with their correct CentralReach IDs."}},
                                        {"textParagraph": {"text": f"<b>Updated Profiles:</b>\n{success_list_str}"}}
                                    ]
                                }]
                            }
                        }]
                    }
                    try: requests.post(GOOGLE_CHAT_WEBHOOK, json=payload, headers={'Content-Type': 'application/json'}, verify=False, timeout=10)
                    except: pass

                # Re-run mapping to ingest the fixes
                if mapper.run_mapping():
                    self._load_map()

        # 6. Final check for still-missing IDs to notify Admin
        still_missing = []
        for cid in csv_ids:
            if cid not in self.mapping:
                # Find the name in the dataframe
                try:
                    row = self.df_audit[self.df_audit['ClientId'].astype(str).str.contains(cid)].iloc[0]
                    name = f"{row.get('ClientFirstName')} {row.get('ClientLastName')}"
                    still_missing.append(f"• {name} (ID: {cid})")
                except:
                    still_missing.append(f"• Unknown (ID: {cid})")

        if still_missing and GOOGLE_CHAT_WEBHOOK:
            missing_list_str = "\n".join(still_missing)
            payload = {
                "cardsV2": [{
                    "card": {
                        "header": {
                            "title": "❌ Missing Ensora IDs",
                            "subtitle": "Manual Fix Required",
                            "imageUrl": "https://fonts.gstatic.com/s/i/short-term/release/googlegss/error/default/24px.svg"
                        },
                        "sections": [{
                            "header": "Action Required",
                            "widgets": [
                                {"textParagraph": {"text": "The bot attempted to add these students to Ensora but could not find/update them (likely name mismatch or not in system). Please verify manually."}},
                                {"textParagraph": {"text": f"<b>Clients Not Found:</b>\n{missing_list_str}"}}
                            ]
                        }]
                    }
                }]
            }
            try: requests.post(GOOGLE_CHAT_WEBHOOK, json=payload, headers={'Content-Type': 'application/json'}, verify=False, timeout=10)
            except: pass
            self.log_rbt(f"Sent notification for {len(still_missing)} missing IDs.", 'error')
        elif not still_missing:
            self.log_rbt("All Client IDs verified in Map.", 'success')

    def process_rbt_file(self, csv_path, target_locations=None):
        if target_locations is None: target_locations = []
        try:
            # We must use header=0 to read the actual column names from the first row
            df_raw = pd.read_csv(csv_path, encoding='utf-8-sig', header=0, on_bad_lines='skip', low_memory=False)
            
            # Create an empty DataFrame to hold our standardized columns
            df = pd.DataFrame()
            
            # ==========================================
            # RBT / BILLING GRID EXPORT MAPPING
            # ==========================================
            def get_col(possible_names):
                for name in possible_names:
                    if name in df_raw.columns:
                        return df_raw[name]
                return pd.Series([''] * len(df_raw))

            df = pd.DataFrame()
            
            # Exact columns from the new Billing Grid Export
            df['Id'] = get_col(['Id', 'BillingEntryId'])
            df['DateOfService'] = get_col(['DateOfService', 'Date'])
            df['TimeWorkedFrom'] = get_col(['TimeWorkedFrom'])
            df['TimeWorkedTo'] = get_col(['TimeWorkedTo'])
            
            df['ClientId'] = get_col(['ClientId'])
            df['ClientFirstName'] = get_col(['ClientFirstName'])
            df['ClientLastName'] = get_col(['ClientLastName'])
            
            df['ProviderId'] = get_col(['ProviderId'])
            df['ProviderFirstName'] = get_col(['ProviderFirstName'])
            df['ProviderLastName'] = get_col(['ProviderLastName'])
            
            df['ProcedureCode'] = get_col(['ProcedureCode'])
            df['LocationDescription'] = get_col(['LocationDescription'])
            df['PayorName'] = get_col(['PayorName'])

            # Properly strip Date and Times
            df['DateOfService'] = df['DateOfService'].astype(str).apply(lambda x: x.split(" ")[0])
            df['DateOfService'] = pd.to_datetime(df['DateOfService'], errors='coerce').dt.strftime('%m/%d/%Y')
            df['TimeWorkedFrom'] = pd.to_datetime(df['TimeWorkedFrom'], errors='coerce').dt.strftime('%I:%M %p')
            df['TimeWorkedTo'] = pd.to_datetime(df['TimeWorkedTo'], errors='coerce').dt.strftime('%I:%M %p')

            df['ProviderId'] = df['ProviderId'].astype(str).apply(lambda x: x.split('.')[0])
            
            # Location Address mapping
            df['Address1'] = get_col(['LocationAddressLine1', 'Address1'])
            df['City'] = get_col(['LocationCity', 'City'])
            df['State'] = get_col(['LocationStateProvince', 'State'])
            df['Zip'] = get_col(['LocationZipPostalCode', 'Zip'])
            
            # PayorName for filtering
            df['PayorName'] = get_col(['PayorName'])

            # --- PRE-FILTERING & LOGGING ---
            initial_count = len(df)

            # 1. Filter Scholarship (Payor Name)
            # Find what we are skipping
            skipped_sch = df[df['PayorName'].astype(str).str.contains("Scholarship", case=False, na=False)]
            sch_count = len(skipped_sch)

            # Apply Filter
            df = df[~df['PayorName'].astype(str).str.contains("Scholarship", case=False, na=False)]

            # 2. Filter Educational (Procedure Code)
            skipped_edu = df[df['ProcedureCode'].astype(str).str.contains("Educational", case=False, na=False)]
            edu_count = len(skipped_edu)

            df = df[~df['ProcedureCode'].astype(str).str.contains("Educational", case=False, na=False)]

            final_count = len(df)
            total_skipped = initial_count - final_count

            if total_skipped > 0:
                self.log_rbt(f"Filtering: Removed {sch_count} Scholarship and {edu_count} Educational rows. (Workload: {final_count})", "success")
            else:
                self.log_rbt(f"No rows filtered. Total workload: {final_count}", "warning")
                # Debug: Log sample payors to verify index
                sample_payors = df['PayorName'].dropna().unique()[:3]
                self.log_rbt(f"DEBUG PAYORS: {sample_payors}", "warning")

            # Properly strip Date and Times
            df['DateOfService'] = df['DateOfService'].astype(str).apply(lambda x: x.split(" ")[0])
            df['DateOfService'] = pd.to_datetime(df['DateOfService'], errors='coerce').dt.strftime('%m/%d/%Y')
            df['TimeWorkedFrom'] = pd.to_datetime(df['TimeWorkedFrom'], errors='coerce').dt.strftime('%I:%M %p')
            df['TimeWorkedTo'] = pd.to_datetime(df['TimeWorkedTo'], errors='coerce').dt.strftime('%I:%M %p')

            df['ProviderId'] = df['ProviderId'].astype(str).apply(lambda x: x.split('.')[0])

            # Set the dataframe context for the helper method
            self.df_audit = df

            # --- MAP CHECK (Centralized) ---
            self._check_ids_and_update_map()

            # --- OVERLAP DETECTION ---
            self.log_rbt("Running Compliance Overlap Scan...", "info")
            def _t_to_m(t_str):
                try:
                    dt = datetime.strptime(str(t_str).strip(), "%I:%M %p")
                    return dt.hour * 60 + dt.minute
                except: return 0

            session_data = []
            for idx, row in df.iterrows():
                session_data.append({
                    'idx': idx, 'pid': str(row['ProviderId']), 'cid': str(row['ClientId']),
                    'dos': str(row['DateOfService']), 'cpt': str(row['ProcedureCode']),
                    'start': _t_to_m(row['TimeWorkedFrom']), 'end': _t_to_m(row['TimeWorkedTo'])
                })

            df['Overlap_Issue'] = ""
            df['Conflict_ID'] = ""
            overlaps_found = 0

            for i in range(len(session_data)):
                s1 = session_data[i]
                for j in range(i + 1, len(session_data)):
                    s2 = session_data[j]
                    if s1['dos'] != s2['dos']: continue

                    if s1['start'] < s2['end'] and s1['end'] > s2['start']:
                        issue = ""
                        if s1['pid'] == s2['pid'] and '97153' in s1['cpt'] and '97153' in s2['cpt']:
                            issue = "OVERLAP (PROVIDER)"
                        if s1['cid'] == s2['cid']:
                            issue = (issue + " OVERLAP (CLIENT)").strip()

                        if issue:
                            cid = f"CFL_{i}_{j}"
                            df.at[s1['idx'], 'Overlap_Issue'] = issue; df.at[s1['idx'], 'Conflict_ID'] = cid
                            df.at[s2['idx'], 'Overlap_Issue'] = issue; df.at[s2['idx'], 'Conflict_ID'] = cid
                            overlaps_found += 1

            if overlaps_found > 0:
                self.log_rbt(f"⚠️ {overlaps_found} Overlaps Detected!", "error")
                # Send Overlap Alert Email
                overlaps = df[df['Overlap_Issue'] != ""].to_dict('records')
                send_overlap_alert_email(overlaps)

            # --- INCREMENTAL FILTERING DISABLED (Full Re-Audit) ---
            # self.log_rbt("Checking history to skip verified sessions...", "info")
            # (Database check logic removed to force fresh audit every time)

            # --- FILTER RISK LEVEL 1 ITEMS ---
            try:
                import sqlite3
                l1_db_path = os.path.join(BASE_FOLDER, "level1_skips.db")
                conn = sqlite3.connect(l1_db_path, timeout=60)
                c = conn.cursor()
                c.execute("CREATE TABLE IF NOT EXISTS level1_skips (id TEXT PRIMARY KEY)")
                c.execute("SELECT id FROM level1_skips")
                skipped_ids = set([row[0] for row in c.fetchall()])
                conn.close()

                if skipped_ids:
                    l1_count_before = len(df)
                    df = df[~df['Id'].astype(str).isin(skipped_ids)]
                    l1_skipped = l1_count_before - len(df)
                    if l1_skipped > 0:
                        self.log_rbt(f"Filtering: Removed {l1_skipped} Risk Level 1 records from previous runs. (Workload: {len(df)})", "success")
            except Exception as e:
                self.log_rbt(f"Error filtering Risk Level 1 from DB: {e}", "error")

            df = df.sort_values(by=['ClientId', 'DateOfService']).reset_index(drop=True)

            # --- LOCATION-BASED WORKER SPLITTING ---

            # 1. Assign Location to each row
            def get_loc(cid):
                cid = str(cid).split('.')[0]
                m = self.mapping.get(cid)
                if m: return m.get('site', 'Unknown')
                return "Unknown"

            df['Worker_Location'] = df['ClientId'].apply(get_loc)

            # Filter by Target Locations if specified
            if target_locations:
                self.log_rbt(f"Target Locations Selected: {', '.join(target_locations)}", "info")
                pre_loc_filter_count = len(df)
                df = df[df['Worker_Location'].isin(target_locations)]
                loc_filtered_count = pre_loc_filter_count - len(df)

                if loc_filtered_count > 0:
                    self.log_rbt(f"Filtering: Removed {loc_filtered_count} sessions not in the selected target locations. (Workload: {len(df)})", "success")

                if df.empty:
                    self.log_rbt("No sessions matched the selected target locations.", "error")
                    return
            else:
                self.log_rbt("Target Locations: ALL (No locations filtered)", "info")

            # 2. Group by Location
            grouped = df.groupby('Worker_Location')

            procs = [] # Unused in sequential mode but kept for reference if needed
            global progress_counter
            progress_counter = multiprocessing.Value('i', 0)
            total_rows = len(df)

            # Create Manager and Lock for Email and Browser Launch
            manager = multiprocessing.Manager()
            email_lock = manager.Lock()
            # driver_lock will be created per-attempt to prevent deadlocks from terminated workers

            worker_id_seq = 1

            self.log_rbt(f"Partitioning workload by Location (SEQUENTIAL MODE - 1 worker per 5 sessions)...", "info")

            for location, group_df in grouped:
                count = len(group_df)
                if count == 0: continue

                location_start_progress = progress_counter.value
                max_location_restarts = 3
                location_restarts = 0

                while location_restarts <= max_location_restarts:
                    driver_lock = manager.Lock() # Fresh lock for each attempt to prevent orphaned locks if workers are terminated
                    
                    if location_restarts > 0:
                        progress_counter.value = location_start_progress

                    # Rule: 1 browser per SESSIONS_PER_WORKER sessions to reduce RAM pressure
                    needed_workers = int(np.ceil(count / SESSIONS_PER_WORKER))
                    # Cap workers to prevent OOM crashes (each Chrome instance uses ~150-300MB RAM)
                    if needed_workers > MAX_WORKERS_PER_LOCATION: needed_workers = MAX_WORKERS_PER_LOCATION

                    self.log_rbt(f"Processing Location: {location} | Sessions: {count} | Workers: {needed_workers}", "info")

                    # --- RAM-Aware Spawning ---
                    # Lowered threshold slightly to prevent OS paging thrash with high worker counts
                    while psutil.virtual_memory().percent > RAM_SPAWN_THRESHOLD:
                        self.log_rbt(f"⚠️ System RAM is high ({psutil.virtual_memory().percent}%). Waiting 30s before spawning new workers...", "warning")
                        time.sleep(30)

                    # Split group_df into needed_workers chunks
                    chunk_size = int(np.ceil(count / needed_workers))
                    chunks = [group_df.iloc[i:i + chunk_size] for i in range(0, count, chunk_size)]

                    location_procs = []

                    for i, chunk in enumerate(chunks):
                        if len(chunk) == 0: continue
                        
                        # Calculate a localized delay (10 seconds per worker in THIS location batch)
                        local_stagger_delay = i * 10
                        
                        # Pass location, driver_lock, and local_stagger_delay
                        p = multiprocessing.Process(target=worker_task, args=(
                            worker_id_seq, chunk, self.mapping, PROVIDER_EMAILS, SITE_MANAGERS, 
                            self.rbt_queue, self.rbt_queue, DRIVER_PATH, progress_counter, 
                            total_rows, ENSORA_USER, ENSORA_PASS, TEST_MODE, location, 
                            driver_lock, local_stagger_delay
                        ))
                        p.start()
                        location_procs.append(p)
                        worker_id_seq += 1

                    # --- WATCHDOG LOOP (Per Location) ---
                    last_val = -1
                    stagnant_since = time.time()
                    last_heartbeat = 0 # Force immediate first heartbeat
                    stuck_count = 0
                    is_stalled = False

                    while any(p.is_alive() for p in location_procs):
                        curr_val = progress_counter.value
                        now = time.time()

                        if curr_val > last_val:
                            stagnant_since = now

                        if (now - last_heartbeat) >= 60:
                            last_heartbeat = now
                            cpu = psutil.cpu_percent()
                            ram = psutil.virtual_memory().percent

                            if curr_val == last_val:
                                stuck_count += 1
                                self.log_rbt(f"💓 HEARTBEAT [{location}]: CPU: {cpu}% | RAM: {ram}% | Progress: {curr_val}/{total_rows} | Stuck: {stuck_count}/15 mins", "warning")

                                if stuck_count >= 15: # Increased from 3
                                    self.log_rbt(f"⚠️ CRITICAL STALL: {location} stuck at {curr_val}/{total_rows} for 15 minutes! Terminating workers...", "error")
                                    is_stalled = True
                                    for p in location_procs:
                                        if p.is_alive():
                                            p.terminate()
                                    cleanup_browsers(kill_all=True) # Now safe to kill all because we terminated location procs
                                    break
                            else:
                                stuck_count = 0
                                self.log_rbt(f"💓 HEARTBEAT [{location}]: CPU: {cpu}% | RAM: {ram}% | Progress: {curr_val}/{total_rows}", "info")

                            last_val = curr_val

                        elif (now - stagnant_since) > 600: # 10 Minutes fallback
                            self.log_rbt(f"⚠️ STALL in {location}: No movement at {curr_val}/{total_rows} for 10 minutes.", "error")
                            self.log_rbt("Terminating stuck workers...", "warning")
                            is_stalled = True
                            for p in location_procs:
                                if p.is_alive():
                                    p.terminate()

                            # Cleanup any zombie drivers left by terminated workers
                            cleanup_browsers(kill_all=True)
                            break

                        time.sleep(10)

                    # Ensure all are cleanup up
                    for p in location_procs:
                        if p.is_alive(): p.join(timeout=1)

                    if is_stalled:
                        location_restarts += 1
                        if location_restarts <= max_location_restarts:
                            self.log_rbt(f"⚠️ Location {location} stalled. Restarting workers (Attempt {location_restarts}/{max_location_restarts})...", "warning")
                            time.sleep(10)
                            continue
                        else:
                            self.log_rbt(f"⚠️ Location {location} failed to complete after {max_location_restarts} restarts.", "error")
                            break
                    else:
                        break # Finished normally without stall

                self.log_rbt(f"Location {location} Complete. Syncing logs (10s wait)...", "success")
                time.sleep(10) # INCREASED: Allow listener to drain queue completely for completeness

                # --- GENERATE & SEND LOCATION REPORT ---
                try:
                    loc_results = []
                    # Filter history for this location
                    # Note: We grab from history, which might contain previous runs if not cleared.
                    # But since we clear session on start usually, it should be fine.
                    # Better: check Audit_Timestamp? Or just filter by site.
                    for item in self.rbt_history:
                        if isinstance(item, dict) and item.get('extracted'):
                            ex = item['extracted']
                            # Robust matching
                            if str(ex.get('Ensora_Site', '')).strip() == str(location).strip():
                                loc_results.append(ex)

                    if loc_results:
                        fn = os.path.join(RBT_FOLDER, f"AUDIT_{location}_{datetime.now().strftime('%Y%m%d')}.xlsx")
                        self.log_rbt(f"Generating Report for {location} ({len(loc_results)} items)...", "info")

                        df_loc = pd.DataFrame(loc_results)

                        # Ensure Numeric Risk for Formatting
                        if 'Risk_Level' in df_loc.columns:
                            df_loc['Risk_Level'] = pd.to_numeric(df_loc['Risk_Level'], errors='coerce').fillna(0).astype(int)

                        # REORDER AND RENAME COLUMNS (Match Main Report)
                        rename_map = {
                            'TimeWorkedFrom': 'CR Start Time',
                            'TimeWorkedTo': 'CR End Time',
                            'ADL_Status': 'ADL Flag',
                            'Educational_Status': 'Educational Flag',
                            'Signature_Status': 'Signature Status',
                            'POS_Status': 'Place of Service Match',
                            'Screenshot_Drive_Link': 'Screenshot_Link',
                            'CAT_Signature': 'Signature File'
                        }
                        df_loc.rename(columns=rename_map, inplace=True)

                        desired_order = [
                            'Risk_Level', 'CAT_Status', 'DateOfService', 'CR Start Time', 'CR End Time',
                            'ClientFirstName', 'ClientLastName', 'ProviderFirstName', 'ProviderLastName',
                            'ProcedureCode', 'AI_Reason', 'CAT_Narrative_Notes', 'CAT_Skill_Data',
                            'CAT_Behaviors', 'Objective_Target_Count', 'ADL Flag', 'Educational Flag',
                            'Signature Status',
                            'PayorName', 'Full_Address', 'Conflict_ID', 'Catalyst_Mapped_Name',
                            'Ensora_Site', 'Is_AI_Note', 'Template_Type', 'CAT_Place_Of_Service',
                            'CAT_Goals', 'CAT_Barriers', 'CAT_Techniques', 'CAT_Client_Response',
                            'CAT_Progress', 'CAT_Atypical', 'CAT_SCDs', 'CAT_RRBs', 'Id', 'ClientId',
                            'LocationDescription', 'CAT_Date', 'CAT_Session_Time', 'CAT_Provider',
                            'Educational', 'Place of Service Match', 'Catalyst_Site', 'Screenshot_Link',
                            'Signature File'
                        ]

                        final_cols = [c for c in desired_order if c in df_loc.columns]
                        if final_cols: df_loc = df_loc[final_cols]

                        # Sort by Risk (descending)
                        if 'Risk_Level' in df_loc.columns:
                            df_loc.sort_values(by='Risk_Level', ascending=False, inplace=True)

                        # Apply Formatting
                        with pd.ExcelWriter(fn, engine='xlsxwriter') as writer:
                            df_loc.to_excel(writer, index=False, sheet_name='Audit Data')
                            wb, ws = writer.book, writer.sheets['Audit Data']

                            ws.freeze_panes(1, 0)
                            ws.autofilter(0, 0, len(df_loc), len(df_loc.columns) - 1)
                            ws.set_default_row(20)

                            fmt_6 = wb.add_format({'bg_color': '#8B0000', 'font_color': '#FFFFFF'})
                            fmt_5 = wb.add_format({'bg_color': '#FF0000', 'font_color': '#FFFFFF'})
                            fmt_4 = wb.add_format({'bg_color': '#FFA500'})
                            fmt_3 = wb.add_format({'bg_color': '#FFFF00'})
                            fmt_2 = wb.add_format({'bg_color': '#ADD8E6'})
                            fmt_1 = wb.add_format({'bg_color': '#90EE90'})

                            if 'Risk_Level' in df_loc.columns:
                                r_idx = df_loc.columns.get_loc('Risk_Level')
                                r_letter = chr(65 + r_idx) if r_idx < 26 else 'Z'

                                num_rows = len(df_loc)
                                num_cols = len(df_loc.columns)

                                for level, fmt in [(6, fmt_6), (5, fmt_5), (4, fmt_4), (3, fmt_3), (2, fmt_2), (1, fmt_1)]:
                                    ws.conditional_format(1, 0, num_rows, num_cols - 1, {
                                        'type': 'formula',
                                        'criteria': f'=${r_letter}2={level}',
                                        'format': fmt
                                    })

                        drive_link = upload_to_drive_global(fn)

                        # Recipients
                        mgrs = SITE_MANAGERS.get(location, [])
                        if not mgrs:
                            # Robust Fallback: Normalize spaces and case
                            norm_loc = str(location).replace(" ", "").upper()
                            for k, v in SITE_MANAGERS.items():
                                if str(k).replace(" ", "").upper() == norm_loc:
                                    mgrs = v
                                    break

                        if isinstance(mgrs, str): mgrs = [mgrs]
                        recipients = REPORT_RECEIVERS + list(mgrs)

                        send_report_email(
                            recipients,
                            f"Audit Report: {location} - {getattr(self, 'audit_date', datetime.now().strftime('%Y-%m-%d'))}",
                            f"The automated audit for {location} has completed. Please find the report linked below.",
                            drive_link=drive_link
                        )
                        self.log_rbt(f"Report Sent for {location}.", "success")
                    else:
                        self.log_rbt(f"No results found for {location} to report.", "warning")
                except Exception as e:
                    self.log_rbt(f"Report Gen Error for {location}: {e}", "error")

            self.log_rbt("All Locations Processed.", "success")

            # (Completeness Validation Removed - DB Logic Disabled)

            self.log_rbt("All RBT Workers Finished. Generating Site Reports...", "success")
            self.rbt_queue.put({"msg": "FINALIZE_RUN"})

        except Exception as e:
            self.log_rbt(f"CSV Process Error: {e}", "error")

    def reprocess_existing_report(self, report_path):
        try:
            self.log_rbt(f"Reprocessing report: {os.path.basename(report_path)}...", "info")
            df = pd.read_excel(report_path)

            # Filter for items needing re-audit
            # Criteria: Risk >= 4 OR Status contains "MISSING"/"FAIL"/"ERROR"
            def needs_audit(row):
                risk = row.get('Risk_Level', 0)
                try: risk = int(risk)
                except: risk = 0

                status = str(row.get('CAT_Status', '')).upper()
                if risk >= 4: return True
                if "MISSING" in status or "FAIL" in status or "ERROR" in status or "NOT FOUND" in status: return True
                return False

            df = df[df.apply(needs_audit, axis=1)].copy()

            if df.empty:
                self.log_rbt("No items found needing re-audit.", "warning")
                return

            self.log_rbt(f"Found {len(df)} items to re-process.", "success")

            # Ensure critical columns exist (map from report names if needed)
            # Worker needs: ClientId, DateOfService, TimeWorkedFrom, ProviderLastName, etc.
            # The report should have these if it was generated by this bot.

            # Reset status for re-run
            df['CAT_Status'] = "RE-AUDITING"

            # Spawn Workers directly
            num_workers = 25
            chunk_size = int(np.ceil(len(df) / num_workers))
            chunks = [df.iloc[i:i + chunk_size] for i in range(0, len(df), chunk_size)]

            procs = []
            global progress_counter
            progress_counter = multiprocessing.Value('i', 0)
            total_rows = len(df)

            self.log_rbt(f"Starting workers for {total_rows} re-process items...", "info")

            for i, chunk in enumerate(chunks):
                if len(chunk) == 0: continue
                p = multiprocessing.Process(target=worker_task, args=(i+1, chunk, self.mapping, PROVIDER_EMAILS, SITE_MANAGERS, self.rbt_queue, self.rbt_queue, DRIVER_PATH, progress_counter, total_rows, ENSORA_USER, ENSORA_PASS, TEST_MODE))
                p.start()
                procs.append(p)

            # --- WATCHDOG LOOP (Reprocess) ---
            last_val = -1
            stagnant_since = time.time()
            last_heartbeat = 0 # Force immediate first heartbeat
            stuck_count = 0

            while any(p.is_alive() for p in procs):
                curr_val = progress_counter.value
                now = time.time()

                if curr_val > last_val:
                    stagnant_since = now

                if (now - last_heartbeat) >= 60:
                    last_heartbeat = now
                    cpu = psutil.cpu_percent()
                    ram = psutil.virtual_memory().percent

                    if curr_val == last_val:
                        stuck_count += 1
                        self.log_rbt(f"💓 HEARTBEAT [Reprocess]: CPU: {cpu}% | RAM: {ram}% | Progress: {curr_val}/{total_rows} | Stuck: {stuck_count}/3 mins", "warning")

                        if stuck_count >= 3:
                            self.log_rbt(f"⚠️ CRITICAL STALL: Reprocess stuck at {curr_val}/{total_rows} for 3 minutes! Terminating workers...", "error")
                            for p in procs:
                                if p.is_alive(): p.terminate()
                            cleanup_browsers()
                            break
                    else:
                        stuck_count = 0
                        self.log_rbt(f"💓 HEARTBEAT [Reprocess]: CPU: {cpu}% | RAM: {ram}% | Progress: {curr_val}/{total_rows}", "info")

                    last_val = curr_val

                elif (now - stagnant_since) > 600:
                    self.log_rbt(f"⚠️ STALL: No movement at {curr_val}/{total_rows} for 10 minutes. Terminating...", "error")
                    for p in procs:
                        if p.is_alive(): p.terminate()
                    cleanup_browsers()
                    break

                time.sleep(10)

            self.log_rbt("Reprocessing Finished.", "success")
            self.rbt_queue.put({"msg": "FINALIZE_RUN"})

        except Exception as e:
            self.log_rbt(f"Reprocess Error: {e}", "error")

# ==========================================
# BCBA BILLING AUDIT (97151, 97155, 97156)
# ==========================================
# The BCBA audit focuses on professional service compliance (97151/5/6).
# 1. Harvests billing entries from CentralReach (Billing Manager)
# 2. Extracts clinical note text for evaluation
# 3. Uses Gemini AI to check for medical necessity, duration, and signature
# 4. Reports flags and generates professional audit logs
    def start_bcba_only(self, target_locations=None):
        """
        Orchestrates a dedicated audit for BCBA billing codes.
        Unlike the RBT audit, this focuses on direct clinical note content evaluation.
        """
        if target_locations is None: target_locations = []
        # Day rollover check
        today_str = getattr(self, 'audit_date', datetime.now().strftime('%Y-%m-%d'))
        if self.last_run_date and self.last_run_date != today_str:
            self.log_bcba(f"Day rolled over ({self.last_run_date} -> {today_str}). Performing Session Reset for new run...", "info")
            self.last_run_date = today_str
            self.bcba_history = []
            self.rbt_history = []
            self.scheduling_history = []
            self._save_session()
            cleanup_browsers(kill_all=True)
            self.log_bcba("Session Memory Cleared. Ready.", "success")

        self.last_run_date = today_str
        self._save_session()

        if not self.driver: self.setup_driver_and_login()
        self.run_bcba_audit_loop(target_locations=target_locations)
        
        # Clean up shared driver immediately after BCBA audit is done
        if self.driver:
            try:
                self.log_bcba("Closing CentralReach driver...", "info")
                self.driver.quit()
                self.driver = None
            except: pass

    def start_rbt_only(self, target_locations=None):
        if target_locations is None: target_locations = []
        # Day rollover check
        today_str = getattr(self, 'audit_date', datetime.now().strftime('%Y-%m-%d'))
        if self.last_run_date and self.last_run_date != today_str:
            self.log_bcba(f"Day rolled over ({self.last_run_date} -> {today_str}). Performing Session Reset for new run...", "info")
            self.last_run_date = today_str
            self.bcba_history = []
            self.rbt_history = []
            self.scheduling_history = []
            self._save_session()
            cleanup_browsers(kill_all=True)
            self.log_bcba("Session Memory Cleared. Ready.", "success")

        self.last_run_date = today_str
        self._save_session()

        try:
            # Find latest CSV
            files = glob.glob(os.path.join(RBT_DOWNLOADS, "*.csv"))
            if not files:
                self.log_rbt("No existing CSV files found to process.", "error")
                return

            latest_file = max(files, key=os.path.getmtime)
            self.log_rbt(f"Starting Standalone RBT Audit on: {os.path.basename(latest_file)}", "info")

            # Reset map to ensure fresh data
            self._load_map()

            # Start Processing (re-uses existing worker logic)
            self.process_rbt_file(latest_file, target_locations=target_locations)

        except Exception as e:
            self.log_rbt(f"Standalone RBT Error: {e}", "error")

    def start_scheduling_audit(self, target_locations=None, csv_path=None):
        if target_locations is None: target_locations = []
        # Day rollover check
        today_str = getattr(self, 'audit_date', datetime.now().strftime('%Y-%m-%d'))
        if self.last_run_date and self.last_run_date != today_str:
            self.log_bcba(f"Day rolled over ({self.last_run_date} -> {today_str}). Performing Session Reset for new run...", "info")
            self.last_run_date = today_str
            self.bcba_history = []
            self.rbt_history = []
            self.scheduling_history = []
            self._save_session()
            cleanup_browsers(kill_all=True)
            self.log_bcba("Session Memory Cleared. Ready.", "success")

        self.last_run_date = today_str
        self._save_session()

        try:
            self.log_rbt("[SCHEDULING] Starting Scheduling Audit...", "info")
            
            if not csv_path:
                if not self.driver:
                    self.setup_driver_and_login()
                else:
                    # Refresh to ensure driver is responsive after BCBA phase
                    try:
                        self.driver.refresh()
                        time.sleep(5)
                    except:
                        self.log_rbt("[SCHEDULING] Driver unresponsive. Re-launching...", "warning")
                        self.setup_driver_and_login()

                # Export
                csv_path = self.run_scheduling_export()
                
                # Clean up shared driver immediately after export is done
                if self.driver:
                    try:
                        self.log_rbt("Closing CentralReach driver...", "info")
                        self.driver.quit()
                        self.driver = None
                    except: pass
            else:
                self.log_rbt(f"[SCHEDULING] Using provided CSV: {os.path.basename(csv_path)}", "success")

            if not csv_path:
                self.log_rbt("[SCHEDULING] Export Failed.", "error")
                return

            # Process
            self.process_scheduling_file(csv_path, target_locations=target_locations)

            # Generate Final Report
            self.log_rbt("[SCHEDULING] Processing complete. Generating Report...", "info")

            # Log Summary Stats
            total = len(self.scheduling_history)
            missing = sum(1 for x in self.scheduling_history if x.get('extracted', {}).get('CAT_Status') == 'NOTE MISSING')
            found = sum(1 for x in self.scheduling_history if x.get('extracted', {}).get('CAT_Status') == 'NOTE FOUND')

            self.log_rbt(f"[SUMMARY] Total: {total} | Note Found: {found} | Note Missing: {missing}", "warning")

            self._save_scheduling_report()

            self.log_rbt("[SCHEDULING] Audit Complete.", "success")
        except Exception as e:
            self.log_rbt(f"[SCHEDULING] Error: {e}", "error")

    def _save_scheduling_report(self, custom_email=None):
        try:
            # Collect results from history (filter for scheduling items)
            results = []
            for item in self.scheduling_history:
                if isinstance(item, dict) and item.get('extracted'):
                    res = item['extracted']
                    if res.get('Risk_Level') == 7:
                        results.append(res)

            if not results:
                self.log_rbt("No scheduling data found to report.", "warning")
                return

            df_all = pd.DataFrame(results)

            # SPLIT BY SITE
            unique_sites = df_all['Ensora_Site'].unique() if 'Ensora_Site' in df_all.columns else ['Unknown']

            for site in unique_sites:
                if not site or str(site).lower() == 'nan': continue

                df_site = df_all[df_all['Ensora_Site'] == site].copy()
                if df_site.empty: continue

                fn = os.path.join(RBT_FOLDER, f"SCHEDULING_AUDIT_{site}_{datetime.now().strftime('%Y%m%d')}.xlsx")

                # Reorder columns
                desired_order = [
                    'CAT_Status', 'AI_Risk', 'AI_Reason', 'AI_Feedback',
                    'ClientFirstName', 'ClientLastName', 'ProviderFirstName', 'ProviderLastName',
                    'DateOfService', 'TimeWorkedFrom', 'TimeWorkedTo', 'LocationDescription', 'Ensora_Site',
                    'ClientId', 'ProviderId', 'Id', 'Audit_Timestamp', 'Screenshot_Filename'
                ]
                final_cols = [c for c in desired_order if c in df_site.columns]
                if final_cols: df_site = df_site[final_cols]

                with pd.ExcelWriter(fn, engine='xlsxwriter') as writer:
                    df_site.to_excel(writer, index=False, sheet_name='Scheduling Audit')
                    wb, ws = writer.book, writer.sheets['Scheduling Audit']

                    ws.freeze_panes(1, 0)
                    ws.autofilter(0, 0, len(df_site), len(df_site.columns) - 1)
                    ws.set_default_row(20)

                    # Format: Red for Missing, Green for Found
                    fmt_red = wb.add_format({'bg_color': '#f87171', 'font_color': 'white'})
                    fmt_green = wb.add_format({'bg_color': '#4ade80', 'font_color': 'black'})

                    # Conditional Format on CAT_Status (Column A, index 0)
                    ws.conditional_format(1, 0, len(df_site), len(df_site.columns)-1, {
                        'type': 'text',
                        'criteria': 'containing',
                        'value': 'NOTE MISSING',
                        'format': fmt_red
                    })
                    ws.conditional_format(1, 0, len(df_site), len(df_site.columns)-1, {
                        'type': 'text',
                        'criteria': 'containing',
                        'value': 'NOTE FOUND',
                        'format': fmt_green
                    })

                drive_link = upload_to_drive_global(fn)

                # Determine Recipients
                if custom_email:
                    recipients = [custom_email]
                else:
                    mgrs = SITE_MANAGERS.get(site, [])
                    if not mgrs:
                        # Robust Fallback
                        norm_loc = str(site).replace(" ", "").upper()
                        for k, v in SITE_MANAGERS.items():
                            if str(k).replace(" ", "").upper() == norm_loc:
                                mgrs = v
                                break

                    if isinstance(mgrs, str): mgrs = [mgrs]
                    recipients = REPORT_RECEIVERS + list(mgrs)

                # Send Email
                if recipients:
                    send_report_email(
                        recipients,
                        f"Scheduling Audit Report: {site} - {getattr(self, 'audit_date', datetime.now().strftime('%Y-%m-%d'))}",
                        f"The automated scheduling audit (unconverted sessions) for {site} has completed. Please find the report attached or linked below.",
                        attachment_path=fn,
                        drive_link=drive_link
                    )
                    self.log_rbt(f"Scheduling Report for {site} Sent.", "success")

        except Exception as e:
            self.log_rbt(f"Scheduling Report Error: {e}", "error")

    def run_scheduling_export(self):
        self.log_rbt("[SCHEDULING] Exporting Unconverted Sessions...", "info")
        driver = self.driver
        wait = WebDriverWait(driver, 30)

        now = datetime.now()
        weekday = now.weekday()

        # Calculate Most Recent Sunday
        days_to_sunday = (weekday + 1) % 7
        recent_sunday = now - timedelta(days=days_to_sunday)

        if weekday in [2, 3, 4, 5]: # Wed - Sat
            start_date_dt = recent_sunday - timedelta(days=14) # 2 Sundays ago
        else: # Sun, Mon, Tue
            start_date_dt = recent_sunday - timedelta(days=21) # 3 Sundays ago

        if getattr(self, 'is_early_run', False) or (now.hour > 18 or (now.hour == 18 and now.minute >= 30)):
            end_date_dt = now
        else:
            end_date_dt = now - timedelta(days=1)

        start_d = start_date_dt.strftime('%Y-%m-%d')
        end_d = end_date_dt.strftime('%Y-%m-%d')
        # TEST MODE OVERRIDE
        if TEST_MODE:
            self.log_rbt("[TEST MODE] Overriding Scheduling range to YESTERDAY only.", "warning")
            start_d = end_d # Start = End = Yesterday

        url = f"https://members.centralreach.com/#scheduling/list/?convertedStatus=notconverted&startDate={start_d}&endDate={end_d}&codeLabels=66188&pageSize=150"

        for attempt in range(3):
            try:
                if attempt > 0:
                    self.log_rbt(f"[SCHEDULING] Export attempt {attempt + 1}/3...", "warning")

                # Re-login check
                try:
                    if "login" in driver.current_url.lower():
                        self.log_rbt("[SCHEDULING] Session expired. Re-logging in...", "warning")
                        if not self.setup_driver_and_login():
                            self.log_rbt("[SCHEDULING] Fatal Login Failure. Aborting.", "error")
                            return None
                        driver = self.driver
                        wait = WebDriverWait(driver, 30)
                except Exception:
                    pass

                driver.get(url)
                time.sleep(8)

                # Export
                try:
                    export_btn = wait.until(EC.element_to_be_clickable((By.CSS_SELECTOR, "button[title='Export based on current filters']")))
                    driver.execute_script("arguments[0].click();", export_btn)
                    time.sleep(1)
                    csv_opt = driver.find_element(By.XPATH, "//a[contains(text(), 'CSV')]")
                    driver.execute_script("arguments[0].click();", csv_opt)
                except Exception as e:
                    self.log_rbt(f"[SCHEDULING] Export Button Error: {e}", "error")
                    if attempt < 2:
                        self.log_rbt(f"[SCHEDULING] Retrying in {ROW_RETRY_DELAY}s...", "warning")
                        time.sleep(ROW_RETRY_DELAY)
                    continue

                # Wait for CentralReach to generate the export file (25s gives more headroom than the
                # previous 15s, which was causing the export to not appear in Resources on slower runs)
                time.sleep(25)

                # Download from Files — navigate to Resources (no date filter; use text scan instead)
                yesterday = (datetime.now() - timedelta(days=1)).strftime('%m/%d/%Y')
                files_url = "https://members.centralreach.com/#resources/?contactId=4660584&originModule=scheduling"
                driver.get(files_url)

                # Wait for the ag-grid to load before scanning
                try:
                    WebDriverWait(driver, 20).until(
                        EC.presence_of_element_located((By.CSS_SELECTOR, 'div.ag-row[role="row"]'))
                    )
                except Exception:
                    self.log_rbt("[SCHEDULING] Resources page ag-grid did not load in time.", "warning")

                res_id = self._find_scheduling_resource_id(driver, yesterday, max_wait=90)
                if not res_id:
                    self.log_rbt("[SCHEDULING] File not found in Resources. Export may have timed out.", "warning")
                    if attempt < 2:
                        time.sleep(ROW_RETRY_DELAY)
                    continue

                driver.get(f"https://members.centralreach.com/#resources/details/?id={res_id}")
                dl_btn = wait.until(EC.element_to_be_clickable((By.CSS_SELECTOR, "button[data-testid='resource-downloadfile-button']")))
                driver.execute_script("arguments[0].click();", dl_btn)

                s3_link = wait.until(EC.presence_of_element_located((By.XPATH, "//a[contains(@href, 's3.amazonaws.com')]"))).get_attribute("href")

                # Use REQUESTS with Selenium Cookies (avoids fragile browser tab download)
                dl_session = requests.Session()
                for cookie in driver.get_cookies():
                    dl_session.cookies.set(cookie['name'], cookie['value'])

                # 5 retries with exponential back-off; mirrors run_rbt_export() download logic
                retries = Retry(total=5, backoff_factor=1, status_forcelist=[500, 502, 503, 504])
                dl_session.mount('https://', HTTPAdapter(max_retries=retries))

                r = dl_session.get(s3_link, stream=True, timeout=60)
                fname = os.path.join(RBT_DOWNLOADS, f"scheduling_export_{int(time.time())}.csv")
                with open(fname, 'wb') as f:
                    for chunk in r.iter_content(chunk_size=8192):
                        f.write(chunk)

                self.log_rbt(f"[SCHEDULING] Downloaded: {os.path.basename(fname)}", "success")
                return fname

            except Exception as e:
                self.log_rbt(f"[SCHEDULING] Download Error: {e}", "error")
                if any(err in str(e).lower() for err in ["disconnected", "invalid session", "tab crashed", "no such window", "no such session"]):
                    self.log_rbt("[SCHEDULING] Fatal session error. Restarting driver...", "error")
                    try:
                        self.setup_driver_and_login()
                        driver = self.driver
                        wait = WebDriverWait(driver, 30)
                    except Exception:
                        pass
                if attempt < 2:
                    self.log_rbt(f"[SCHEDULING] Retrying in {ROW_RETRY_DELAY}s...", "warning")
                    time.sleep(ROW_RETRY_DELAY)

        self.log_rbt("[SCHEDULING] Export Failed. Skipping Scheduling Audit.", "error")
        return None

    def _find_scheduling_resource_id(self, driver, today_str, max_wait=90):
        """
        Scans the ag-grid Resources table for the correct Scheduling export row
        by matching text content instead of relying on date filters.
        Looks for a row where: name contains 'scheduling', name contains the export
        end date (yesterday) as end date (e.g. 'to MM/DD/YYYY'), and the file type
        icon is fa-file-excel.
        Returns the resource ID string if found, or None.
        """
        self.log_rbt(f"[SCHEDULING] Scanning Resources for Scheduling export ending on {today_str}...", "info")
        start = time.time()
        while time.time() - start < max_wait:
            try:
                rows = driver.find_elements(By.CSS_SELECTOR, 'div.ag-row[role="row"]')
                for row in rows:
                    try:
                        name_cell = row.find_element(By.CSS_SELECTOR, 'div[col-id="name"]')
                        name_text = name_cell.text.strip().lower()

                        if 'scheduling' not in name_text:
                            continue
                        if f"to {today_str.lower()}" not in name_text:
                            continue

                        # Verify it's an Excel file (not a PDF)
                        type_cell = row.find_element(By.CSS_SELECTOR, 'div[col-id="type"]')
                        if 'fa-file-excel' not in type_cell.get_attribute('innerHTML'):
                            continue

                        id_cell = row.find_element(By.CSS_SELECTOR, 'div[col-id="id"]')
                        resource_id = id_cell.text.strip()
                        if resource_id:
                            self.log_rbt(f"[SCHEDULING] ✅ Found export: ID={resource_id}, Name='{name_cell.text.strip()}'", "success")
                            return resource_id
                    except Exception:
                        continue
            except Exception as e:
                self.log_rbt(f"[SCHEDULING] Row scan error: {e}", "warning")

            time.sleep(5)

            # Refresh to pick up newly generated files
            try:
                driver.refresh()
                WebDriverWait(driver, 10).until(
                    EC.presence_of_element_located((By.CSS_SELECTOR, 'div.ag-row[role="row"]'))
                )
            except Exception:
                pass

        self.log_rbt("[SCHEDULING] ❌ Export not found within timeout.", "warning")
        return None

    def process_scheduling_file(self, csv_path, target_locations=None):
        try:
            # Parse with header=0 to use column names
            df_raw = pd.read_csv(csv_path, encoding='utf-8-sig', header=0, on_bad_lines='skip', low_memory=False)

            # ==========================================
            # SCHEDULING EXPORT MAPPING
            # ==========================================
            try:
                def get_col(possible_names):
                    for name in possible_names:
                        if name in df_raw.columns:
                            return df_raw[name]
                    return pd.Series([''] * len(df_raw))

                df = pd.DataFrame()
                
                # Scheduling uses 'Course' or 'Event' as the unique row ID
                df['Id'] = get_col(['Course', 'Event'])
                
                # Dates & Times
                df['DateOfService'] = get_col(['Date'])
                df['TimeWorkedFrom'] = get_col(['StartDateTime'])
                df['TimeWorkedTo'] = get_col(['EndDateTime'])
                
                df['ClientId'] = get_col(['Principal2'])
                df['ProviderId'] = get_col(['Principal1'])
                
                # Procedure Code & Location
                df['ProcedureCode'] = get_col(['CodeName'])
                df['LocationDescription'] = get_col(['LocationName', 'PlaceOfServiceName'])

                # Split Provider Name (Principal1Name)
                prov_name_raw = get_col(['Principal1Name'])
                df['ProviderFirstName'] = prov_name_raw.astype(str).apply(lambda x: str(x).split(' ')[0] if ' ' in str(x) else str(x))
                df['ProviderLastName'] = prov_name_raw.astype(str).apply(lambda x: " ".join(str(x).split(' ')[1:]) if ' ' in str(x) else '')

                # Split Client Name (Principal2Name)
                client_name_raw = get_col(['Principal2Name'])
                df['ClientFirstName'] = client_name_raw.astype(str).apply(lambda x: str(x).split(' ')[0] if ' ' in str(x) else str(x))
                df['ClientLastName'] = client_name_raw.astype(str).apply(lambda x: " ".join(str(x).split(' ')[1:]) if ' ' in str(x) else '')

                # Strip Date and Times into proper format (e.g. 3/10/2026 17:00 -> 05:00 PM)
                df['DateOfService'] = pd.to_datetime(df['DateOfService'], errors='coerce').dt.strftime('%m/%d/%Y')
                df['TimeWorkedFrom'] = pd.to_datetime(df['TimeWorkedFrom'], errors='coerce').dt.strftime('%I:%M %p')
                df['TimeWorkedTo'] = pd.to_datetime(df['TimeWorkedTo'], errors='coerce').dt.strftime('%I:%M %p')

            except Exception as e:
                self.log_rbt(f"[SCHEDULING] CSV Map Error: {e}", "error")
                return

            # Filter by Target Locations if specified
            if target_locations:
                self.log_rbt(f"[SCHEDULING] Target Locations Selected: {', '.join(target_locations)}", "info")
                def get_loc(cid):
                    cid = str(cid).split('.')[0]
                    m = self.mapping.get(cid)
                    if m: return m.get('site', 'Unknown')
                    return "Unknown"
                
                df['Worker_Location'] = df['ClientId'].apply(get_loc)
                pre_loc_filter_count = len(df)
                df = df[df['Worker_Location'].isin(target_locations)]
                loc_filtered_count = pre_loc_filter_count - len(df)

                if loc_filtered_count > 0:
                    self.log_rbt(f"[SCHEDULING] Filtering: Removed {loc_filtered_count} sessions not in the selected target locations. (Workload: {len(df)})", "success")

                if df.empty:
                    self.log_rbt("[SCHEDULING] No sessions matched the selected target locations.", "warning")
                    return
            else:
                self.log_rbt("[SCHEDULING] Target Locations: ALL (No locations filtered)", "info")

            # Note: We are using Index 21 ('ClientId') for the map lookup in scheduling_worker_task,
            # NOT the Billing ID (Index 0 / 'Id').
            self.log_rbt(f"[SCHEDULING] Loaded {len(df)} sessions. Starting workers...", "info")

            # Spawn Workers
            num_workers = 10
            chunk_size = int(np.ceil(len(df) / num_workers))
            chunks = [df.iloc[i:i + chunk_size] for i in range(0, len(df), chunk_size)]

            procs = []
            global progress_counter
            progress_counter = multiprocessing.Value('i', 0)
            total_rows = len(df)

            for i, chunk in enumerate(chunks):
                p = multiprocessing.Process(target=scheduling_worker_task, args=(i+1, chunk, self.mapping, PROVIDER_EMAILS, SITE_MANAGERS, self.scheduling_queue, self.scheduling_queue, DRIVER_PATH, progress_counter, total_rows, ENSORA_USER, ENSORA_PASS))
                p.start()
                procs.append(p)

            # --- WATCHDOG LOOP (Scheduling) ---
            last_val = -1
            stagnant_since = time.time()
            last_heartbeat = 0 # Force immediate first heartbeat
            stuck_count = 0

            while any(p.is_alive() for p in procs):
                curr_val = progress_counter.value
                now = time.time()

                if curr_val > last_val:
                    stagnant_since = now

                if (now - last_heartbeat) >= 60:
                    last_heartbeat = now
                    cpu = psutil.cpu_percent()
                    ram = psutil.virtual_memory().percent

                    if curr_val == last_val:
                        stuck_count += 1
                        self.log_rbt(f"💓 HEARTBEAT [Scheduling]: CPU: {cpu}% | RAM: {ram}% | Progress: {curr_val}/{total_rows} | Stuck: {stuck_count}/3 mins", "warning")

                        if stuck_count >= 3:
                            self.log_rbt(f"⚠️ CRITICAL STALL: Scheduling stuck at {curr_val}/{total_rows} for 3 minutes! Terminating workers...", "error")
                            for p in procs:
                                if p.is_alive(): p.terminate()
                            cleanup_browsers()
                            break
                    else:
                        stuck_count = 0
                        self.log_rbt(f"💓 HEARTBEAT [Scheduling]: CPU: {cpu}% | RAM: {ram}% | Progress: {curr_val}/{total_rows}", "info")

                    last_val = curr_val

                elif (now - stagnant_since) > 600:
                    self.log_rbt(f"⚠️ STALL: No movement at {curr_val}/{total_rows} for 10 minutes. Terminating...", "error")
                    for p in procs:
                        if p.is_alive(): p.terminate()
                    cleanup_browsers()
                    break

                time.sleep(10)

        except Exception as e:
            self.log_rbt(f"[SCHEDULING] Process Error: {e}", "error")

if multiprocessing.current_process().name == 'MainProcess':
    controller = UnifiedAuditController()
else:
    controller = None

def smart_scheduler():
    last_run_file = os.path.join(BASE_FOLDER, "scheduler_last_run.json")

    global_log(Fore.CYAN + f">>> [SCHEDULER] Active. Waiting for schedule.")

    while True:
        try:
            from zoneinfo import ZoneInfo
            now = datetime.now(ZoneInfo('America/New_York'))
        except ImportError:
            now = datetime.now()
        
        current_m = now.hour * 60 + now.minute
        target_time_minutes = 22 * 60 + 30

        # Define Logical Audit Date
        # If it is 22:30 or later, the audit belongs to "today".
        # If it is before 22:30, the audit belongs to "yesterday" (because yesterday's 22:30 triggered it).
        if current_m >= target_time_minutes:
            logical_date = now.strftime("%Y-%m-%d")
            # Calculate time until tomorrow's 22:30
            target_dt = now.replace(hour=22, minute=30, second=0, microsecond=0) + timedelta(days=1)
        else:
            logical_date = (now - timedelta(days=1)).strftime("%Y-%m-%d")
            # Calculate time until today's 22:30
            target_dt = now.replace(hour=22, minute=30, second=0, microsecond=0)

        controller.audit_date = logical_date # Pass to controller for saving files

        last_success_date = None
        if os.path.exists(last_run_file):
            try:
                with open(last_run_file, 'r') as f:
                    data = json.load(f)
                    last_success_date = data.get('last_success_date')
            except: pass

        if last_success_date != logical_date:
            global_log(Fore.GREEN + f">>> [SCHEDULER] Missed or pending run for {logical_date} detected. Triggering IMMEDIATE audit...")
            
            # Start the run
            threading.Thread(target=controller.start_full_concurrent_audit, kwargs={'is_scheduled': True}).start()
            
            # Wait for it to complete by checking is_auditing
            time.sleep(15) # Give it time to lock
            while controller.is_auditing:
                time.sleep(30)
            
            # Save success state
            try:
                with open(last_run_file, 'w') as f:
                    json.dump({'last_success_date': logical_date, 'last_run_time': datetime.now().strftime("%H:%M:%S")}, f)
            except: pass
            
            # --- AUTO-RESTART LOGIC ---
            # Check restart lock to prevent infinite looping
            restart_lock_file = os.path.join(BASE_FOLDER, "restart_lock.json")
            skip_restart = False
            if os.path.exists(restart_lock_file):
                try:
                    with open(restart_lock_file, 'r') as f:
                        lock_data = json.load(f)
                        last_restart_ts = lock_data.get('timestamp', 0)
                        if time.time() - last_restart_ts < 300: # 5 minutes
                            skip_restart = True
                except: pass

            if skip_restart:
                global_log(Fore.RED + ">>> [SCHEDULER] Safety Lock: A restart was attempted less than 5 minutes ago. Aborting auto-restart to prevent infinite loop.", "error")
            else:
                # Save new restart timestamp
                try:
                    with open(restart_lock_file, 'w') as f:
                        json.dump({'timestamp': time.time()}, f)
                except: pass

                global_log(Fore.MAGENTA + f">>> [SCHEDULER] Audit for {logical_date} completed. Restarting application for fresh session...")
                time.sleep(2)

                global_log(Fore.YELLOW + ">>> Terminating active Cloudflare tunnels...")
                if os.name == 'nt':
                    os.system("taskkill /F /IM cloudflared.exe >nul 2>&1")
                    if os.path.exists("update.bat"):
                        global_log(Fore.YELLOW + ">>> Fetching latest script from source...")
                        os.system("update.bat")
                else:
                    os.system("pkill -f cloudflared")
                    if os.path.exists("update.sh"):
                        global_log(Fore.YELLOW + ">>> Fetching latest script from source...")
                        os.system("bash update.sh")

                time.sleep(5)

                if os.name == 'nt':
                    import ctypes
                    import subprocess

                    # Calculate the NEXT logical date for the new window title
                    target_dt_next = now.replace(hour=22, minute=30, second=0, microsecond=0)
                    if current_m >= target_time_minutes:
                        target_dt_next += timedelta(days=1)

                    next_logical_date = target_dt_next.strftime("%Y-%m-%d")
                    new_title = f"Audit Bot Server [{next_logical_date}]"

                    # Launch new window using cmd /k so it doesn't instantly close on a crash
                    global_log(Fore.GREEN + ">>> Launching new terminal window and shutting down current session...")
                    cmd = f'start "{new_title}" cmd /k python "{sys.argv[0]}"'
                    subprocess.Popen(cmd, shell=True)

                    # Wait a moment for it to spawn, then kill this process and window
                    time.sleep(2)

                    # This explicitly kills the current console window host
                    os._exit(0)
                else:
                    # Linux rollover
                    os.execl(sys.executable, sys.executable, *sys.argv)
        else:
            # Audit has already run for this logical date. Calculate sleep until next target.
            sleep_seconds = (target_dt - now).total_seconds()
            hours_left = int(sleep_seconds // 3600)
            mins_left = int((sleep_seconds % 3600) // 60)
            global_log(Fore.CYAN + f">>> [SCHEDULER] Audit for {logical_date} already completed. Sleeping for {hours_left}h {mins_left}m until {target_dt.strftime('%m/%d %I:%M %p')}.")

            # Sleep in chunks to allow graceful interruption
            chunk_size = 600 # 10 minutes
            while sleep_seconds > 0:
                time.sleep(min(chunk_size, sleep_seconds))
                sleep_seconds -= chunk_size
                if sleep_seconds > 0:
                    hl = int(sleep_seconds // 3600)
                    ml = int((sleep_seconds % 3600) // 60)
                    global_log(Fore.CYAN + f">>> [SCHEDULER] Time until next audit: {hl}h {ml}m...")

def start_tunnel_and_notify():
    """
    Launches the Permanent Cloudflare Tunnel (audit-bot) and notifies Chat.
    """
    global notified_chat
    notified_chat = False

    def run_tunnel():
        global notified_chat
        while True:
            try:
                global_log(Fore.MAGENTA + ">>> STARTING PERMANENT CLOUDFLARE TUNNEL...")

                # Point to the local config.yml we created
                cf_bin = "cloudflared" if os.name != 'nt' else r".\cloudflared.exe"
                cmd = f"{cf_bin} tunnel --config .\\config.yml run audit-bot"

                process = subprocess.Popen(
                    cmd,
                    shell=True,
                    stdout=subprocess.PIPE,
                    stderr=subprocess.STDOUT,
                    text=True,
                    bufsize=1
                )

                # Wait a moment for it to initialize
                time.sleep(3)

                public_url = "https://audit.ontargetnotes.com"
                secure_url = f"{public_url}?key={ACCESS_KEY}"

                global_log(Fore.MAGENTA + f">>> 🟢 PERMANENT TUNNEL ACTIVE: {public_url}")

                if GOOGLE_CHAT_WEBHOOK and not notified_chat:
                    payload = {
                        "cardsV2": [{
                            "card": {
                                "header": {
                                    "title": "🚀 Audit Server Online",
                                    "subtitle": "Permanent Secure Access",
                                    "imageUrl": "https://www.cloudflare.com/img/logo-cloudflare-dark.svg",
                                    "imageType": "CIRCLE"
                                },
                                "sections": [
                                    {
                                        "widgets": [
                                            {"decoratedText": {"topLabel": "Public URL", "text": public_url, "startIcon": {"knownIcon": "BOOKMARK"}, "wrapText": True}},
                                            {"decoratedText": {"topLabel": "Access Key", "text": ACCESS_KEY, "startIcon": {"knownIcon": "VPN_KEY"}}},
                                            {"buttonList": {"buttons": [{"text": "OPEN DASHBOARD", "onClick": {"openLink": {"url": secure_url}}}]}}
                                        ]
                                    }
                                ]
                            }
                        }]
                    }
                    try: 
                        requests.post(GOOGLE_CHAT_WEBHOOK, json=payload, headers={'Content-Type': 'application/json'}, verify=False, timeout=10)
                        notified_chat = True
                    except: pass

                # Keep reading output to prevent buffer blocking
                for line in process.stdout:
                    if "ERR" in line:
                        # Filter out noisy "window closed" / "stream canceled" errors
                        skip_keywords = ["canceled by remote", "context canceled", "no recent network activity", "timeout"]
                        if not any(k in line.lower() for k in skip_keywords):
                            global_log(Fore.RED + f"[Tunnel] {line.strip()}", "error")

                process.wait()
                global_log(Fore.RED + ">>> Tunnel Process Exited! Restarting in 5s...", "error")

            except Exception as e:
                global_log(Fore.RED + f"TUNNEL ERROR: {e}", "error")

            time.sleep(5)

    threading.Thread(target=run_tunnel, daemon=True).start()

if __name__ == "__main__":
    multiprocessing.freeze_support()
    load_system_data() # Generate Keys & Load Users
    global_log(Fore.CYAN + "="*50)
    global_log(Fore.CYAN + "      OTA AUDIT COMMAND CENTER INITIALIZING")
    global_log(Fore.CYAN + "="*50)

    # Pre-install Driver using Google's Official JSON
    global_log(Fore.YELLOW + ">>> Validating Chromedriver against official Google JSON...")

    # Kill any lingering Chrome instances so the executable isn't locked
    kill_orphan_chrome()

    try:
        DRIVER_PATH = os.path.join(SCRIPT_DIR, "chromedriver.exe")
        new_driver_path = download_matching_chromedriver(SCRIPT_DIR)

        if new_driver_path:
            DRIVER_PATH = new_driver_path

            # Create the backup copy just like your original script did
            backup_path = os.path.join(SCRIPT_DIR, "chromedriver_backup.exe")
            try:
                shutil.copy2(new_driver_path, backup_path)
                global_log(Fore.GREEN + f">>> Backup driver created at {backup_path}")
            except Exception as backup_e:
                global_log(Fore.YELLOW + f">>> Could not create backup driver: {backup_e}")

            global_log(Fore.GREEN + f">>> Driver Ready: {DRIVER_PATH}")
        else:
            # Fallback to existing driver if download failed
            if os.path.exists(DRIVER_PATH):
                global_log(Fore.YELLOW + f">>> Using existing driver at {DRIVER_PATH}")
            else:
                global_log(Fore.RED + ">>> No ChromeDriver found! Application may fail to start.", "error")

    except Exception as e:
        global_log(Fore.RED + f">>> Custom Driver Update Failed: {e}. Using existing fallback.", "error")

    # (DB Init Removed)

    # Start Scheduler
    threading.Thread(target=smart_scheduler, daemon=True).start()

    # Start Browser Watchdog
    threading.Thread(target=browser_watchdog, daemon=True).start()

    # Start Tunnel
    start_tunnel_and_notify()

    # V1 Feature: Explicit "Start" Argument Handling
    if "--test" in sys.argv:
        TEST_MODE = True
        global_log(Fore.YELLOW + ">>> [TEST MODE] ENABLED. Notifications disabled. Reports redirected to " + TEST_EMAIL)

    if "--auto" in sys.argv:
        global_log(Fore.GREEN + ">>> [AUTO-START] Triggering immediate audit sequence...")
        threading.Thread(target=controller.start_full_concurrent_audit).start()

    from waitress import serve
    global_log(Fore.GREEN + f">>> PRODUCTION SERVER ONLINE")
    global_log(Fore.GREEN + f">>> LOCAL ACCESS: http://localhost:8000")
    serve(app, host='0.0.0.0', port=8000, threads=12)
