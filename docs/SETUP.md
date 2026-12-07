# Setup
See the main **README.md** — it has the full beginner-friendly steps:
1. Install Python 3.10–3.12 and MySQL 8.
2. Run `database/schema.sql` then `database/seed.sql` in MySQL Workbench.
3. Put your MySQL password in `.env`.
4. Double-click `run_windows.bat` (or `./run_mac_linux.sh`) → open http://localhost:5000

Developer commands
```
pip install -r requirements.txt
python backend/app.py                 # run
python -m pytest tests -v             # tests (uses a temporary SQLite DB)
python ai_engine/train_all.py         # retrain ML models
python backend/seed.py --reset        # wipe + reload demo data
python database/export_sql.py         # regenerate schema.sql / seed.sql from the models
```
