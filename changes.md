# Changelog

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