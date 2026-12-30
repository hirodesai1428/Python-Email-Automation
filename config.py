import os
from dotenv import load_dotenv

load_dotenv(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".env"))

SENDER_EMAIL = os.getenv("SENDER_EMAIL", "").strip()
SENDER_PASSWORD = os.getenv("SENDER_PASSWORD", "").strip()
SMTP_HOST = os.getenv("SMTP_HOST", "smtp.gmail.com").strip()
SMTP_PORT = int(os.getenv("SMTP_PORT", "587").strip() or "587")

SECRET_KEY = os.getenv("SECRET_KEY") or os.urandom(24)
FLASK_DEBUG = os.getenv("FLASK_DEBUG", "false").lower() == "true"
PORT = int(os.getenv("PORT", "5000"))
MAX_CONTENT_LENGTH = 16 * 1024 * 1024  # 16 MB max combined upload size


def is_email_configured():
    return bool(SENDER_EMAIL and SENDER_PASSWORD and SMTP_HOST and 1 <= SMTP_PORT <= 65535)


def get_config_error():
    if not SENDER_EMAIL or not SENDER_PASSWORD:
        return (
            "Sender credentials are not configured. "
            "Set SENDER_EMAIL and SENDER_PASSWORD in your .env file and restart the app."
        )
    if not SMTP_HOST:
        return "SMTP_HOST is missing in your .env file."
    if not (1 <= SMTP_PORT <= 65535):
        return "SMTP_PORT must be a number between 1 and 65535."
    return None
