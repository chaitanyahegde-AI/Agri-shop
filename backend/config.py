"""App configuration. All secrets come from the .env file (never hard-coded)."""
import os
from datetime import timedelta
from dotenv import load_dotenv

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
ROOT_DIR = os.path.abspath(os.path.join(BASE_DIR, ".."))
load_dotenv(os.path.join(ROOT_DIR, ".env"))


def _db_url():
    url = os.getenv("DATABASE_URL")
    if url:
        if url.startswith("sqlite:///") and not url.startswith("sqlite:////"):
            # make relative sqlite paths relative to the project folder
            url = "sqlite:///" + os.path.join(ROOT_DIR, url[len("sqlite:///"):])
        return url
    user = os.getenv("DB_USER", "root")
    pwd = os.getenv("DB_PASSWORD", "")
    host = os.getenv("DB_HOST", "localhost")
    port = os.getenv("DB_PORT", "3306")
    name = os.getenv("DB_NAME", "agri_shop")
    from urllib.parse import quote_plus
    return f"mysql+pymysql://{user}:{quote_plus(pwd)}@{host}:{port}/{name}?charset=utf8mb4"


class Config:
    SECRET_KEY = os.getenv("SECRET_KEY", "change-me-in-env-file")
    JWT_SECRET_KEY = os.getenv("JWT_SECRET_KEY", "change-me-too-in-env-file")
    JWT_ACCESS_TOKEN_EXPIRES = timedelta(hours=12)
    SQLALCHEMY_DATABASE_URI = _db_url()
    SQLALCHEMY_TRACK_MODIFICATIONS = False
    SQLALCHEMY_ENGINE_OPTIONS = {"pool_pre_ping": True}
    MAX_CONTENT_LENGTH = 5 * 1024 * 1024          # 5 MB upload limit
    UPLOAD_FOLDER = os.path.join(BASE_DIR, "static", "uploads")
    ALLOWED_IMAGE_EXTENSIONS = {"png", "jpg", "jpeg", "webp"}
    SESSION_COOKIE_HTTPONLY = True
    SESSION_COOKIE_SAMESITE = "Lax"
    CORS_ORIGINS = os.getenv("CORS_ORIGINS", "http://localhost:5000,http://127.0.0.1:5000").split(",")
    DEMO_MODE = os.getenv("DEMO_MODE", "true").lower() == "true"
    WEATHER_API_ENABLED = os.getenv("WEATHER_API_ENABLED", "true").lower() == "true"
    PAYMENT_MODE = os.getenv("PAYMENT_MODE", "test")
    PORT = int(os.getenv("PORT", "5000"))
