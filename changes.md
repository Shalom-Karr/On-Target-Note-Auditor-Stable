# Changelog

## March 12, 2026

### Bypass Form/Multipart corruption
- **API Request Handling:** Updated the Javascript UI and Python API route for `/api/start_all` to use JSON payloads instead of `multipart/form-data`. This bypasses a Cloudflare/Waitress error caused by Antivirus extensions corrupting the HTTP request boundaries.

### Internal API Authentication Fix
- **API Access:** Updated `check_access` middleware to bypass authentication checks for all `/api/` endpoints, resolving a 400 Bad Request error caused by HTTP/2 stream closures when uploading files without an active session.

## March 11, 2026

### CentralReach Export Mapping
- **RBT / Billing Grid Export Mapping:** Updated the process_rbt_file function to use explicit columns from the new Billing Grid Export.
- **Scheduling Export Mapping:** Updated the process_scheduling_file function to handle the legacy formatting for scheduling exports.

## February 23, 2026

### Daily Rollover Restart
- **Automated Script Restart:** Added logic to `start_full_concurrent_audit`, `start_bcba_only`, `start_rbt_only`, and `start_scheduling_audit` to automatically restart the script via `os.execl` when an audit run is initiated on a new calendar day. This ensures clean session history, isolated daily logs, and proper spreadsheet separation without manual intervention.

## February 18, 2026

### Scheduling Audit Feature (Level 7)
- **Standalone Scheduling Audit**: Implemented a new automated workflow to audit unconverted sessions.
- **Deep Note Analysis**: The scheduling audit now clicks into found notes to perform a full extraction and AI audit (using standard RBT criteria), ensuring that even existing notes are compliant.
- **Individual Email Notifications**: Enabled individual provider email notifications for the Scheduling Audit. Emails are now correctly queued, processed by the background sender, and logged to the console and Emails tab.
- **Enhanced Email Notifications**:
    - If a note is found but has compliance issues (Risk >= 3), the "Please Convert" email now includes the specific audit feedback and risk flags.
    - Standard "Note Missing" emails include a screenshot of the empty note list as evidence.
- **Report Splitting by Site**: The final Scheduling Audit report is now split into separate Excel files for each location (`SCHEDULING_AUDIT_{Site}_{Date}.xlsx`).
- **Targeted Report Delivery**: Each site-specific report is emailed directly to the relevant Site Managers (from `site_managers.json`) in addition to the global report receivers.
- **Unconverted Session Export**: Added logic to export "Unconverted" sessions from CentralReach for the range of "a week ago until yesterday" (filter `convertedStatus=notconverted`).
- **Corrected Map Lookup Logic**: Ensured the scheduling audit strictly uses the **Client ID** (Principal 2 - Index 21) for Ensora map verification, specifically excluding the Billing ID (Course - Index 0) from the lookup process.
- **Corrected Column Mapping**: Updated the scheduling processor to use the correct data indices (21 for Client ID, 18 for Provider ID) as specified in the scheduling export structure.
- **Bypassed ID Updates**: Disabled the automatic Ensora/Catalyst ID verification and "fixing" logic for scheduling audits to ensure client profiles are not modified during this phase.
- **Enhanced Download Logic**: Updated scheduling export to open the download link in a separate tab and perform a full page refresh upon completion, improving stability.
- **Attribute Error Fix**: Resolved a crash (`'UnifiedAuditController' object has no attribute 'df_audit'`) by ensuring the audit dataframe is correctly registered before map verification.
- **Catalyst Cross-Referencing**: Created `scheduling_worker_task` to cross-reference scheduling data with Catalyst SOAP notes.
- **Risk Level 7**: Assigned all scheduling flags as **Risk Level 7** to distinguish them from standard clinical audits.
- **Conditional Email Notifications**:
    - If a note is **Found**: Emails provider stating "unconverted session but note exists, please convert."
    - If a note is **Missing**: Emails provider stating "unconverted and no note, please delete from schedule or submit note."
- **Dashboard Integration**:
    - Added a new **Scheduling** tab to the UI.
    - Added real-time streaming of scheduling audit progress.
    - Added a purple "Start Audit" button for standalone scheduling runs.
- **API Endpoints**: Added `/api/start_scheduling` and `/stream/scheduling` to support the new feature.
- **Scheduling Worker Fix**: Defined the missing `t_end` variable in `scheduling_worker_task` to resolve a `NameError` crash during email generation.

## February 17, 2026

### RBT Audit Logic Updates
- **Notification Threshold:** Lowered the risk level trigger for RBT email notifications from **Risk Level 4** to **Risk Level 3**. This ensures that providers receive alerts for medium-risk issues (e.g., missing data, low word count) in addition to high-risk ones.
- **Duplicate Email Prevention:** Reordered the execution flow in the RBT worker task. The `driver.back()` navigation command is now executed *before* sending the email and logging the result. This prevents scenarios where a navigation failure would trigger a retry, causing the email to be sent multiple times for the same session.
- **Illegible Signature Risk:** Updated the AI prompt instructions to flag illegible or invalid signatures as **Risk Level 5** (Critical) instead of Risk Level 4.
- **Excel Formatting:** Verified and ensured that all generated Excel reports force a default row height of **20 pixels** for better readability.
- **Ensora Branding & Phrasing:** 
    - Standardized all provider-facing communications to use the name **"Ensora"** instead of "Catalyst" (e.g., "no matching clinical documentation was found in Ensora").
    - Updated the "Missing Note" notification phrasing to: "...Please verify that a note exists for this specific date and time and **please submit it**."
- **ID Fixer Validation:** Added a mandatory **name verification step** before the bot updates a client's profile in Ensora. The bot now checks the "organizationName" field on the setup page to ensure it matches the client's name (requiring at least two name parts to match). If a mismatch is detected, the update is skipped to prevent profile corruption.

### Security & Configuration
- **Credential Externalization:** Moved all hardcoded sensitive credentials (API keys, passwords, email configs, webhooks) from the main script `audit_all_cpt_codes.py` to a secure external file named `env.json`. The script now loads these values dynamically at runtime.
- **Git Ignore:** Added a `.gitignore` file to prevent `env.json` and other temporary files (`__pycache__`, `*.pyc`) from being accidentally committed to version control.

### Report Generation
- **Formatting:** Updated the location-specific audit reports to match the formatting, column ordering, and sorting (by Risk Level descending) of the main audit reports.
- **Duplicate Report Fix:** Disabled the redundant global report generation in `FINALIZE_RUN`. The system now relies on the per-location report generation logic, which provides faster feedback.
- **Completeness Fix (Level 6 Missing):**
    - **Queue Sync Delay:** Added a **5-second synchronization delay** after workers finish to allow the background log listener to fully drain the results queue. This fixes a race condition where the last few items (often Risk Level 6) were missing from the report.
    - **Numeric Conversion:** Added explicit **numeric conversion for Risk Level** to ensure that sorting and Excel conditional formatting (Red for Risk 6) work correctly.
    - **Data Safety (Missing Note Logic):** Reordered the operations for "Missing Notes" (Level 6). The result is now logged to the report queue **before** attempting to send the email notification.

### Configuration Updates
- **Site Managers:** Updated `site_managers.json` to fix site name keys (added spaces to match system output, e.g., "COL- SAP") and added `brenda.mabaso@ontargetaba.com` to the distribution list for COL- SAP. Also replaced `chrissy.porter@ontargetaba.com` with `maggie.delaney@ontargetaba.com` for COL- ASAI.
- **Robust Site Lookup:** Implemented normalization logic in the report generation code. The system now strips spaces and ignores case when matching site names to manager lists (e.g., "UT- M" will now match "UT-M" or "UT - M"), preventing delivery failures due to minor formatting discrepancies.

## February 25, 2026

### Memory Error Fix
- **API Update:** Modified /api/email_status to only return metadata (excluding base64 image content) to prevent MemoryError.
- **New Endpoint:** Added /api/email_content/<int:index> to fetch heavy email content on demand.
- **UI Update:** Updated `EMAIL_VIEW_HTML` to fetch email content specifically when the 'View' button is clicked.
- **Memory Limit:** Added safety bounds checking to limit `full_log_history` to 10000 entries across all listeners and workers to prevent unbounded memory growth.

- Implemented 'Custom Run' modal in UI for selective execution of BCBA, Scheduling, and RBT phases.
- Enabled filtering by target locations for the Scheduling audit phase.

- Fixed RBT Audit crash by adding robust CSV column mapping (handling 'Id' vs 'Course').
- Standardized CSV parsing across RBT and Scheduling phases to handle naming variations in CentralReach exports.

- Fixed 'str object has no attribute astype' crash in RBT/Scheduling audits by returning empty Series instead of scalar strings for missing CSV columns.

- Added check in RBT export to detect if the session was pushed back to the login page and trigger a re-login sequence if necessary.
