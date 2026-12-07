@echo off
REM ===== AGRI SHOP - one-click start for Windows =====
cd /d "%~dp0"
if not exist venv (
  echo Creating virtual environment - first time only...
  python -m venv venv
)
call venv\Scripts\activate
echo Installing packages - the first time takes a few minutes...
pip install -r requirements.txt
python backend\app.py
pause
