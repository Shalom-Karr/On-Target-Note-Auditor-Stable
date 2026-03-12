import os

path = r"C:\Users\nates\OneDrive\Documents\PythonAutomation\cr_timesheet_to_catalyst_soap_note_checker.py"
with open(path, 'r', encoding='utf-8') as f:
    content = f.read()

target = 'if dos_clean not in cat_date and cat_date not in dos_clean: continue'
idx = content.find(target)
if idx != -1:
    context = content[idx:idx+300]
    print(f"Found target at {idx}")
    print("--- CONTEXT (repr) ---")
    print(repr(context))
else:
    print("Target string not found.")

