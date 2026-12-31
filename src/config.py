"""Configuration loader for the Dual-Fuel Vehicle Telematics ETL pipeline."""

from dataclasses import dataclass
from pathlib import Path
import os
from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent
load_dotenv(BASE_DIR / ".env")


@dataclass(frozen=True)
class Settings:
    mysql_host: str
    mysql_port: int
    mysql_user: str
    mysql_password: str
    mysql_database: str
    google_spreadsheet_id: str
    google_service_account_path: Path
    smtp_host: str = "smtp.gmail.com"
    smtp_port: int = 587
    smtp_user: str = ""
    smtp_password: str = ""


def _require_env(key: str) -> str:
    value = os.getenv(key, "").strip()
    if not value:
        raise ValueError(f"Missing required environment variable: {key}")
    return value


def load_settings() -> Settings:
    """Validate .env variables and resolve relative credential paths safely."""
    sa_rel_path = _require_env("GOOGLE_SERVICE_ACCOUNT_FILE")
    sa_path = Path(sa_rel_path)
    if not sa_path.is_absolute():
        sa_path = BASE_DIR / sa_path

    if not sa_path.exists():
        raise FileNotFoundError(
            f"Google service account key not found at: {sa_path}"
        )

    return Settings(
        mysql_host=os.getenv("MYSQL_HOST", "127.0.0.1").strip(),
        mysql_port=int(os.getenv("MYSQL_PORT", "3306").strip()),
        mysql_user=_require_env("MYSQL_USER"),
        mysql_password=os.getenv("MYSQL_PASSWORD", ""),
        mysql_database=os.getenv("MYSQL_DATABASE", "vehicle_telematics").strip(),
        google_spreadsheet_id=_require_env("GOOGLE_SPREADSHEET_ID"),
        google_service_account_path=sa_path,
        smtp_host=os.getenv("SMTP_HOST", "smtp.gmail.com").strip(),
        smtp_port=int(os.getenv("SMTP_PORT", "587").strip()),
        smtp_user=os.getenv("SMTP_USER", "").strip(),
        smtp_password=os.getenv("SMTP_PASSWORD", "").replace(" ", "").strip(),
    )
