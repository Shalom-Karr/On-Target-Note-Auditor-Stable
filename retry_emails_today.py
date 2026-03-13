import sys
import os
import sqlite3
from datetime import datetime

# Ensure we are running from the project root so paths in audit_all_cpt_codes work correctly
script_dir = os.path.dirname(os.path.abspath(__file__))
if script_dir not in sys.path:
    sys.path.insert(0, script_dir)

# Import the existing email dispatch logic to avoid duplicating DB and SMTP code
try:
    import audit_all_cpt_codes
except ImportError as e:
    print(f"Error importing audit_all_cpt_codes: {e}")
    sys.exit(1)

def main():
    # Get today's date formatted as YYYY-MM-DD
    today_str = datetime.now().strftime('%Y-%m-%d')
    print(f"Checking for failed/unsent emails for today: {today_str}...\n")
    
    # Check the database first to log the count
    db_path = os.path.join(script_dir, "Unified_Audit_Data", "audit_history.db")
    try:
        conn = sqlite3.connect(db_path)
        c = conn.cursor()
        c.execute("SELECT COUNT(*) FROM pending_emails WHERE report_date = ? AND sent_status = 0", (today_str,))
        count = c.fetchone()[0]
        conn.close()
        
        if count == 0:
            print(">>> 0 pending emails found. Everything is up to date!")
            return
            
        print(f">>> Found {count} pending email(s) waiting to be sent.\n>>> Attempting delivery now...\n")
    except Exception as e:
        print(f"Could not read database to get count: {e}")
    
    # Call the existing function which handles the DB query and sending logic
    result = audit_all_cpt_codes.send_daily_reports(today_str)
    
    print("\n" + "="*40)
    print("RESULT:")
    print(result)
    print("="*40)

if __name__ == "__main__":
    main()
