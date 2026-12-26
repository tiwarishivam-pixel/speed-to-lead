from __future__ import annotations

import json
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone
from typing import Any, Iterator

from .config import DATA_DIR, db_path

IST_OFFSET_LABEL = "Asia/Kolkata"


def utcnow() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def connect() -> sqlite3.Connection:
    path = db_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(path, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    conn.execute("PRAGMA journal_mode = WAL")
    return conn


@contextmanager
def db() -> Iterator[sqlite3.Connection]:
    conn = connect()
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def row_to_dict(row: sqlite3.Row | None) -> dict[str, Any] | None:
    if row is None:
        return None
    return {key: row[key] for key in row.keys()}


def rows_to_dicts(rows: list[sqlite3.Row]) -> list[dict[str, Any]]:
    return [row_to_dict(row) or {} for row in rows]


def _columns(conn: sqlite3.Connection, table: str) -> set[str]:
    return {row[1] for row in conn.execute(f"PRAGMA table_info({table})").fetchall()}


def init_schema(conn: sqlite3.Connection) -> None:
    conn.executescript(
        """
        CREATE TABLE IF NOT EXISTS business_settings (
            id INTEGER PRIMARY KEY CHECK (id = 1),
            clinic_name TEXT NOT NULL,
            city TEXT NOT NULL,
            timezone TEXT NOT NULL,
            phone TEXT,
            address TEXT,
            hours_json TEXT NOT NULL,
            services_json TEXT NOT NULL,
            faq_json TEXT,
            greeting_template TEXT NOT NULL,
            slot_minutes INTEGER NOT NULL DEFAULT 30,
            updated_at TEXT NOT NULL
        );

        CREATE TABLE IF NOT EXISTS leads (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            phone TEXT NOT NULL UNIQUE,
            name TEXT,
            channel TEXT NOT NULL DEFAULT 'sms',
            status TEXT NOT NULL DEFAULT 'Contacted',
            service_needed TEXT,
            booking_time TEXT,
            offered_slots_json TEXT,
            first_response_at TEXT,
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL
        );

        CREATE TABLE IF NOT EXISTS messages (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            lead_id INTEGER NOT NULL,
            role TEXT NOT NULL,
            content TEXT NOT NULL,
            graph_trace_json TEXT,
            timestamp TEXT NOT NULL,
            FOREIGN KEY (lead_id) REFERENCES leads(id) ON DELETE CASCADE
        );

        CREATE TABLE IF NOT EXISTS bookings (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            lead_id INTEGER NOT NULL UNIQUE,
            slot_time TEXT NOT NULL UNIQUE,
            service TEXT,
            notes TEXT,
            created_at TEXT NOT NULL,
            FOREIGN KEY (lead_id) REFERENCES leads(id) ON DELETE CASCADE
        );

        CREATE INDEX IF NOT EXISTS idx_messages_lead ON messages(lead_id, timestamp);
        CREATE INDEX IF NOT EXISTS idx_bookings_slot ON bookings(slot_time);
        CREATE INDEX IF NOT EXISTS idx_leads_status ON leads(status);
        """
    )
    migrate(conn)


def migrate(conn: sqlite3.Connection) -> None:
    settings_cols = _columns(conn, "business_settings")
    if settings_cols and "faq_json" not in settings_cols:
        conn.execute("ALTER TABLE business_settings ADD COLUMN faq_json TEXT")

    # Keep the newest booking if an older database allowed duplicates.
    conn.execute(
        """
        DELETE FROM bookings
        WHERE id NOT IN (
            SELECT MAX(id) FROM bookings GROUP BY slot_time
        )
        """
    )
    conn.execute(
        """
        DELETE FROM bookings
        WHERE id NOT IN (
            SELECT MAX(id) FROM bookings GROUP BY lead_id
        )
        """
    )
    conn.execute("CREATE UNIQUE INDEX IF NOT EXISTS idx_bookings_slot_unique ON bookings(slot_time)")
    conn.execute("CREATE UNIQUE INDEX IF NOT EXISTS idx_bookings_lead_unique ON bookings(lead_id)")


def dumps(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False)


def loads(value: str | None, default: Any = None) -> Any:
    if not value:
        return default
    try:
        return json.loads(value)
    except json.JSONDecodeError:
        return default
