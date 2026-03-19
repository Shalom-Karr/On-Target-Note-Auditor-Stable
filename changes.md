# Changelog

## [2026-03-19]
### Fixed
- **Win2 Retry Storm → Temp Window 0 Escalation** (`audit_all_cpt_codes.py`): When the same client row fails 3 consecutive times on the main Ensora browser window, the worker no longer keeps retrying on the same broken window state. Instead it now escalates to a fresh temporary browser tab ("Window 0") for up to 3 isolated retry attempts.
  - **Escalation flow:** After Win2 exhausts 3 retries, a new tab is opened via `window.open`, navigated to `https://secure.datafinch.com`, and the client context switch is forced fresh (`current_active_client_id = None`). The existing retry loop then runs on the temp tab with a reset `retry_count`.
  - **Per-attempt cleanup:** Each temp-window attempt that also fails closes its tab and opens a fresh one — every retry starts from a clean browser state. All escalation steps are logged with `[Win 0]` prefix visible in the UI terminal.
  - **Final failure:** If all 3 temp-window attempts are exhausted, the row is written to the report as a Row Error, the main window handle is restored, and processing continues normally with the next row.
  - **New variables:** `MAX_TEMP_WIN_RETRIES`, `_in_temp_phase`, `_temp_phase_count`, `_temp_handle`, `win_main_handle`, `_last_exc`.

## [2026-03-18]
### Fixed
- Fixed false-positive sleep flagging for CPT 97153 in `audit_all_cpt_codes.py` and `linux_auditor.py`. The AI compliance rule for sleep/napping/resting now includes an explicit exception: if the note documents that the client fell asleep and the session was **ended/terminated/concluded** as a result (e.g., "session ended because client fell asleep"), the note is NOT flagged as a violation. Only notes where therapy continued or was billed WHILE the client was sleeping are flagged at Risk Level 5. This prevents legitimate session-closure documentation from being treated as a billing compliance issue.
- Fixed `audit_watchdog.py` to use Eastern Time (`America/New_York`) for all time-sensitive operations. Added `import pytz` and module-level `EST = pytz.timezone("America/New_York")` constant. Replaced every `datetime.now()` call with `datetime.now(EST)` in `log()`, `backup_database()`, `get_logical_date()`, `get_time_until_target()`, and the Phase 4 scheduler block in `run_scheduler()`. Added `("pytz", "pytz")` to `check_and_install_dependencies()` so the package is auto-installed on first run. Added startup log line `[INFO] Timezone: America/New_York (EST/EDT)` so the active timezone is always visible in the console. This ensures scheduler triggers, log timestamps, and backup filenames are always correct regardless of the server's OS timezone.

## [2026-03-17]
### Fixed
- Fixed `_find_scheduling_resource_id()` passing today's date to the ag-grid row scan — CentralReach scheduling exports cover sessions that have already occurred, so the export end date is **yesterday**, not today. Changed `run_scheduling_export()` to compute `yesterday = (datetime.now() - timedelta(days=1)).strftime('%m/%d/%Y')` and pass it to `_find_scheduling_resource_id()` instead of `today`. Updated the helper's docstring to reflect that it matches the export end date (yesterday). Without this fix the scan always timed out and returned `None`, causing every scheduling audit to fail.
- Fixed `RuntimeError: Working outside of request context` crash in `/stream/rbt` and `/stream/scheduling` SSE endpoints — `request.args.get('from')` is now captured in the route function before entering the generator body, so Flask's request context teardown no longer affects streaming.
- Fixed scheduling export "File not found in Resources" failure — replaced the date-filter URL approach (which produced mismatched filter strings) with a text-based ag-grid row scan that matches rows where the name contains "Scheduling", the end date matches today, and the file type icon is `fa-file-excel`. Added `UnifiedAuditController._find_scheduling_resource_id()` helper with up to 90-second polling and auto-refresh.
- Fixed Catalyst/Ensora SOAP note loader incorrectly marking notes as MISSING when the page's ajax-loader spinner was still visible — added `WebDriverWait(driver, 15).until(EC.invisibility_of_element_located(...))` for `#contentArea img[src*="ajax-loader"]` before reading `soapNoteResponseData` in both the RBT audit and the Scheduling audit (including their respective re-check paths).


### Fixed
- Fixed critical bug in `dashboard_rbt.html` where `EventSource` was connecting to `/stream` (non-existent route) instead of `/stream/rbt`, causing all audit rows to disappear on page reload.
- Fixed `dashboard_rbt.html` and `dashboard_scheduling.html` data loss on page reload by adding AJAX session replay (`/api/get_session_data`) on page load with a single bulk DOM insert — all previously processed rows are restored instantly without waiting for SSE.
- Fixed `/api/clear_session` not clearing `scheduling_history`, leaving stale scheduling data in memory.

### Added
- New `GET /api/get_session_data` Flask endpoint that returns current session items (`{items, total_rows, status, session_index}`) for either `rbt` (default) or `scheduling` (`?type=scheduling`). Allows dashboards to replay session state on page load without re-streaming SSE history.
- `/stream/rbt` and `/stream/scheduling` now accept an optional `?from=N` query parameter so the SSE stream starts from index N in history — dashboards use this after the AJAX replay to receive only NEW events and avoid duplicate rows.

### Performance
- Replaced per-row `insertAdjacentHTML` + immediate `filterTable()` in `dashboard_rbt.html` with a `pendingRows` batch queue flushed via `requestAnimationFrame`. One DOM write and one filter pass per animation frame instead of one per SSE message, dramatically reducing layout thrash with large result sets.
- Scheduling dashboard rows refactored into a shared `buildSchedRow()` helper used by both AJAX replay and live SSE updates, eliminating duplicate HTML-building code.

## [2026-03-15]
### Added
- Added `import ssl` and `ssl._create_default_https_context = ssl._create_unverified_context` to system initialization block so Chrome/ChromeDriver downloads succeed in environments with SSL certificate verification issues
- New `last_completion_date` field in `/api/get_status` — queries the database to confirm when the most recent audit actually completed with data (vs `last_run_date` which only means the bot was triggered)
- New `/api/schedule_check` endpoint that queries `audit_history.db` to check if today's audit has already completed for the current logical date
- Smart scheduler in `audit_ui.html` that checks the database before triggering — skips runs when data already exists
- "Repeat Daily" toggle for true recurring scheduling
- Schedule state persisted to `localStorage` (survives page refresh/close)
- Live audit status indicator in scheduler panel showing DB state on page load
- Watchdog `check_audit_exists()` helper for direct SQLite verification
- Watchdog Phase 4: Auto-run scheduling that checks the DB after 10:30 PM and triggers `--auto` if no audit data exists for the logical date
- Watchdog `get_time_until_target()` helper for human-readable sleep countdowns
- Watchdog now logs `[SCHEDULER] Audit for {date} already completed. Sleeping for Xh Ym until MM/DD HH:MM PM.` when audit data exists before target time

### Changed
- Upgraded Automation Scheduler (Section 3) from simple countdown to database-aware smart scheduler
- `audit_watchdog.py` now includes schedule-aware auto-run logic with duplicate trigger prevention
- Watchdog heartbeat log now includes `Last Completion` date from the new `/api/get_status` field
- Initialized `is_bot_busy = False` at top of while loop for safe Phase 4 access

## [2026-03-13]
### Added
- Created `GLOBAL_LOG_BUFFER` and `global_log()` helper to capture initialization events before the main `UnifiedAuditController` is fully instantiated.
- Updated early `print()` statements across system initialization (e.g., driver updates, config loading, watchdog startups, cloudflare tunnel startup) to use `global_log()` so they stream to the web UI Logs tab.
- Added a new `bcba_ids` textarea in the "Custom Run" modal to allow pasting CentralReach billing IDs.
- Added a "Upload File" feature to the BCBA custom run modal to populate the billing IDs from a `.txt` or `.csv` file.
- `api_start_all` route now handles custom `bcba_ids`, writing them to `audit_queue.json` to bypass standard scraping.
- Re-architected `dashboard_bcba.html` and `dashboard_rbt.html` to be full-width, removing the left-hand sidebars.
- Made the terminal log view resizable by adding a drag-handle (resizer) to its top edge.
- Added a `[X]` hide button to the terminal log view.

### Fixed
- Fixed a bug where `cmd /c` in `audit_watchdog.py` would close the console window on error. Replaced with `cmd /k` to keep the window open for debugging.
- Fixed a NameError on startup caused by calling `global_log` before it was defined.
- Fixed Javascript Syntax/ReferenceErrors caused by unescaped newlines in dynamically rendered HTML strings.
- Fixed an issue where the scheduler's sleep countdown was printing to console but not streaming to the UI logs.
- Fixed a SyntaxError in `audit_all_cpt_codes.py` missing a newline between the scheduler and tunnel functions.