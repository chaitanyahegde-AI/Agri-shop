#!/bin/bash
# ===== AGRI SHOP - start script for Mac / Linux =====
cd "$(dirname "$0")"
if ! command -v python3 >/dev/null 2>&1; then
  echo "Python 3 is not installed. Install Python 3.11 or newer from https://www.python.org/downloads/"
  exit 1
fi
if [ ! -f .env ]; then
  cp .env.example .env
  echo
  echo "  A settings file called .env was created for you."
  echo "  Open it in a text editor, type your MySQL password after DB_PASSWORD= and save it."
  echo "  Then run ./run_mac_linux.sh again."
  exit 0
fi
if [ ! -d venv ]; then
  echo "Creating virtual environment (first time only)..."
  python3 -m venv venv
fi
source venv/bin/activate
echo "Installing / checking packages (first time takes a few minutes)..."
python -m pip install -q -r requirements.txt || { echo "Package installation failed - check your internet and try again."; exit 1; }
python database/check_connection.py --create || exit 1
python backend/app.py
