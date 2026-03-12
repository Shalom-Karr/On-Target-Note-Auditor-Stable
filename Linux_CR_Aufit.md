To run this on Linux with `headless=False` (meaning the browser actually launches visually) and use `webdriver_manager` to handle the driver automatically, you need to make specific changes to the **Imports**, the **Driver Initialization**, and your **Linux Environment**.

### **Prerequisites for Linux**

If you are running this on a **Linux Server** (no monitor/GUI), `headless=False` will **crash** unless you use a virtual display.

1.  **Install System Dependencies:**
    ```bash
    # Install Google Chrome
    wget https://dl.google.com/linux/direct/google-chrome-stable_current_amd64.deb
    sudo apt install ./google-chrome-stable_current_amd64.deb

    # Install Python Libraries
    pip install webdriver-manager pyvirtualdisplay
    ```

2.  **Install Virtual Display (If on a Server/VPS):**
    ```bash
    sudo apt-get install xvfb
    ```

---

### **The Updated `app.py` for Linux**

Here are the specific changes made in this version:
1.  **`webdriver_manager`:** Automatically downloads the correct `chromedriver` for the Linux version of Chrome installed.
2.  **`pyvirtualdisplay`:** Added to `worker_task`. This creates an invisible "virtual monitor" so Chrome can launch in "Headless=False" mode without crashing the server.
3.  **Linux Flags:** Added `--no-sandbox` and `--disable-dev-shm-usage` which are required for Chrome to run smoothly on Linux.

```python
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
import urllib3
import base64
from datetime import datetime, timedelta
from flask import Flask, render_template, request, jsonify, Response, send_from_directory

# HTML PARSING
from bs4 import BeautifulSoup

# SELENIUM
from selenium import webdriver
from selenium.webdriver.common.by import By
from selenium.webdriver.common.keys import Keys
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC
from selenium.webdriver.chrome.service import Service
from selenium.common.exceptions import TimeoutException, WebDriverException
from colorama import init, Fore, Style

# WEBDRIVER MANAGER (NEW)
from webdriver_manager.chrome import ChromeDriverManager

# VIRTUAL DISPLAY (FOR LINUX HEADLESS=FALSE)
try:
    from pyvirtualdisplay import Display
    LINUX_DISPLAY = True
except ImportError:
    LINUX_DISPLAY = False

# Silence SSL Warnings
urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)
os.environ['CURL_CA_BUNDLE'] = '' 
os.environ['PYTHONHTTPSVERIFY'] = '0'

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
    print(Fore.RED + "WARNING: Google Libraries not found.")

init(autoreset=True)

# ==========================================
# CONFIGURATION
# ==========================================
SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
BASE_FOLDER = os.path.join(SCRIPT_DIR, "SOAP Note Checker")
DOWNLOAD_DIR = os.path.join(BASE_FOLDER, "raw_downloads")
SCREENSHOT_DIR = os.path.join(BASE_FOLDER, "error_screenshots")
MAP_FILE = os.path.join(BASE_FOLDER, "catalyst_map.json")

# CREDENTIALS
CR_USER = "nate.karr@ontargetaba.com" 
CR_PASS = "^7R&p$M9!wZ#3f@Bq5*#)&*$Hy(6[eG"
CATALYST_USER = "OTABA.NateKarr"
CATALYST_PASS = "Shalom3364!"

# EMAIL
SMTP_SERVER = "smtp.gmail.com"
SMTP_PORT = 587
EMAIL_SENDER = "nate.karr@ontargetaba.com" 
EMAIL_PASSWORD = "shgupghxdbonzwcn" 
REPORT_RECEIVERS = ["office@ontargetaba.com", "nate.karr@ontargetaba.com"]

# GOOGLE / AI
SERVICE_ACCOUNT_FILE = os.path.join(SCRIPT_DIR, 'service_account.json')
DRIVE_FOLDER_ID = '1h-kHe8cTWN9CLBqGfuSvMaOU33upRTGO'
GOOGLE_CHAT_WEBHOOK = "https://chat.googleapis.com/v1/spaces/AAQABcEH6qE/messages?key=AIzaSyDdI0hCZtE6vySjMm-WEfRq3CPzqKqqsHI&token=Gb-OTNPhHXbe89Iaa7b2ytp6Z_pUTSSZhxvoFvayl2g"
AI_API_KEY = "AQ.Ab8RN6KnJ4yuhdY9W1ru8Px1yAzEzVsifiN2-nYBYjffhqUqFg" 
GCP_PROJECT_ID = 'vivid-poet-484119-r3'
MODEL_ID = 'gemini-3-flash-preview'

app = Flask(__name__)

# ==========================================
# GLOBAL HELPERS
# ==========================================
def upload_to_drive_global(filepath, mime_type=None):
    if not GOOGLE_LIBS_AVAILABLE or not os.path.exists(SERVICE_ACCOUNT_FILE):
        return "Drive Unavailable"
    try:
        SCOPES = ['https://www.googleapis.com/auth/drive']
        creds = service_account.Credentials.from_service_account_file(SERVICE_ACCOUNT_FILE, scopes=SCOPES)
        creds = creds.with_subject(CR_USER)
        http_base = httplib2.Http(disable_ssl_certificate_validation=True)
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
    except Exception as e:
        return f"Upload Failed: {str(e)}"

def send_chat_card(webhook_url, issue_type, client_name, dos, cpt, billing_id, drive_link, risk_level=0, risk_reason=""):
    if not webhook_url: return
    cr_link = f"https://members.centralreach.com/#billingmanager/billing/?billingEntryId={billing_id}"
    
    icon_url = "https://fonts.gstatic.com/s/i/short-term/release/googlegss/warning/default/24px.svg"
    if risk_level >= 5:
        icon_url = "https://fonts.gstatic.com/s/i/short-term/release/googlegss/error/default/24px.svg"

    payload = {
        "cardsV2": [{
            "cardId": f"audit_error_{billing_id}",
            "card": {
                "header": {
                    "title": f"🚨 {issue_type}",
                    "subtitle": f"Client: {client_name}",
                    "imageUrl": icon_url,
                    "imageType": "CIRCLE"
                },
                "sections": [
                    {
                        "header": "Session Details",
                        "widgets": [
                            {"decoratedText": {"topLabel": "Date", "text": str(dos), "startIcon": {"knownIcon": "CLOCK"}}},
                            {"decoratedText": {"topLabel": "Billing", "text": f"CPT: {cpt} | ID: {billing_id}", "startIcon": {"knownIcon": "DESCRIPTION"}}}
                        ]
                    },
                    {
                        "header": "AI Risk Analysis",
                        "widgets": [{"decoratedText": {"topLabel": f"Risk Level: {risk_level}", "text": risk_reason, "startIcon": {"knownIcon": "TICKET"}, "wrapText": True}}]
                    },
                    {
                        "widgets": [
                            {
                                "buttonList": {
                                    "buttons": [
                                        {"text": "VIEW SCREENSHOT", "onClick": {"openLink": {"url": drive_link}}},
                                        {"text": "OPEN CR SESSION", "onClick": {"openLink": {"url": cr_link}}}
                                    ]
                                }
                            }
                        ]
                    }
                ]
            }
        }]
    }
    try: requests.post(webhook_url, json=payload, headers={'Content-Type': 'application/json'})
    except: pass

def analyze_ai_helper(data):
    if not AI_API_KEY: return {"risk_score": 0, "reason": "AI Disabled", "Educational": False}
    
    clean_data = {k: v for k, v in data.items() if k.startswith("CAT_") and k != "CAT_Skill_Data"}
    if "CAT_Signature" in clean_data and str(clean_data["CAT_Signature"]).startswith("data:"):
        clean_data["CAT_Signature"] = "SIGNED_IMAGE_PRESENT"
        
    cpt = str(data.get('ProcedureCode', 'Unknown'))
    duration = f"{data.get('TimeWorkedFrom', '')} to {data.get('TimeWorkedTo', '')}"
    
    prompt = f"""
    ACT AS: An Insurance Compliance Auditor.
    TASK: Assign a Risk Level (1-5) to this ABA session note based on the provided data.
    RISK SCALE: 1=Low, 5=High/Fraud
    CONTEXT: CPT: {cpt}, Duration: {duration}, Data: {json.dumps(clean_data, default=str)}
    INSTRUCTIONS: Check Narrative, Signature, Forbidden content (Homework).
    RULES:
    - IF 97154 (Group): IGNORE '1:1 Status' or Diagnosis.
    - IF 97153 (1:1): IGNORE 'Session Type' and 'Num Clients'.
    - IF 97154 but data describes 1:1 -> FLAG High Risk.
    OUTPUT JSON ONLY: {{"risk_score": int, "reason": str, "Educational": bool}}
    """
    for i in range(3):
        try:
            url = f"https://aiplatform.googleapis.com/v1beta1/projects/{GCP_PROJECT_ID}/locations/global/publishers/google/models/{MODEL_ID}:generateContent?key={AI_API_KEY}"
            res = requests.post(url, json={"contents": [{"role": "user", "parts": [{"text": prompt}]}]}, verify=False, timeout=30)
            if res.status_code == 200:
                txt = res.json()['candidates'][0]['content']['parts'][0]['text']
                txt = txt.replace("```json", "").replace("```", "").strip()
                return json.loads(txt)
        except: time.sleep(2); continue
    return {"risk_score": 0, "reason": "Connection Error", "Educational": False}

class CatalystExtractor:
    def __init__(self, html_content):
        self.soup = BeautifulSoup(html_content, 'html.parser')
        self.data = {}

    def extract(self):
        self.data['Template_Type'] = self._get_template_type()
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
        for field, labels in fields_map.items():
            self.data[field] = self._extract_field_smart(labels)
        self.data['CAT_Behaviors'] = self._extract_behaviors()
        self.data['CAT_Skill_Data'] = self._extract_skills()
        self.data['CAT_Signature'] = self._extract_signature()
        return self.data

    def _get_template_type(self):
        headers = self.soup.find_all(['h1', 'h2', 'h3'])
        for h in headers:
            text = h.get_text(strip=True)
            if "97154" in text: return "97154"
            if "97153" in text: return "97153"
        return "Unknown"

    def _extract_field_smart(self, labels):
        label_el = None
        for txt in labels:
            label_el = self.soup.find("label", string=lambda s: s and txt.lower() in s.lower())
            if label_el: break
        if not label_el: return "NOT FOUND"
        target_id_raw = label_el.get('for', '')
        if "EditAnswers" in target_id_raw:
            match = re.search(r"(EditAnswers_\d+)", target_id_raw)
            if match:
                base_id = match.group(1)
                hidden_id = f"{base_id}__OriginalAnswer"
                hidden_input = self.soup.find(id=hidden_id)
                if hidden_input and hidden_input.get('value'): return hidden_input['value']
        if target_id_raw:
            element = self.soup.find(id=target_id_raw)
            if element:
                val = self._get_element_value(element)
                if val and val != "None": return val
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
                    clean = text.replace("Behavior:|", "").replace("Summary for Session:|", " - ")
                    clean = clean.replace("|", "").strip()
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
                entry = f"Area: {area_name} | Program: {program_name} | Target: {current_target_name} [{score}]"
                results.append(entry)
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
# WORKER PROCESS
# ==========================================
def worker_task(worker_id, df_chunk, mapping, queue_log, queue_data, driver_path, pause_event):
    def w_log(msg, type="INFO", payload=None):
        data = {'time': datetime.now().strftime('%H:%M:%S'), 'msg': f"[Win {worker_id}] {msg}", 'type': type}
        if payload: data['extracted'] = payload
        queue_log.put(data)
        print(f"[Win {worker_id}] {msg}")

    def take_screenshot(driver, billing_id):
        try:
            driver.execute_script("window.scrollBy(0, 350);")
            time.sleep(0.5)
            if not os.path.exists(SCREENSHOT_DIR): os.makedirs(SCREENSHOT_DIR)
            fname = f"missing_{billing_id}_{int(time.time())}.png"
            path = os.path.join(SCREENSHOT_DIR, fname)
            driver.save_screenshot(path)
            return path
        except: return None

    # VIRTUAL DISPLAY START (If on Server)
    display = None
    if LINUX_DISPLAY and 'linux' in sys.platform:
        display = Display(visible=0, size=(1920, 1080))
        display.start()

    time.sleep(worker_id * 3)
    options = webdriver.ChromeOptions()
    options.add_argument("--start-maximized")
    options.add_argument("--log-level=3")
    # LINUX SPECIFIC FLAGS
    if 'linux' in sys.platform:
        options.add_argument("--no-sandbox")
        options.add_argument("--disable-dev-shm-usage")
        options.add_argument("--disable-gpu")

    # AUTO-DOWNLOAD DRIVER
    service = Service(ChromeDriverManager().install())
    driver = webdriver.Chrome(service=service, options=options)
    driver.set_page_load_timeout(90) 
    wait = WebDriverWait(driver, 45)

    try:
        driver.get("https://secure.datafinch.com")
        wait.until(EC.element_to_be_clickable((By.ID, "Username"))).send_keys(CATALYST_USER)
        driver.find_element(By.ID, "Password").send_keys(CATALYST_PASS)
        login_btn = driver.find_element(By.CSS_SELECTOR, "button.login-button")
        driver.execute_script("arguments[0].click();", login_btn)
        wait.until(EC.presence_of_element_located((By.ID, "mainTabsMenu")))

        for idx, row in df_chunk.iterrows():
            if not pause_event.is_set(): pause_event.wait()
            client_id = str(row.get('ClientId')).split('.')[0]
            billing_id = str(row.get('Id'))
            map_data = mapping.get(client_id)
            dos_raw = str(row.get('DateOfService', ''))
            dos_clean = dos_raw.split(" ")[0] if " " in dos_raw else dos_raw
            provider_last = str(row.get('ProviderLastName', '')).lower().strip()
            name = map_data['name'] if map_data else "Unknown"

            if not map_data:
                res = row.to_dict()
                res["CAT_Status"] = "ID NOT FOUND"
                res["Risk_Level"] = 5
                queue_data.put(res)
                continue
            
            try:
                target_last = name.split(',')[0].strip()
                switch_success = False
                for attempt in range(2):
                    try:
                        wait.until(EC.element_to_be_clickable((By.ID, "searchfield_chosen"))).click()
                        inp = driver.find_element(By.CSS_SELECTOR, "#searchfield_chosen .chosen-search input")
                        inp.clear()
                        inp.send_keys(name)
                        time.sleep(1.5)
                        inp.send_keys(Keys.ENTER)
                        try:
                            go_btn = driver.find_element(By.ID, "search")
                            driver.execute_script("arguments[0].click();", go_btn)
                        except: pass
                        wait.until(lambda d: target_last in d.find_element(By.ID, "organizationName").text)
                        switch_success = True
                        break
                    except: time.sleep(1)
                
                if not switch_success:
                    w_log(f"Context switch failed for {name}.", "error")
                    continue

                driver.get("https://secure.datafinch.com/Documentation")
                wait.until(EC.element_to_be_clickable((By.CSS_SELECTOR, "a[data-tab='SOAPNotes']"))).click()
                try: wait.until(EC.presence_of_element_located((By.CLASS_NAME, "soapNoteResponseData")))
                except: 
                    res = row.to_dict()
                    res["CAT_Status"] = "NO NOTES FOUND"
                    res["Risk_Level"] = 5
                    queue_data.put(res)
                    continue

                time.sleep(1.5)
                rows_els = driver.find_elements(By.CLASS_NAME, "soapNoteResponseData")
                note_found = False
                
                for i in range(len(rows_els)):
                    try:
                        rows_els = driver.find_elements(By.CLASS_NAME, "soapNoteResponseData")
                        if i >= len(rows_els): break
                        cells = rows_els[i].find_elements(By.TAG_NAME, "td")
                        cat_date = cells[2].text.strip()
                        cat_prov_raw = cells[3].text.strip()
                        cat_time = cells[4].text.strip()
                        if dos_clean not in cat_date and cat_date not in dos_clean: continue
                        if provider_last not in cat_prov_raw.lower(): continue
                        
                        driver.execute_script("arguments[0].click();", cells[1])
                        wait.until(EC.presence_of_element_located((By.ID, "targetEntryForm")))
                        time.sleep(1) 
                        
                        extractor = CatalystExtractor(driver.page_source)
                        res = extractor.extract()
                        res.update(row.to_dict())
                        res["Catalyst_Mapped_Name"] = name
                        res["CAT_Date"] = cat_date
                        res["CAT_Session_Time"] = cat_time
                        res["CAT_Provider"] = cat_prov_raw
                        
                        ai_res = analyze_ai_helper(res)
                        res["Risk_Level"] = ai_res.get("risk_score", 0)
                        res["AI_Reason"] = ai_res.get("reason", "N/A")
                        res["Educational"] = "Yes" if ai_res.get("Educational") else "No"
                        
                        time_flag = ""
                        try:
                            def _parse_t(t_str):
                                t_str = t_str.split("-")[0].strip()
                                dt = datetime.strptime(t_str, "%I:%M %p")
                                return dt.hour * 60 + dt.minute
                            cr_time = _parse_t(row.get('TimeWorkedFrom'))
                            cat_t = _parse_t(cat_time)
                            if abs(cr_time - cat_t) > 15: time_flag = f" [TIME MISMATCH]"
                        except: pass

                        res["CAT_Status"] = f"RISK {res['Risk_Level']}{time_flag}"

                        if res["Risk_Level"] >= 4 or time_flag:
                            screenshot_path = take_screenshot(driver, billing_id)
                            res["Screenshot_Filename"] = os.path.basename(screenshot_path) if screenshot_path else ""
                            drive_link = upload_to_drive_global(screenshot_path, 'image/png') if screenshot_path else "Upload Failed"
                            send_chat_card(GOOGLE_CHAT_WEBHOOK, "HIGH RISK ALERT", name, dos_clean, row.get('ProcedureCode'), billing_id, drive_link, res["Risk_Level"], res["AI_Reason"])

                        queue_data.put(res)
                        w_log(f"Audited: {name}", "success", payload=res)
                        note_found = True
                        driver.back()
                        break
                    except Exception: driver.back(); continue
                
                if not note_found:
                    screenshot_path = take_screenshot(driver, billing_id)
                    drive_link = upload_to_drive_global(screenshot_path, 'image/png') if screenshot_path else "Failed"
                    send_chat_card(GOOGLE_CHAT_WEBHOOK, "NOTE MISSING", name, dos_clean, row.get('ProcedureCode'), billing_id, drive_link, 5, "Manual Verification Required.")
                    res = row.to_dict()
                    res["CAT_Status"] = "NOTE MISSING"
                    res["Risk_Level"] = 5
                    if screenshot_path: res["Screenshot_Filename"] = os.path.basename(screenshot_path)
                    queue_data.put(res)
                    w_log(f"Note Missing: {name}", "error", payload=res)

            except Exception: pass
    except Exception: pass
    finally: 
        driver.quit()
        if display: display.stop()

# ==========================================
# MAIN CONTROLLER
# ==========================================
class AuditController:
    def __init__(self):
        self.df_audit = None
        self.mapping = {}
        self.paused = False
        self._setup_folders()
        self._load_map()
        self.log_queue = multiprocessing.Queue()
        self.data_queue = multiprocessing.Queue()
        self.control_event = multiprocessing.Event()
        self.control_event.set()
        self.history = []

    def _setup_folders(self):
        for f in [BASE_FOLDER, DOWNLOAD_DIR, SCREENSHOT_DIR]:
            if not os.path.exists(f): os.makedirs(f)

    def _load_map(self):
        if os.path.exists(MAP_FILE):
            with open(MAP_FILE, 'r') as f: self.mapping = json.load(f)

    def process_csv(self, filepath):
        try:
            df = pd.read_csv(filepath, encoding='utf-8-sig', header=None, skiprows=1, on_bad_lines='skip')
            df = df.iloc[:, [0, 4, 5, 6, 9, 10, 11, 21, 22, 23, 36, 42, 44, 45, 46, 73]]
            df.columns = ['Id', 'DateOfService', 'TimeWorkedFrom', 'TimeWorkedTo', 'ClientId', 
                          'ClientFirstName', 'ClientLastName', 'ProviderId', 'ProviderFirstName', 
                          'ProviderLastName', 'ProcedureCode', 'Address1', 'City', 'State', 'Zip', 'PayorName']
            df['DateOfService'] = df['DateOfService'].astype(str).apply(lambda x: x.split(" ")[0])
            df['DateOfService'] = pd.to_datetime(df['DateOfService'], errors='coerce').dt.strftime('%m/%d/%Y')
            df['TimeWorkedFrom'] = pd.to_datetime(df['TimeWorkedFrom'], errors='coerce').dt.strftime('%I:%M %p')
            df['TimeWorkedTo'] = pd.to_datetime(df['TimeWorkedTo'], errors='coerce').dt.strftime('%I:%M %p')
            df['Full_Address'] = df['Address1'].astype(str) + " " + df['City'].astype(str)
            self.df_audit = df
            self.log_queue.put({'type': 'meta', 'total_rows': len(df)})
            return len(df)
        except Exception as e: return str(e)

    def start_audit(self):
        if self.df_audit is None: return
        num = 3 
        chunks = np.array_split(self.df_audit, num)
        procs = []
        for i in range(num):
            p = multiprocessing.Process(target=worker_task, args=(i+1, chunks[i], self.mapping, self.log_queue, self.data_queue, DRIVER_PATH, self.control_event))
            p.start()
            procs.append(p)
        threading.Thread(target=self.monitor, args=(procs, len(self.df_audit))).start()

    def monitor(self, processes, total):
        results = []
        while len(results) < total:
            try:
                while not self.log_queue.empty(): self.history.append(self.log_queue.get())
                while not self.data_queue.empty(): results.append(self.data_queue.get())
            except: pass
            if not any(p.is_alive() for p in processes) and self.data_queue.empty(): break
            time.sleep(0.5)
        
        for p in processes: p.terminate()
        
        if results:
            df = pd.DataFrame(results)
            fn = os.path.join(BASE_FOLDER, f"AUDIT_REPORT_{datetime.now().strftime('%H%M')}.xlsx")
            try:
                writer = pd.ExcelWriter(fn, engine='xlsxwriter')
                df.to_excel(writer, index=False, sheet_name='Audit')
                workbook = writer.book
                worksheet = writer.sheets['Audit']
                red = workbook.add_format({'bg_color': '#FFC7CE', 'font_color': '#9C0006'})
                green = workbook.add_format({'bg_color': '#C6EFCE', 'font_color': '#006100'})
                worksheet.freeze_panes(1, 0)
                worksheet.autofilter(0, 0, len(df), len(df.columns)-1)
                risk_idx = len(df.columns) - 4
                col_letter = chr(65 + risk_idx) if risk_idx < 26 else 'Z'
                worksheet.conditional_format(f'{col_letter}2:{col_letter}{len(df)+1}', {'type': 'cell', 'criteria': '>=', 'value': 4, 'format': red})
                worksheet.conditional_format(f'{col_letter}2:{col_letter}{len(df)+1}', {'type': 'cell', 'criteria': '<=', 'value': 2, 'format': green})
                writer.close()
            except: df.to_excel(fn, index=False)
            link = upload_to_drive_global(fn)
            self.history.append({'msg': f"Report Saved & Uploaded: {link}", 'type': 'success'})
            self.send_email_report(fn, link)

    def send_email_report(self, filepath, link):
        try:
            from email.mime.multipart import MIMEMultipart
            from email.mime.text import MIMEText
            from email.mime.base import MIMEBase
            from email import encoders
            msg = MIMEMultipart()
            msg['From'] = EMAIL_SENDER
            msg['To'] = ", ".join(REPORT_RECEIVERS)
            msg['Subject'] = f"Audit Report {datetime.now().strftime('%Y-%m-%d %H:%M')}"
            body = f"Audit Complete.\n\nGoogle Drive Link: {link}\n\nLocal File: {filepath}"
            msg.attach(MIMEText(body, 'plain'))
            with open(filepath, "rb") as f:
                part = MIMEBase('application', 'octet-stream')
                part.set_payload(f.read())
                encoders.encode_base64(part)
                part.add_header('Content-Disposition', f'attachment; filename="{os.path.basename(filepath)}"')
                msg.attach(part)
            s = smtplib.SMTP(SMTP_SERVER, SMTP_PORT)
            s.starttls()
            s.login(EMAIL_SENDER, EMAIL_PASSWORD)
            s.sendmail(EMAIL_SENDER, REPORT_RECEIVERS, msg.as_string())
            s.quit()
        except: pass

controller = None

@app.route('/')
def index(): return render_template('audit_ui.html')

@app.route('/stream')
def stream():
    def events():
        if controller:
            for h in controller.history: yield f"data: {json.dumps(h)}\n\n"
            while True:
                if not controller.log_queue.empty():
                    msg = controller.log_queue.get()
                    controller.history.append(msg)
                    yield f"data: {json.dumps(msg)}\n\n"
                time.sleep(0.5)
    return Response(events(), mimetype="text/event-stream")

@app.route('/screenshots/<path:filename>')
def serve_screenshot(filename):
    return send_from_directory(SCREENSHOT_DIR, filename)

@app.route('/api/upload_csv', methods=['POST'])
def upload():
    f = request.files['file']
    path = os.path.join(DOWNLOAD_DIR, "manual.csv")
    f.save(path)
    count = controller.process_csv(path)
    return jsonify({"msg": f"Loaded {count} rows"})

@app.route('/api/start_catalyst', methods=['POST'])
def start():
    controller.start_audit()
    return jsonify({"status": "started"})

@app.route('/api/toggle_pause', methods=['POST'])
def pause():
    controller.paused = not controller.paused
    if controller.paused: controller.control_event.clear()
    else: controller.control_event.set()
    return jsonify({"paused": controller.paused})

if __name__ == "__main__":
    multiprocessing.freeze_support()
    controller = AuditController()
    print(Fore.GREEN + ">>> SERVER STARTED: http://localhost:8000")
    app.run(port=8000, threaded=True)
```