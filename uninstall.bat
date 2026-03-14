@echo off
cd /d "%~dp0"

echo ============================================
echo   Whisper Speak — Uninstall
echo ============================================
echo.

python --version >nul 2>&1
if errorlevel 1 (
    echo Python not found — nothing to uninstall.
    pause
    exit /b 0
)

python "%~dp0uninstall_helper.py"
pause
