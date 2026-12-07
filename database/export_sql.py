"""
(For developers) Regenerates database/schema.sql and database/seed.sql from the SQLAlchemy models
and the demo data in backend/seed.py, so the SQL files always match the code.

Run from the project root:   python database/export_sql.py
"""
import os
import sys
import tempfile
from datetime import date, datetime

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
tmp_db = os.path.join(tempfile.gettempdir(), "agri_export.db")
if os.path.exists(tmp_db):
    os.remove(tmp_db)
os.environ["DATABASE_URL"] = "sqlite:///" + tmp_db
os.environ["WEATHER_API_ENABLED"] = "false"
os.environ["DEMO_MODE"] = "true"
# never write a real admin password from your .env into a file that goes to GitHub
os.environ["ADMIN_EMAIL"], os.environ["ADMIN_PASSWORD"] = "admin@agrishop.com", "admin123"
sys.path.insert(0, os.path.join(ROOT, "backend"))
sys.path.insert(0, ROOT)

from sqlalchemy.dialects import mysql  # noqa: E402
from sqlalchemy.schema import CreateTable, CreateIndex  # noqa: E402

from app import app  # noqa: E402  (creating the app seeds the temporary database)
from extensions import db  # noqa: E402

HEADER = """-- =============================================================
--  AGRI SHOP - Intelligent Agricultural Marketplace
--  {title}
--  Generated: {ts}
-- =============================================================
"""


def lit(v):
    if v is None:
        return "NULL"
    if isinstance(v, bool):
        return "1" if v else "0"
    if isinstance(v, (int, float)):
        return repr(v)
    if isinstance(v, datetime):
        return "'" + v.strftime("%Y-%m-%d %H:%M:%S") + "'"
    if isinstance(v, date):
        return "'" + v.isoformat() + "'"
    s = str(v).replace("\\", "\\\\").replace("'", "\\'").replace("\n", "\\n").replace("\r", "")
    return "'" + s + "'"


def main():
    tables = db.metadata.sorted_tables
    with app.app_context():
        schema = [HEADER.format(title="DATABASE SCHEMA (MySQL 8)", ts=datetime.now().strftime("%Y-%m-%d %H:%M")),
                  "-- Creates the agri_shop database and its 25 tables with keys, relationships, indexes and rules.",
                  "-- WARNING: running it again DELETES the existing agri_shop tables and their data.",
                  "-- You do not need this file if you let the app create the tables (python backend/app.py).",
                  "",
                  "CREATE DATABASE IF NOT EXISTS agri_shop CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;",
                  "USE agri_shop;", "SET FOREIGN_KEY_CHECKS = 0;", ""]
        for t in reversed(tables):
            schema.append(f"DROP TABLE IF EXISTS `{t.name}`;")
        schema.append("")
        for t in tables:
            ddl = str(CreateTable(t).compile(dialect=mysql.dialect())).strip()
            schema.append(ddl + " ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;\n")
            for ix in t.indexes:
                schema.append(str(CreateIndex(ix).compile(dialect=mysql.dialect())).strip() + ";")
            schema.append("")
        schema.append("SET FOREIGN_KEY_CHECKS = 1;")
        with open(os.path.join(ROOT, "database", "schema.sql"), "w", encoding="utf-8") as f:
            f.write("\n".join(schema) + "\n")

        seed = [HEADER.format(title="DATA (run AFTER schema.sql)", ts=datetime.now().strftime("%Y-%m-%d %H:%M")),
                "-- Real data: weekly Agmarknet mandi prices and NASA POWER weather (see datasets/README.md).",
                "-- Sample data for trying the app (DEMO_MODE): farmers, customers, listings, orders, auctions.",
                "-- Demo logins:  admin@agrishop.com / admin123   farmer1@agrishop.com / farmer123",
                "--               customer@agrishop.com / customer123",
                "-- This file is large: in MySQL Workbench use  File > Run SQL Script...  (do not open it in the editor).",
                "USE agri_shop;", "SET NAMES utf8mb4;", "SET FOREIGN_KEY_CHECKS = 0;", "SET autocommit = 0;", ""]
        for t in tables:
            q = t.select()
            if "source" in t.c:  # sample prices are made by the app at start-up; they don't belong in the file
                q = q.where((t.c.source != "sample") | t.c.source.is_(None))
            rows = db.session.execute(q).fetchall()
            if not rows:
                continue
            cols = ", ".join(f"`{c.name}`" for c in t.columns)
            seed.append(f"-- {t.name}: {len(rows)} rows")
            for i in range(0, len(rows), 500):
                chunk = rows[i:i + 500]
                vals = ",\n".join("(" + ", ".join(lit(v) for v in r) + ")" for r in chunk)
                seed.append(f"INSERT INTO `{t.name}` ({cols}) VALUES\n{vals};")
            seed.append("")
        seed.append("COMMIT;")
        seed.append("SET FOREIGN_KEY_CHECKS = 1;")
        with open(os.path.join(ROOT, "database", "seed.sql"), "w", encoding="utf-8") as f:
            f.write("\n".join(seed) + "\n")
    print("Wrote database/schema.sql and database/seed.sql")


if __name__ == "__main__":
    main()
