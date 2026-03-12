# Gemini Instructions for PythonAutomation

This file contains foundational mandates for all AI-assisted engineering sessions. These instructions take absolute precedence over general defaults.

## Engineering Standards

- **Credential Management:** 
    - NEVER hardcode secrets, passwords, or API keys in the source code.
    - All sensitive credentials MUST be stored in `env.json`.
    - The script `audit_all_cpt_codes.py` is configured to load these values at runtime.
    - Ensure `.gitignore` continues to exclude `env.json`.

- **Site Manager Matching:**
    - Always use the robust, normalized site lookup logic when sending reports.
    - The system strips spaces and ignores case when matching site names (e.g., "UT- M" matches "UT-M").
    - Refer to `site_managers.json` for current distribution lists.

- **Ensora Branding:**
    - All provider-facing communications MUST use the name **"Ensora"** instead of "Catalyst".
    - Standard phrasing for missing notes: "A billable timesheet was submitted for [Time] on [Date], but no matching clinical documentation was found in Ensora for this client. Please verify that a note exists for this specific date and time and please submit it."

- **Risk Analysis Logic:**
    - **Risk Level 3:** Notifications to RBTs should be triggered for Risk Level 3 and above.
    - **Illegible Signatures:** Always flag illegible or invalid signatures as **Risk Level 5**.
    - **Note Verification:** When fixing missing IDs, always perform a mandatory name verification against the "organizationName" field on the Ensora setup page before applying updates.

- **Data Integrity:**
    - Always log audit results to the queue (`queue_data.put`) BEFORE attempting to send external notifications (email/chat). This prevents data loss in the report if a notification service fails.

- **Formatting:**
    - Maintain the forced **20-pixel row height** in all generated Excel reports for readability.
    - Maintain standard column ordering and sorting (Risk Level descending).

## Maintenance

- Periodically check for syntax errors using `python -m py_compile audit_all_cpt_codes.py`.
- Log all functional changes in `changes.md`.
- When you are done with an update, push the changes to a new branch on GitHub with comments of what changed to `https://github.com/OnTargetDevs/note-checker.git` after running `git add audit_all_cpt_codes.py`. After pushing, open a Pull Request so the changes can be reviewed.

## File Path and Structure

- **Root:** `C:\PythonAutomation`
- **Main Scripts:** `audit_all_cpt_codes.py` (Unified Controller), `audit_ambetter.py`, `audit_billing_ids.py`, `automate_claims.py`, `audit_watchdog.py`
- **Configuration & Settings:** `config.yml`, `users.json`, `site_managers.json`
- **Data Stores:** `env.json` (Ignored), `state.json`
- **Templates:** `templates/` (UI Dashboards and Views)
- **Reports & Output:** `Unified_Audit_Data/`, `Ambetter_Audit_Data/`
