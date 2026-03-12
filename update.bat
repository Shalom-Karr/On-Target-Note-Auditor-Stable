:: This script is called automatically during the daily restart to fetch the latest code.
:: Add your custom update commands here (e.g., pulling from a network drive, git pull, or wget)
@echo off
echo Fetching latest code...
:: Example: copy /Y "Z:\Network\Path\To\Updates\audit_all_cpt_codes.py" "%~dp0"
echo Update complete.
