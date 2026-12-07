# Setup (short version for developers)

The full beginner steps are in the main **[README.md](../README.md)**, and the MySQL guide is in **[DATABASE.md](DATABASE.md)**.

1. Install Python 3.11–3.13 and MySQL 8.4 LTS (+ MySQL Workbench).
2. `cp .env.example .env` and set `DB_USER`, `DB_PASSWORD`, `SECRET_KEY`, `JWT_SECRET_KEY`.
3. `pip install -r requirements.txt`
4. `python database/check_connection.py --create`
5. `python backend/app.py` → <http://localhost:5000>. On the first start it creates the 25 tables and loads the data.

Developer commands
```
python backend/app.py                    # run (HOST / PORT from .env)
python database/check_connection.py      # test the .env settings, the connection and every kind of DB operation
python -m pytest tests -v                # tests on a temporary SQLite database
TEST_DATABASE_URL="mysql+pymysql://root:PW@localhost:3306/agri_shop_test" python -m pytest tests -v   # same tests on MySQL
python datasets/build_datasets.py        # rebuild the price + weather datasets from the pinned public sources
python ai_engine/train_all.py            # retrain the price + supply models (~1 min)
python datasets/update_prices.py         # add the newest mandi prices from data.gov.in (needs DATA_GOV_IN_API_KEY)
python datasets/download_plantvillage.py # leaf photos for retraining the leaf model
python ai_engine/crop_detection/train.py # retrain the leaf model (needs requirements-dl.txt)
python backend/seed.py --reset           # wipe the database and reload data (+ sample data if DEMO_MODE=true)
python database/export_sql.py            # regenerate database/schema.sql + seed.sql from the models
```

Production notes
- Set `DEMO_MODE=false`, use strong `SECRET_KEY` / `JWT_SECRET_KEY` / `ADMIN_PASSWORD`, and use the dedicated
  `agri_app` MySQL account (`database/create_app_user.sql`).
- The built-in server is fine for a college lab or a small pilot. For a public site, put it behind a reverse
  proxy (nginx) with HTTPS.
- Update mandi prices every week (Admin → Market Data or `datasets/update_prices.py` on a schedule). Forecasts
  are refused when a crop's prices are more than 6 weeks old.
