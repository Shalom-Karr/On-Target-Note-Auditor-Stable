import sqlite3
import pandas as pd
import json
import os
import re

# === CONFIG ===
XLSX_PATH = r"SOAP Note Checker\audit for db.xlsx"
DB_PATH = r"SOAP Note Checker\audit_history.db"
TABLE_NAME = "audited_sessions"

# === LOAD EXCEL ===
if not os.path.exists(XLSX_PATH):
    print(f"Error: Could not find '{XLSX_PATH}'")
    exit(1)

print(f"Reading {XLSX_PATH}...")
df = pd.read_excel(XLSX_PATH)

# Your Excel uses 'Id', 'Risk_Level', and 'CAT_Status'
required_cols = {"Id", "Risk_Level", "CAT_Status"}
missing = required_cols - set(df.columns)
if missing:
    print(f"Error: Missing required columns in XLSX: {missing}")
    exit(1)

# === CONNECT TO DB ===
conn = sqlite3.connect(DB_PATH, timeout=30)
cur = conn.cursor()
cur.execute("PRAGMA journal_mode=WAL;")

# Ensure table exists
cur.execute(f"""
CREATE TABLE IF NOT EXISTS {TABLE_NAME} (
    id TEXT PRIMARY KEY,
    risk_level INTEGER,
    status TEXT,
    data TEXT
)
""")

# === INSERT DATA ===
count = 0
for _, row in df.iterrows():
    # 1. Extract Numeric ID from the CentralReach URL
    url = str(row["Id"])
    match = re.search(r'billingEntryId=(\d+)', url)
    record_id = match.group(1) if match else url
    
    # 2. Map values correctly
    risk_level = int(row["Risk_Level"]) if pd.notna(row["Risk_Level"]) else 0
    status = str(row["CAT_Status"]) if pd.notna(row["CAT_Status"]) else "UNKNOWN"

    # 3. Store all other columns as JSON in the 'data' field
    extra_data = row.drop(labels=["Id", "Risk_Level", "CAT_Status"]).to_dict()
    
    # Handle NaN values
    extra_data = {k: (None if pd.isna(v) else v) for k, v in extra_data.items()}
    data_json = json.dumps(extra_data)

    cur.execute(f"""
    INSERT OR REPLACE INTO {TABLE_NAME} (id, risk_level, status, data)
    VALUES (?, ?, ?, ?)
    """, (record_id, risk_level, status, data_json))
    count += 1

conn.commit()
conn.close()

print(f"✅ Success: {count} records imported into '{DB_PATH}'.")
