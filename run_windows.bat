@echo off
chcp 65001 >nul
REM ===== AGRI SHOP - one-click start for Windows =====
cd /d "%~dp0"
where python >nul 2>nul
if errorlevel 1 (
  echo.
  echo  Python is not installed, or "Add Python to PATH" was not ticked.
  echo  Install Python 3.11 or newer from https://www.python.org/downloads/ and tick "Add Python to PATH".
  pause
  exit /b 1
)
if not exist .env (
  copy .env.example .env >nul
  echo.
  echo  A settings file called .env was created for you.
  echo  Notepad will open it now: type your MySQL password after DB_PASSWORD=  then save and close Notepad.
  echo  Then double-click run_windows.bat again.
  notepad .env
  pause
  exit /b 0
)
if not exist venv (
  echo Creating virtual environment - first time only...
  python -m venv venv
)
call venv\Scripts\activate
echo Installing packages - the first time takes a few minutes...
python -m pip install -q -r requirements.txt
if errorlevel 1 (
  echo Package installation failed. Check your internet connection and run this file again.
  pause
  exit /b 1
)
python database\check_connection.py --create
if errorlevel 1 (
  pause
  exit /b 1
)
python backend\app.py
pause
