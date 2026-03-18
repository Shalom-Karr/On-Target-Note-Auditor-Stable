import subprocess
import time
import sys
import os
import requests
import shutil
import sqlite3
from datetime import datetime, timedelta
import urllib3
import pytz

EST = pytz.timezone("America/New_York")

# Silence SSL Warnings
urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)

# === CONFIG ===
MAIN_SCRIPT = "audit_all_cpt_codes.py"
DB_FILE = os.path.join("Unified_Audit_Data", "audit_history.db")
BACKUP_DIR = os.path.join("Unified_Audit_Data", "backups")
PUBLIC_URL = "https://audit.ontargetnotes.com"
LOCAL_URL = "http://localhost:8000"
TARGET_TIME_MINUTES = 22 * 60 + 30  # 10:30 PM

def log(msg, color="white", level="INFO"):
    colors = {
        "red": "\033[91m", 
        "green": "\033[92m", 
        "yellow": "\033[93m", 
        "cyan": "\033[96m", 
        "magenta": "\033[95m",
        "white": "\033[0m"
    }
    c = colors.get(color, colors["white"])
    timestamp = datetime.now(EST).strftime('%Y-%m-%d %H:%M:%S')
    print(f"{c}[{timestamp}] [{level:<5}] {msg}\033[0m")

def check_and_install_dependencies():
    """Checks for required packages and installs them if missing."""
    required_packages = [
        ("pandas", "pandas"),
        ("numpy", "numpy"),
        ("flask", "flask"),
        ("selenium", "selenium"),
        ("bs4", "beautifulsoup4"),
        ("requests", "requests"),
        ("colorama", "colorama"),
        ("waitress", "waitress"),
        ("xlsxwriter", "XlsxWriter"),
        ("openpyxl", "openpyxl"),
        ("google.oauth2", "google-auth"),
        ("googleapiclient", "google-api-python-client"),
        ("google_auth_httplib2", "google-auth-httplib2"),
        ("webdriver_manager", "webdriver-manager"),
        ("psutil", "psutil"),
        ("dotenv", "python-dotenv"),
        ("pytz", "pytz")
    ]
    
    log("Running dependency check...", "cyan")
    needs_install = []
    
    for import_name, package_name in required_packages:
        try:
            __import__(import_name)
        except ImportError:
            log(f"Missing library found: {package_name}", "yellow", "WARN")
            needs_install.append(package_name)
            
    if needs_install:
        log(f"Installing {len(needs_install)} missing packages...", "yellow")
        try:
            subprocess.check_call([sys.executable, "-m", "pip", "install", "--upgrade", "pip"])
            for pkg in needs_install:
                log(f"Installing {pkg}...", "cyan")
                subprocess.check_call([sys.executable, "-m", "pip", "install", pkg])
            log("All dependencies installed successfully!", "green")
        except Exception as e:
            log(f"CRITICAL: Failed to install dependencies: {e}", "red", "ERROR")
    else:
        log("System check passed: All dependencies present.", "green")

def backup_database():
    if not os.path.exists(DB_FILE): 
        return

    if not os.path.exists(BACKUP_DIR): 
        os.makedirs(BACKUP_DIR)

    timestamp = datetime.now(EST).strftime("%Y-%m-%d")
    backup_path = os.path.join(BACKUP_DIR, f"audit_history_{timestamp}.db")
    
    if not os.path.exists(backup_path):
        try:
            shutil.copy2(DB_FILE, backup_path)
            log(f"Database successfully backed up to: {backup_path}", "green")
        except Exception as e:
            log(f"Database backup failed: {e}", "red", "ERROR")

def get_bot_status():
    """Queries the local API to see if the bot is busy and when it last ran."""
    try:
        res = requests.get(f"{LOCAL_URL}/api/get_status", timeout=5)
        if res.status_code == 200:
            return res.json()
    except:
        return None
    return None

def get_logical_date():
    """Returns today's date if past 10:30 PM, otherwise yesterday's.
    This determines which 'audit night' we're in."""
    now = datetime.now(EST)
    current_m = now.hour * 60 + now.minute
    if current_m >= TARGET_TIME_MINUTES:
        return now.strftime("%Y-%m-%d")
    else:
        return (now - timedelta(days=1)).strftime("%Y-%m-%d")

def get_time_until_target():
    """Returns a human-readable string of time remaining until 10:30 PM tonight."""
    now = datetime.now(EST)
    target = now.replace(hour=22, minute=30, second=0, microsecond=0)
    if target < now:
        target += timedelta(days=1)
    diff = target - now
    hours = int(diff.total_seconds() // 3600)
    minutes = int((diff.total_seconds() % 3600) // 60)
    target_str = target.strftime("%m/%d %I:%M %p")
    return f"{hours}h {minutes}m until {target_str}"

def check_audit_exists(logical_date):
    """Checks audit_history.db for any audit sessions recorded on the given date.
    This is the source of truth — if rows exist, the audit actually completed."""
    try:
        conn = sqlite3.connect(DB_FILE)
        c = conn.cursor()
        c.execute("""
            SELECT COUNT(*) FROM audit_sessions
            WHERE date(Audit_Timestamp, 'unixepoch', 'localtime') = ?
        """, (logical_date,))
        count = c.fetchone()[0]
        conn.close()
        return count > 0
    except Exception:
        return False

def start_main_bot(auto_run=False):
    """Launches the main script in a separate command window with a dynamic title."""
    logical_date = get_logical_date()
    window_title = f"Audit Bot Server [{logical_date}]"
    cmd = f'start "{window_title}" cmd /k python "{MAIN_SCRIPT}"'
    if auto_run:
        cmd += " --auto"

    log(f"EXECUTION: Launching bot -> {cmd}", "magenta", "EXEC")
    try:
        subprocess.Popen(cmd, shell=True)
        return True
    except Exception as e:
        log(f"Failed to start bot: {e}", "red", "ERROR")
        return False

def kill_duplicate_watchdogs():
    """Ensures only one watchdog is running by killing others."""
    import psutil
    current_pid = os.getpid()
    for proc in psutil.process_iter(['pid', 'name', 'cmdline']):
        try:
            if 'python' in str(proc.info['name']).lower() and 'audit_watchdog.py' in str(proc.info['cmdline']):
                if proc.info['pid'] != current_pid:
                    log(f"Closing duplicate watchdog (PID: {proc.info['pid']})...", "yellow")
                    proc.terminate()
        except: pass

def run_scheduler():
    last_status_log = 0
    last_auto_trigger_date = None
    last_scheduler_log_date = None
    WINDOW_TITLE_PREFIX = "Audit Bot Server"
    
    log(f"WATCHDOG STARTED. Monitoring Target: {PUBLIC_URL}", "green")
    log(f"Timezone: America/New_York (EST/EDT)", "cyan")
    log(f"Main Script={MAIN_SCRIPT}", "cyan")

    # Initial boot of the main bot
    if not get_bot_status():
        log("No active bot detected on startup. Initializing server...", "yellow")
        start_main_bot(auto_run=False)
        time.sleep(20)

    while True:
        # --- PHASE 1: TARGETED HEALTH CHECK ---
        is_530_error = False
        is_alive = False
        is_bot_busy = False
        
        try:
            # Check local API first (most reliable source of truth)
            status_data = get_bot_status()
            if status_data:
                is_alive = True
            else:
                # Local API is down. Check public URL to see if it's a Cloudflare error or server crash
                try:
                    res = requests.get(f"{PUBLIC_URL}/api/system-status", timeout=15, verify=False)
                    if res.status_code == 530:
                        is_530_error = True
                        is_alive = False
                    elif res.status_code == 200:
                        # Server is up according to CF, but local check failed? Unusual, but treat as alive
                        is_alive = True
                except:
                    is_alive = False
        except Exception as e:
            is_alive = False

        # --- PHASE 2: HEARTBEAT & BACKUP ---
        if is_alive:
            # Fetch status for heartbeat info
            status_data = get_bot_status()
            if status_data:
                is_bot_busy = status_data.get("is_auditing", False)
                api_last_run = status_data.get("last_run_date", "Pending")
                api_last_completion = status_data.get("last_completion_date", "Never")
                
                if time.time() - last_status_log > 300: # Every 5 minutes
                    busy_str = "AUDITING" if is_bot_busy else "IDLE"
                    log(f"HEARTBEAT: Server is ONLINE | Bot State: {busy_str} | Last Run: {api_last_run} | Last Completion: {api_last_completion}", "green")
                    last_status_log = time.time()
                    backup_database()
            else:
                # This should be caught by Phase 1, but for safety:
                is_alive = False

        # --- PHASE 3: RECOVERY ---
        if not is_alive or is_530_error:
            if is_530_error:
                log("CRITICAL: Cloudflare Error 530 detected. Tunnel is offline. Triggering Recovery...", "red", "ALERT")
            else:
                log("CRITICAL: Server Process is OFFLINE or UNRESPONSIVE. Triggering Restart...", "red", "ALERT")
            
            # Kill current bot window
            os.system(f'taskkill /f /fi "WINDOWTITLE eq {WINDOW_TITLE_PREFIX}*" >nul 2>&1')
            time.sleep(2)
            
            # Start new one
            start_main_bot(auto_run=False)
            
            log("Bot restarted. Waiting 180s for stabilization...", "magenta")
            time.sleep(180)
            continue

        # --- PHASE 4: SCHEDULED AUTO-RUN ---
        if is_alive and not is_bot_busy:
            logical_date = get_logical_date()
            now_dt = datetime.now(EST)
            current_m = now_dt.hour * 60 + now_dt.minute

            if current_m >= TARGET_TIME_MINUTES:
                # We're past 10:30 PM — check if audit data exists for tonight
                if last_auto_trigger_date != logical_date:
                    has_data = check_audit_exists(logical_date)
                    if not has_data:
                        log(f"[SCHEDULER] No audit data found for {logical_date}. Triggering auto-run...", "cyan", "SCHED")
                        start_main_bot(auto_run=True)
                        last_auto_trigger_date = logical_date
                        time.sleep(300)  # Wait 5 min before next cycle
                        continue
                    else:
                        log(f"[SCHEDULER] Audit data exists for {logical_date}. No action needed.", "green", "SCHED")
                        last_auto_trigger_date = logical_date
            else:
                # Before 10:30 PM — check if PREVIOUS logical date's audit completed and log sleep status
                if last_scheduler_log_date != logical_date:
                    has_data = check_audit_exists(logical_date)
                    time_remaining = get_time_until_target()
                    if has_data:
                        log(f"[SCHEDULER] Audit for {logical_date} already completed. Sleeping for {time_remaining}.", "green", "SCHED")
                    else:
                        log(f"[SCHEDULER] No audit data for {logical_date} yet. Will check after 10:30 PM ({time_remaining}).", "yellow", "SCHED")
                    last_scheduler_log_date = logical_date

        # Standard wait interval
        time.sleep(60)

if __name__ == "__main__":
    try:
        check_and_install_dependencies()
        kill_duplicate_watchdogs() # Ensure clean start
        run_scheduler()
    except KeyboardInterrupt:
        log("Watchdog manually stopped.", "red", "EXIT")
    except Exception as e:
        log(f"Fatal Crash: {e}", "red", "CRITICAL")
        input("Press Enter to close...")
