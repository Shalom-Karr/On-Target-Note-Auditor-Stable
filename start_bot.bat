@echo off
cd /d "%~dp0"
title Audit Watchdog Service Checker

:: Check if the specific python script is running
wmic process where "name='python.exe' and commandline like '%%audit_watchdog.py%%'" get processid | findstr [0-9] >nul

:: If errorlevel is 0, it is already running.
if %errorlevel%==0 (
    echo ---------------------------------------
    echo Status: ALREADY RUNNING
    echo Action: No action needed. Closing...
    echo ---------------------------------------
    timeout /t 3
    exit
)

:: If we get here, it is NOT running.
echo ---------------------------------------
echo Status: NOT RUNNING
echo Action: Starting Audit Watchdog...
echo ---------------------------------------
start "Audit Watchdog" python audit_watchdog.py