from __future__ import annotations

import json
import os
from functools import lru_cache
from pathlib import Path

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parents[2]
BACKEND_DIR = Path(__file__).resolve().parents[1]
DATA_DIR = BACKEND_DIR / "data"

load_dotenv(ROOT / ".env")
load_dotenv(BACKEND_DIR / ".env")


def _clean(value: str | None) -> str:
    return (value or "").strip()


def db_path() -> Path:
    override = _clean(os.getenv("SPEED_TO_LEAD_DB"))
    return Path(override) if override else DATA_DIR / "speed_to_lead.db"


DB_PATH = db_path()


@lru_cache(maxsize=1)
def get_settings() -> "AppSettings":
    return AppSettings()


class AppSettings:
    def __init__(self) -> None:
        self.anthropic_api_key = _clean(os.getenv("ANTHROPIC_API_KEY"))
        self.anthropic_model = _clean(os.getenv("ANTHROPIC_MODEL")) or "claude-3-5-haiku-latest"
        self.twilio_account_sid = _clean(os.getenv("TWILIO_ACCOUNT_SID"))
        self.twilio_auth_token = _clean(os.getenv("TWILIO_AUTH_TOKEN"))
        self.twilio_from_number = _clean(os.getenv("TWILIO_FROM_NUMBER"))
        self.twilio_whatsapp_from = _clean(os.getenv("TWILIO_WHATSAPP_FROM"))
        self.google_calendar_id = _clean(os.getenv("GOOGLE_CALENDAR_ID"))
        self.google_service_account_json = _clean(os.getenv("GOOGLE_SERVICE_ACCOUNT_JSON"))
        self.backend_port = int(os.getenv("BACKEND_PORT") or "8000")
        self.frontend_port = int(os.getenv("FRONTEND_PORT") or "3000")

    @property
    def anthropic_configured(self) -> bool:
        return bool(self.anthropic_api_key)

    @property
    def twilio_configured(self) -> bool:
        return bool(
            self.twilio_account_sid
            and self.twilio_auth_token
            and (self.twilio_from_number or self.twilio_whatsapp_from)
        )

    @property
    def google_calendar_configured(self) -> bool:
        return bool(self.google_calendar_id and self._service_account_info())

    def _service_account_info(self) -> dict | None:
        raw = self.google_service_account_json
        if not raw:
            return None
        if raw.startswith("{"):
            try:
                return json.loads(raw)
            except json.JSONDecodeError:
                return None
        path = Path(raw)
        if path.is_file():
            try:
                return json.loads(path.read_text(encoding="utf-8"))
            except (OSError, json.JSONDecodeError):
                return None
        return None

    def service_account_info(self) -> dict | None:
        return self._service_account_info()

    def reload(self) -> None:
        get_settings.cache_clear()
