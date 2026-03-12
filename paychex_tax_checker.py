import pandas as pd
import os
import time
import numpy as np
from datetime import datetime, timedelta
from concurrent.futures import ThreadPoolExecutor
from selenium import webdriver
from selenium.webdriver.common.by import By
from selenium.webdriver.common.keys import Keys
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC
from selenium.webdriver.chrome.service import Service
from selenium.common.exceptions import TimeoutException, ElementClickInterceptedException, StaleElementReferenceException
from colorama import init, Fore, Style

# --- FIX: Force colors ---
init(autoreset=True, convert=True)

# --- CONFIGURATION ---
DRIVER_PATH = os.path.abspath('.\\chromedriver.exe')
INITIAL_WEBSITE_URL = "https://myapps.paychex.com/"
PAYCHEX_USERNAME = "shalomnate"
PAYCHEX_PASSWORD = "ML-W7iPtb(.gVbX"

EXCEL_FILE_PATH = 'employee_tax_data.xlsx'
SHEET_NAME = 'Sheet1'
ID_COLUMN = 'Employee ID'
TAX_LOCATION_COLUMN = 'Tax Location'
TAX_STATUS_COLUMN = 'Tax Status'

NUM_THREADS = 3 
ERROR_SCREENSHOT_DIR = "error_screenshots"

if not os.path.exists(ERROR_SCREENSHOT_DIR):
    os.makedirs(ERROR_SCREENSHOT_DIR)

TAX_ALIAS_MAP = {'blacklick': 'columbus', 'gahanna': 'columbus'}
ABBREVIATION_MAP = {'village': 'vlg', 'township': 'twp', 'mount': 'mt', 'saint': 'st'}

class PaychexWorker:
    def __init__(self, thread_id):
        self.thread_id = thread_id
        self.tag = f"[Thread-{thread_id}]"
        service = Service(executable_path=DRIVER_PATH)
        options = webdriver.ChromeOptions()
        options.add_argument("--start-maximized")
        options.add_experimental_option('excludeSwitches', ['enable-logging'])
        
        self.driver = webdriver.Chrome(service=service, options=options)
        self.wait = WebDriverWait(self.driver, 15)
        self.short_wait = WebDriverWait(self.driver, 5)

    def log(self, message, progress="", level="INFO"):
        t_stamp = datetime.now().strftime('%H:%M:%S')
        prog_tag = f" {progress}" if progress else ""
        
        if level == "ERROR": color = Fore.RED + Style.BRIGHT
        elif level == "SUCCESS": color = Fore.GREEN + Style.BRIGHT
        elif level == "WARN": color = Fore.YELLOW
        else: color = Fore.WHITE

        print(f"{Fore.CYAN}[{t_stamp}] {self.tag}{prog_tag} {color}{message}")

    def capture_failure(self, emp_id):
        try:
            timestamp = datetime.now().strftime("%H-%M-%S")
            filename = f"{ERROR_SCREENSHOT_DIR}\\Tax_Error_{emp_id}_{timestamp}.png"
            self.driver.save_screenshot(filename)
            self.log(f"📸 Screenshot saved: {filename}", level="WARN")
        except: pass

    def safe_click(self, element_locator, retries=3):
        """Tries to click an element, handling 'intercepted' errors by waiting and retrying."""
        for i in range(retries):
            try:
                if isinstance(element_locator, tuple):
                    el = self.wait.until(EC.element_to_be_clickable(element_locator))
                else:
                    el = element_locator # It's already a web element
                
                el.click()
                return True
            except (ElementClickInterceptedException, StaleElementReferenceException):
                time.sleep(2) # Wait for the spinner/mask to disappear
                if i == retries - 1:
                    raise # Re-raise error if we are out of retries
        return False

    def login(self):
        self.driver.get(INITIAL_WEBSITE_URL)
        try:
            self.wait.until(EC.visibility_of_element_located((By.CSS_SELECTOR, "input[data-payxautoid='payx.login.usernameOnly.card.username.input']"))).send_keys(PAYCHEX_USERNAME)
            self.safe_click((By.CSS_SELECTOR, "button[data-payxautoid='payx.login.usernameOnly.card.signInButton']"))
            
            self.wait.until(EC.visibility_of_element_located((By.CSS_SELECTOR, "input[data-payxautoid='payx.login.usernamePassword.card.password.input']"))).send_keys(PAYCHEX_PASSWORD)
            self.safe_click((By.CSS_SELECTOR, "button[data-payxautoid='payx.login.usernamePassword.card.signInButton']"))

            self.log("!!! 2FA REQUIRED !!! Please handle 2FA.", level="WARN")
            people_icon_locator = (By.CSS_SELECTOR, "[data-payxautoid='paychex.app.landing.shared.partyListIcon.partyListButton']")
            
            login_success = False
            for _ in range(24): 
                if len(self.driver.find_elements(*people_icon_locator)) > 0:
                    login_success = True
                    break
                time.sleep(5)
            
            if not login_success: return False

            self.log("Login Successful.", level="SUCCESS")
            self.safe_click(people_icon_locator)
            return True
        except Exception as e:
            self.log(f"Login Error: {e}", level="ERROR")
            return False

    def process_employee(self, emp_id, original_tax_loc, prog_str):
        tax_to_find = TAX_ALIAS_MAP.get(original_tax_loc.lower(), original_tax_loc)
        search_keywords = tax_to_find.lower().split()
        
        self.log(f"STARTING: {emp_id} -> {tax_to_find}", prog_str)
        
        try:
            # Locators
            search_input_loc = (By.CSS_SELECTOR, "input[data-payxautoid='paychex.app.party.search.input']")
            emp_result_loc = (By.CSS_SELECTOR, "div.partylist-person-container")
            taxes_card_loc = (By.CSS_SELECTOR, "[data-payxautoid='paychex.app.party.overviewDrawer.launch.card.taxes.content']")
            local_tax_section_loc = (By.CSS_SELECTOR, "png-card[ng-if*='localTaxesArray.length']")
            add_local_btn_loc = (By.CSS_SELECTOR, "[data-payxautoid='paychex.app.party.taxes.addLocal.button']")
            saving_mask_loc = (By.CSS_SELECTOR, "div[data-payxautoid='paychex.app.landing.progressIndicator.saving']")
            results_list_loc = (By.XPATH, "//div[contains(@class, 'tree-list-node')]")

            try: self.short_wait.until(EC.invisibility_of_element_located(saving_mask_loc))
            except: pass

            # 1. Search
            s_input = self.wait.until(EC.element_to_be_clickable(search_input_loc))
            s_input.click()
            s_input.clear()
            s_input.send_keys(emp_id)
            time.sleep(2.0) # Wait for search query to run
            
            # --- FIX: Check if results exist ---
            try:
                self.short_wait.until(EC.visibility_of_element_located(emp_result_loc))
            except TimeoutException:
                # Double check if any result exists
                if len(self.driver.find_elements(*emp_result_loc)) == 0:
                    self.log(f"No results found for ID: {emp_id}", prog_str, level="WARN")
                    return "Employee ID Not Found"
                
            self.safe_click(emp_result_loc)
            time.sleep(2)

            # 2. Navigate to Taxes
            page_accessible = False
            try:
                self.short_wait.until(EC.visibility_of_element_located(local_tax_section_loc))
                page_accessible = True
            except:
                try:
                    self.safe_click(taxes_card_loc)
                    self.wait.until(EC.visibility_of_element_located(local_tax_section_loc))
                    page_accessible = True
                except: return "No Tax Section"

            if page_accessible:
                # 3. Check existing
                section = self.driver.find_element(*local_tax_section_loc)
                existing_taxes = section.find_elements(By.CSS_SELECTOR, ".line-item-card-title span:first-child")
                
                # Check for duplicate
                for tax in existing_taxes:
                    text = tax.text.lower()
                    if all(k in text or (ABBREVIATION_MAP.get(k) and ABBREVIATION_MAP.get(k) in text) for k in search_keywords):
                        self.log("ALREADY EXISTS", prog_str, level="SUCCESS")
                        return "Exists"

                # 4. Add Tax
                self.log(f"Adding '{tax_to_find}'...", prog_str, level="WARN")
                self.safe_click(add_local_btn_loc)
                
                filter_input_loc = (By.CSS_SELECTOR, "[data-payxautoid='paychex.app.party.taxes.addLocal.optionSelector.filterSearch.input']")
                f_input = self.wait.until(EC.visibility_of_element_located(filter_input_loc))
                
                for chunk in [tax_to_find[i:i+2] for i in range(0, len(tax_to_find), 2)]:
                    f_input.send_keys(chunk)
                    time.sleep(0.8)
                    options = self.driver.find_elements(*results_list_loc)
                    
                    match_elem = None
                    for opt in options:
                        opt_text = opt.find_element(By.CSS_SELECTOR, ".primary-display").text.lower()
                        if all(k in opt_text or (ABBREVIATION_MAP.get(k) and ABBREVIATION_MAP.get(k) in opt_text) for k in search_keywords):
                            match_elem = opt; break
                    
                    if match_elem:
                        if match_elem.get_attribute("aria-disabled") == "true":
                            self.driver.find_element(By.XPATH, "//button/div/span[text()='Cancel']").click()
                            return "Exists (Found disabled)"
                        
                        added_name = match_elem.find_element(By.CSS_SELECTOR, ".primary-display").text
                        match_elem.click()
                        
                        # --- FIX: Set to 0% with Retry Logic ---
                        if len(existing_taxes) > 0:
                            edit_btn_loc = (By.CSS_SELECTOR, "[data-payxautoid='forms.form[paychex.app.party.views.taxes.localOhio.form].editButton']")
                            self.safe_click(edit_btn_loc)
                            
                            p_input_loc = (By.CSS_SELECTOR, "input[name*='earningsTaxedEmployment']")
                            p_input = self.wait.until(EC.visibility_of_element_located(p_input_loc))
                            
                            # Robust way to type "0"
                            try:
                                p_input.click()
                                time.sleep(0.2)
                                p_input.send_keys(Keys.END)
                                # Backspace 5 times just to be sure
                                for _ in range(5): p_input.send_keys(Keys.BACK_SPACE)
                                p_input.send_keys("0")
                                p_input.send_keys(Keys.TAB) # Important: Tab triggers the validation
                            except:
                                # Fallback: Javascript set value
                                self.driver.execute_script("arguments[0].value = '0';", p_input)
                                p_input.send_keys(Keys.TAB)
                        
                        save_btn_loc = (By.CSS_SELECTOR, "[data-payxautoid='forms.form[paychex.app.party.views.taxes.localOhio.form].doneButton']")
                        self.safe_click(save_btn_loc)
                        
                        time.sleep(2)
                        self.log(f"SUCCESS: Added {added_name}", prog_str, level="SUCCESS")
                        return f"Added: {added_name}"

                return "Not Found in List"

        except Exception as e:
            self.capture_failure(emp_id)
            self.log(f"ERROR: {str(e)[:50]}", prog_str, level="ERROR")
            return "Error"

    def close(self):
        self.driver.quit()

def worker_thread_task(chunk, thread_id):
    worker = PaychexWorker(thread_id)
    if not worker.login():
        worker.close()
        return chunk
    
    total = len(chunk)
    start_time = time.time()

    for i, (idx, row) in enumerate(chunk.iterrows(), 1):
        # ETR Calc
        etr_str = "Calc..."
        if i > 1:
            avg = (time.time() - start_time) / (i - 1)
            rem = int(avg * (total - (i - 1)))
            etr_str = str(timedelta(seconds=rem))

        prog_str = f"[{i}/{total}] (ETR: {etr_str})"
        
        # Retry loop for the whole employee if 'click intercepted' bubbles up
        max_emp_retries = 2
        for attempt in range(max_emp_retries):
            result = worker.process_employee(row[ID_COLUMN], row[TAX_LOCATION_COLUMN], prog_str)
            
            # If we get a "click intercepted" that wasn't caught inside, try one more time
            if result == "Error" and "intercept" in str(worker.driver.page_source).lower():
                worker.log(f"Intercept detected, retrying employee ({attempt+1}/{max_emp_retries})...", level="WARN")
                worker.driver.refresh()
                time.sleep(5)
                continue
            else:
                chunk.at[idx, TAX_STATUS_COLUMN] = result
                break
    
    worker.close()
    return chunk

if __name__ == "__main__":
    start_main = time.time()
    print(f"{Fore.CYAN}{Style.BRIGHT}" + "="*60)
    print(f"{Fore.YELLOW}   🚀  PAYCHEX TAX UPDATER - ULTIMATE EDITION")
    print(f"{Fore.CYAN}" + "="*60 + "\n")
    
    df = pd.read_excel(EXCEL_FILE_PATH, sheet_name=SHEET_NAME, dtype={ID_COLUMN: str, TAX_LOCATION_COLUMN: str})
    
    if TAX_STATUS_COLUMN not in df.columns: df[TAX_STATUS_COLUMN] = ""
    df[TAX_STATUS_COLUMN] = df[TAX_STATUS_COLUMN].astype(object)

    row_count = len(df)
    active_browsers = 1 if row_count < 20 else NUM_THREADS
    print(f"📄 File Loaded: {row_count} employees.")
    print(f"🌍 Browsers Launching: {active_browsers}\n")
    
    chunk_size = int(np.ceil(row_count / active_browsers))
    chunks = [df.iloc[i:i + chunk_size].copy() for i in range(0, row_count, chunk_size)]
    
    with ThreadPoolExecutor(max_workers=active_browsers) as executor:
        futures = []
        for i, chunk in enumerate(chunks):
            if i >= active_browsers: break
            futures.append(executor.submit(worker_thread_task, chunk, i+1))
            if i < active_browsers - 1:
                print(f"{Fore.YELLOW}Waiting 45s for Browser {i+1} 2FA before next...")
                time.sleep(45) 

        results = [f.result() for f in futures]

    final_df = pd.concat(results)
    final_df.to_excel("paychex_FINAL_RESULTS.xlsx", index=False)
    
    elapsed = time.time() - start_main
    success = len(final_df[final_df[TAX_STATUS_COLUMN].astype(str).str.contains("Added|Exists", na=False)])
    failed = row_count - success

    print(f"\n{Fore.CYAN}{Style.BRIGHT}" + "="*60)
    print(f"{Fore.YELLOW}   📊  FINAL REPORT")
    print(f"{Fore.CYAN}" + "="*60)
    print(f"⏱️  Total Time:   {str(timedelta(seconds=int(elapsed)))}")
    print(f"✅  Success:      {Fore.GREEN}{success}")
    print(f"❌  Failed:       {Fore.RED}{failed}")
    if failed > 0: print(f"📸  Screenshots:  {Fore.WHITE}Check '{ERROR_SCREENSHOT_DIR}'")
    print(f"{Fore.CYAN}" + "="*60)