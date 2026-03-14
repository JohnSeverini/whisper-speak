@echo off
cd /d "%~dp0"

python --version >nul 2>&1
if errorlevel 1 (
    echo Python not found — nothing to uninstall.
    pause
    exit /b 0
)

start "" pythonw "%~dp0uninstall_helper.py"
