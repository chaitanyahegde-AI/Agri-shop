#!/bin/bash
# ===== AGRI SHOP - start script for Mac / Linux =====
cd "$(dirname "$0")"
if [ ! -d venv ]; then
  echo "Creating virtual environment (first time only)..."
  python3 -m venv venv
fi
source venv/bin/activate
echo "Installing / checking packages (first time takes a few minutes)..."
pip install -r requirements.txt
python backend/app.py
