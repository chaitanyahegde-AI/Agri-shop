"""Small helpers for the MySQL database: create the database if it does not exist yet,
and turn MySQL error codes into plain-language advice."""
import re

from sqlalchemy.engine import make_url

SAFE_NAME = re.compile(r"^[A-Za-z0-9_]{1,64}$")


def is_mysql(url):
    return make_url(url).get_backend_name() == "mysql"


def server_params(url):
    """Connection settings for PyMySQL taken from the SQLAlchemy URL (without the database name)."""
    u = make_url(url)
    return {"host": u.host or "localhost", "port": int(u.port or 3306), "user": u.username or "root",
            "password": u.password or "", "charset": "utf8mb4", "connect_timeout": 5}


def ensure_mysql_database(url):
    """CREATE DATABASE IF NOT EXISTS for the database named in the URL. Returns True if it was created."""
    if not is_mysql(url):
        return False
    import pymysql
    name = make_url(url).database or "agri_shop"
    if not SAFE_NAME.match(name):
        raise ValueError(f"DB_NAME '{name}' may only contain letters, numbers and _")
    conn = pymysql.connect(**server_params(url))
    try:
        with conn.cursor() as cur:
            cur.execute("SELECT 1 FROM INFORMATION_SCHEMA.SCHEMATA WHERE SCHEMA_NAME = %s", (name,))
            if cur.fetchone():
                return False
            cur.execute(f"CREATE DATABASE `{name}` CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci")
            return True
    finally:
        conn.close()


def explain_error(e, host="localhost", port=3306, user="root", database="agri_shop"):
    """Plain-language explanation and fix for the usual MySQL connection problems."""
    text = str(e)
    code = None
    args = getattr(getattr(e, "orig", e), "args", ())
    if args and isinstance(args[0], int):
        code = args[0]
    if "cryptography" in text:
        return ("Python is missing the 'cryptography' package that MySQL 8 needs for passwords.",
                "Run:  pip install cryptography")
    if code == 2003 or "Can't connect" in text or "Connection refused" in text:
        return (f"Cannot reach a MySQL server at {host}:{port}. MySQL is not running, or it uses another port.",
                "Windows: press Win+R, type services.msc, find 'MySQL80' and click Start.  "
                "Mac: System Settings -> MySQL -> Start MySQL Server.  "
                "Linux: sudo systemctl start mysql.  "
                "If you chose another port while installing, put it in DB_PORT in the .env file.")
    if code == 1045 or "Access denied" in text:
        return (f"MySQL refused the user name or password (user '{user}').",
                "Open the .env file and check DB_USER and DB_PASSWORD. They must be exactly what you typed "
                "when installing MySQL (or when you created the user). Passwords are case-sensitive; "
                "do not put quotes or spaces around the password.")
    if code == 1049 or "Unknown database" in text:
        return (f"The database '{database}' does not exist yet.",
                "Run:  python database/check_connection.py --create   (or just start the app - it creates it), "
                "or in MySQL Workbench run:  CREATE DATABASE agri_shop;")
    if code in (1044, 1142):
        return (f"User '{user}' is not allowed to use the database '{database}'.",
                f"In MySQL Workbench (as root) run:  GRANT ALL PRIVILEGES ON {database}.* TO '{user}'@'localhost';")
    if code == 1251 or "authentication plugin" in text.lower():
        return ("The MySQL password type is not supported by this Python driver.",
                "Run:  pip install --upgrade PyMySQL cryptography")
    return ("Unexpected database error: " + text.splitlines()[0][:300], "See docs/DATABASE.md -> 'Common problems'.")
