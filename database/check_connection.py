"""
AGRI SHOP - database check.  Run from the project folder:

    python database/check_connection.py            check settings, connection, tables and every kind of operation
    python database/check_connection.py --create   also create the empty 'agri_shop' database if it is missing

It reads the same .env file as the app. Nothing is changed in your data: the test rows are written inside a
transaction and rolled back at the end.
"""
import os
import sys
from datetime import date

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
sys.path.insert(0, os.path.join(ROOT, "backend"))
sys.path.insert(0, ROOT)

OK, BAD, INFO = "  [ OK ]", "  [FAIL]", "  [ .. ]"


def say(tag, msg):
    print(f"{tag} {msg}")


def stop(problem, fix):
    print()
    say(BAD, problem)
    print("         How to fix: " + fix)
    print("\n  Fix the problem above and run this check again.\n")
    sys.exit(1)


def main():
    print("\n=== AGRI SHOP database check ===\n")
    env_path = os.path.join(ROOT, ".env")
    if os.path.exists(env_path):
        say(OK, ".env file found")
    else:
        stop("There is no .env file in the project folder.",
             "Copy .env.example to a new file named .env and put your MySQL password in DB_PASSWORD.")

    from config import Config
    from sqlalchemy import create_engine, inspect, text, select, func
    from sqlalchemy.engine import make_url
    from sqlalchemy.exc import IntegrityError, OperationalError
    from utils.db_setup import is_mysql, server_params, ensure_mysql_database, explain_error

    url = Config.SQLALCHEMY_DATABASE_URI
    u = make_url(url)
    if not is_mysql(url):
        say(INFO, f"DATABASE_URL is set, so the app uses {u.get_backend_name()} ({u.database}), not MySQL.")
        say(INFO, "Remove the DATABASE_URL line from .env to use MySQL.")
    else:
        say(INFO, f"MySQL settings from .env: user={u.username}  host={u.host}  port={u.port or 3306}  "
                  f"database={u.database}  password={'(set)' if u.password else '(EMPTY!)'}")
        if not u.password:
            say(INFO, "DB_PASSWORD is empty. That only works if your MySQL user has no password.")
        if Config.SECRET_KEY.startswith("change-") or Config.JWT_SECRET_KEY.startswith("change-"):
            say(INFO, "SECRET_KEY / JWT_SECRET_KEY still have the example values - change them before real use.")

        # 1. can we reach the server and log in?
        import pymysql
        try:
            conn = pymysql.connect(**server_params(url))
        except Exception as e:  # noqa: BLE001
            stop(*explain_error(e, u.host, u.port or 3306, u.username, u.database))
        with conn.cursor() as cur:
            cur.execute("SELECT VERSION()")
            version = cur.fetchone()[0]
            cur.execute("SELECT 1 FROM INFORMATION_SCHEMA.SCHEMATA WHERE SCHEMA_NAME=%s", (u.database,))
            exists = cur.fetchone() is not None
        conn.close()
        say(OK, f"Connected to the MySQL server (version {version}) as '{u.username}'")
        major = int(version.split(".")[0])
        if "MariaDB" not in version and major < 8:
            say(INFO, "MySQL 8.0 or newer is recommended (older versions ignore CHECK constraints).")

        # 2. does the database exist?
        if not exists:
            if "--create" in sys.argv:
                try:
                    ensure_mysql_database(url)
                except Exception as e:  # noqa: BLE001
                    stop(*explain_error(e, u.host, u.port or 3306, u.username, u.database))
                say(OK, f"Created the database '{u.database}'")
            else:
                stop(f"The database '{u.database}' does not exist yet.",
                     "Run:  python database/check_connection.py --create   or start the app once "
                     "(python backend/app.py) - it creates the database, the tables and loads the data.")
        else:
            say(OK, f"Database '{u.database}' exists")

    engine = create_engine(url, pool_pre_ping=True)
    try:
        with engine.connect() as c:
            c.execute(text("SELECT 1"))
    except OperationalError as e:
        stop(*explain_error(e, u.host, u.port or 3306, u.username, u.database))

    # 3. tables and data
    import models  # noqa: F401  (registers every table)
    from extensions import db
    expected = sorted(db.metadata.tables)
    present = set(inspect(engine).get_table_names())
    missing = [t for t in expected if t not in present]
    if len(missing) == len(expected):
        say(INFO, "No tables yet. Start the app once (python backend/app.py): it creates all "
                  f"{len(expected)} tables and loads the market data. Or run database/schema.sql + seed.sql.")
        print("\n  Connection is fine. Tables will be created when you start the app.\n")
        return
    if missing:
        say(INFO, f"Missing tables: {', '.join(missing)} - start the app once and they will be created.")
    else:
        say(OK, f"All {len(expected)} tables are present")

    from models import User, Farmer, MarketPrice, WeatherData, Product, Order, STATE_MARKET
    with engine.connect() as c:
        def count(table, *where):
            q = select(func.count()).select_from(table)
            for w in where:
                q = q.where(w)
            return c.execute(q).scalar()
        users = count(User.__table__)
        n_state = count(MarketPrice.__table__, MarketPrice.__table__.c.market == STATE_MARKET)
        n_mandi = count(MarketPrice.__table__, MarketPrice.__table__.c.market != STATE_MARKET)
        n_weather = count(WeatherData.__table__)
        latest = c.execute(select(func.max(MarketPrice.__table__.c.date))).scalar()
        say(OK if users else INFO, f"users: {users}   products: {count(Product.__table__)}   "
                                   f"orders: {count(Order.__table__)}")
        say(OK if n_state else BAD, f"market prices: {n_state:,} state-average weeks + {n_mandi:,} mandi weeks"
                                    + (f", newest week {latest}" if latest else ""))
        say(OK if n_weather else BAD, f"weather: {n_weather:,} days")
        if not n_state:
            say(INFO, "No market prices: start the app once, or run:  python backend/seed.py --load-market-data")

    # 4. every kind of operation, inside a transaction that is rolled back
    say(INFO, "Testing insert / read / join / update / delete and the safety rules (nothing is kept)...")
    users_t, farmers_t, prices_t = User.__table__, Farmer.__table__, MarketPrice.__table__
    with engine.connect() as c:
        trans = c.begin()
        try:
            email = "connection-test@agrishop.invalid"
            uid = c.execute(users_t.insert().values(name="Connection Test", email=email, password_hash="x",
                                                    role="farmer", status="active")).inserted_primary_key[0]
            c.execute(farmers_t.insert().values(user_id=uid, district="Kolar", state="Karnataka"))
            row = c.execute(select(users_t.c.name, farmers_t.c.district)
                            .join(farmers_t, farmers_t.c.user_id == users_t.c.user_id)
                            .where(users_t.c.user_id == uid)).one()
            assert row == ("Connection Test", "Kolar")
            say(OK, "INSERT and SELECT with JOIN")
            c.execute(users_t.update().where(users_t.c.user_id == uid).values(status="suspended"))
            assert c.execute(select(users_t.c.status).where(users_t.c.user_id == uid)).scalar() == "suspended"
            say(OK, "UPDATE")

            def must_fail(label, stmt):
                sp = c.begin_nested()
                try:
                    c.execute(stmt)
                except IntegrityError:
                    sp.rollback()
                    say(OK, label)
                    return
                except OperationalError as e:      # MySQL reports CHECK violations as error 3819
                    sp.rollback()
                    if "3819" in str(e) or "CONSTRAINT" in str(e).upper():
                        say(OK, label)
                        return
                    raise
                sp.rollback()
                say(BAD, label + " - the database accepted bad data")

            must_fail("Unique rule: the same e-mail cannot be registered twice",
                      users_t.insert().values(name="Dup", email=email, password_hash="x", role="farmer"))
            must_fail("Relationship rule: a farmer must belong to an existing user",
                      farmers_t.insert().values(user_id=999999999, state="Karnataka"))
            must_fail("Check rule: a role must be admin, farmer or customer",
                      users_t.insert().values(name="Bad", email="bad-role@agrishop.invalid", password_hash="x",
                                              role="king"))
            must_fail("Check rule: a market price must be above zero",
                      prices_t.insert().values(crop="Tomato", market="Test", location="Karnataka", price=-5,
                                               date=date(2000, 1, 3)))
            c.execute(farmers_t.delete().where(farmers_t.c.user_id == uid))
            c.execute(users_t.delete().where(users_t.c.user_id == uid))
            assert c.execute(select(func.count()).select_from(users_t).where(users_t.c.email == email)).scalar() == 0
            say(OK, "DELETE")
        finally:
            trans.rollback()
    print("\n  All checks passed. Start the app with:  python backend/app.py\n")


if __name__ == "__main__":
    main()
