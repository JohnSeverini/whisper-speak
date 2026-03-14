@echo off
cd /d "%~dp0"

echo ============================================
echo   Whisper Speak — Setup
echo ============================================
echo.

:: Check for Python
python --version >nul 2>&1
if not errorlevel 1 goto :has_python

echo Python is not installed. Downloading now...
echo.
curl -L -o "%TEMP%\python-installer.exe" https://www.python.org/ftp/python/3.11.9/python-3.11.9-amd64.exe
if errorlevel 1 (
    echo.
    echo Failed to download. Check your internet and try again.
    pause
    exit /b 1
)
echo Installing Python (click Yes if prompted)...
"%TEMP%\python-installer.exe" /quiet InstallAllUsers=1 PrependPath=1 Include_pip=1 Include_tcltk=1
del "%TEMP%\python-installer.exe" >nul 2>&1
set "PATH=C:\Program Files\Python311;C:\Program Files\Python311\Scripts;%PATH%"

:has_python
python "%~dp0setup_helper.py"
pause
