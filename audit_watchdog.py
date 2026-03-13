import subprocess
import time
import sys
import os
import requests
import shutil
from datetime import datetime
import urllib3

# Silence SSL Warnings
urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)

# === CONFIG ===
MAIN_SCRIPT = "audit_all_cpt_codes.py"
DB_FILE = os.path.join("Unified_Audit_Data", "audit_history.db")
BACKUP_DIR = os.path.join("Unified_Audit_Data", "backups")
TARGET_TIME = "00:05"
END_WINDOW = "09:00"
PUBLIC_URL = "https://audit.ontargetnotes.com"
# Localhost fallback usually better for internal status checks to avoid internet latency
LOCAL_URL = "http://localhost:8000" 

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
    timestamp = datetime.now().strftime('%Y-%m-%d %H:%M:%S')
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
        ("psutil", "psutil")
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
        log(f"Database backup skipped: Source file not found at {DB_FILE}", "yellow", "WARN")
        return

    if not os.path.exists(BACKUP_DIR): 
        os.makedirs(BACKUP_DIR)
        log(f"Created backup directory at {BACKUP_DIR}", "cyan")

    timestamp = datetime.now().strftime("%Y-%m-%d")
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
        # Check local API for detailed status (faster/reliable than public URL)
        res = requests.get(f"{LOCAL_URL}/api/get_status", timeout=3)
        if res.status_code == 200:
            return res.json()
        else:
            log(f"Local Status Check returned {res.status_code}", "yellow", "WARN")
    except requests.exceptions.ConnectionError:
        # This is common if the server is down
        return None
    except Exception as e:
        log(f"Error checking local status: {e}", "yellow", "WARN")
        return None
    return None

def get_logical_date():
    now = datetime.now()
    current_m = now.hour * 60 + now.minute
    target_time_minutes = 22 * 60 + 30
    if current_m >= target_time_minutes:
        from datetime import timedelta
        return now.strftime("%Y-%m-%d")
    else:
        from datetime import timedelta
        return (now - timedelta(days=1)).strftime("%Y-%m-%d")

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
            # Check if it's a python process and our script is in the command line
            if 'python' in str(proc.info['name']).lower() and 'audit_watchdog.py' in str(proc.info['cmdline']):
                if proc.info['pid'] != current_pid:
                    log(f"Closing duplicate watchdog (PID: {proc.info['pid']})...", "yellow")
                    proc.terminate()
        except: pass

def run_scheduler():
    last_success_date = None
    last_status_log = 0
    consecutive_530_errors = 0 # Specifically track 530s
    WINDOW_TITLE = "Audit Bot Server"
    
    log(f"WATCHDOG STARTED. Monitoring Target: {PUBLIC_URL}", "green")
    log(f"Configuration: Window={TARGET_TIME}-{END_WINDOW} | Main Script={MAIN_SCRIPT}", "cyan")

    # Sync initial state from API if available
    status = get_bot_status()
    if status and status.get("last_run_date"):
        last_success_date = status.get("last_run_date")
        log(f"Restored state: Last successful run was {last_success_date}", "cyan")

    while True:
        now = datetime.now()
        current_t = now.strftime("%H:%M")
        today_str = now.strftime("%Y-%m-%d")
        
        # --- PHASE 1: TARGETED HEALTH CHECK ---
        is_530_error = False
        is_alive = True # Default to true (ignore other errors)
        
        try:
            # 1. Ping the Public URL
            res = requests.get(f"{PUBLIC_URL}/api/system-status", timeout=30, verify=False)
            
            if res.status_code == 530:
                is_530_error = True
                is_alive = False
            elif res.status_code == 200 and "online" in res.text.lower():
                is_530_error = False
                is_alive = True
            else:
                # Log other errors but treat as 'alive' (ignore them)
                if res.status_code != 200:
                    log(f"Ignoring non-critical error code: {res.status_code}", "white")
                is_alive = True
                is_530_error = False

        except Exception as e:
            # Timeout, connection error, etc. - ignore these
            is_alive = True
            is_530_error = False

        # --- PHASE 2: HEARTBEAT & BACKUP ---
        if is_alive:
            consecutive_530_errors = 0
            
            # Fetch status locally for heartbeat info
            status_data = get_bot_status()
            is_bot_busy = status_data.get("is_auditing", False) if status_data else False
            api_last_run = status_data.get("last_run_date") if status_data else "Unknown"
            
            if time.time() - last_status_log > 300: # Every 5 minutes
                busy_str = "AUDITING" if is_bot_busy else "IDLE"
                log(f"HEARTBEAT: Server is ONLINE | Bot State: {busy_str} | Last Run: {api_last_run}", "green")
                last_status_log = time.time()
                backup_database()
            
            if api_last_run == today_str:
                last_success_date = today_str

        # --- PHASE 3: SELF-HEALING (Immediate on 530) ---
        if is_530_error:
            log("CRITICAL: Cloudflare Error 530 detected. Tunnel is offline. Triggering Recovery...", "red", "ALERT")
            
            # Kill current bot window
            os.system(f'taskkill /f /fi "WINDOWTITLE eq {WINDOW_TITLE}*" >nul 2>&1')
            time.sleep(2)
            
            # Start new one
            start_main_bot(auto_run=False)
            
            log("Bot restarted. Waiting 180s for stabilization...", "magenta")
            time.sleep(180)
            continue

        # --- PHASE 4: AUTOMATION TRIGGERS ---
        # Only check automation if we aren't in a 530 error state
        if not is_530_error:
            is_in_window = TARGET_TIME <= current_t < END_WINDOW
            if is_in_window and last_success_date != today_str:
                status_data = get_bot_status()
                if status_data and status_data.get("is_auditing"):
                    log("Trigger skipped: Bot is already busy.", "cyan")
                else:
                    log(f"TRIGGER: Automated Run Initiated for {today_str}", "green", "ACTION")
                    try:
                        requests.post(f"{LOCAL_URL}/api/start_cr", timeout=5)
                        last_success_date = today_str
                        time.sleep(70) 
                    except:
                        log("Trigger failed. Server might be restarting.", "red", "ERROR")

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
