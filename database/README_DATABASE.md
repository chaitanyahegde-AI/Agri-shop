# Agri Shop — database files (MySQL)

**Full step-by-step guide for beginners:** [docs/DATABASE.md](../docs/DATABASE.md)

| File | What it does |
|---|---|
| `check_connection.py` | `python database/check_connection.py` tests your `.env` settings, the connection, the tables, and insert / read / update / delete and the safety rules. It changes nothing. Add `--create` to create the empty database. |
| `create_app_user.sql` | (Recommended) Creates a MySQL account `agri_app` that can only use `agri_shop`. Change the password inside, then run it as root. |
| `schema.sql` | Creates the `agri_shop` database and its 25 tables with keys, relationships, rules and indexes. ⚠️ Running it again deletes the tables and their data. |
| `seed.sql` | Real data (weekly Agmarknet prices, NASA weather) + sample accounts. About 9 MB: in Workbench use **File → Run SQL Script…** |
| `export_sql.py` | Regenerates `schema.sql` and `seed.sql` from the Python models (for developers). |

You do **not** have to run the SQL files: starting the app (`python backend/app.py`) creates the database, the tables
and loads the data automatically.

Demo logins (only with `DEMO_MODE=true`): admin@agrishop.com / admin123 · farmer1@agrishop.com / farmer123 ·
customer@agrishop.com / customer123
