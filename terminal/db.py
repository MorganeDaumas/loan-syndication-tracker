"""SQLite persistence: watchlists, alerts, settings and a persistent response cache.
SQLite is the right fit for a single-user local workstation: zero setup, one file, ACID."""
from __future__ import annotations

import json
import sqlite3
import threading
import time
from typing import Any

from .config import DB_PATH

_lock = threading.RLock()
_conn = sqlite3.connect(DB_PATH, check_same_thread=False, isolation_level=None)
_conn.row_factory = sqlite3.Row
_conn.execute("PRAGMA journal_mode=WAL")
_conn.execute("PRAGMA synchronous=NORMAL")

SCHEMA = """
CREATE TABLE IF NOT EXISTS cache (
    key TEXT PRIMARY KEY,
    value TEXT NOT NULL,
    fetched_at REAL NOT NULL
);
CREATE TABLE IF NOT EXISTS watchlists (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL,
    position INTEGER NOT NULL DEFAULT 0,
    created_at REAL NOT NULL
);
CREATE TABLE IF NOT EXISTS watchlist_items (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    list_id INTEGER NOT NULL REFERENCES watchlists(id) ON DELETE CASCADE,
    symbol TEXT NOT NULL,
    name TEXT,
    asset_class TEXT,
    position INTEGER NOT NULL DEFAULT 0,
    added_at REAL NOT NULL,
    UNIQUE(list_id, symbol)
);
CREATE TABLE IF NOT EXISTS alerts (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    kind TEXT NOT NULL,            -- price | pct | yield | fx | release
    symbol TEXT NOT NULL,          -- quote symbol, series id, or calendar event key
    label TEXT,
    op TEXT NOT NULL,              -- above | below | abs_pct_ge | before_min
    value REAL NOT NULL,
    active INTEGER NOT NULL DEFAULT 1,
    repeat INTEGER NOT NULL DEFAULT 0,
    note TEXT,
    created_at REAL NOT NULL,
    triggered_at REAL,
    last_value REAL
);
CREATE TABLE IF NOT EXISTS alert_events (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    alert_id INTEGER,
    message TEXT NOT NULL,
    ts REAL NOT NULL,
    seen INTEGER NOT NULL DEFAULT 0
);
CREATE TABLE IF NOT EXISTS settings (
    key TEXT PRIMARY KEY,
    value TEXT NOT NULL
);
"""

with _lock:
    _conn.executescript(SCHEMA)
    _conn.execute("PRAGMA foreign_keys=ON")


def query(sql: str, params: tuple | dict = ()) -> list[dict]:
    with _lock:
        cur = _conn.execute(sql, params)
        return [dict(r) for r in cur.fetchall()]


def execute(sql: str, params: tuple | dict = ()) -> int:
    with _lock:
        cur = _conn.execute(sql, params)
        return cur.lastrowid or cur.rowcount


# ---------- persistent cache ----------

def cache_get(key: str, max_age: float | None = None) -> tuple[Any, float] | None:
    rows = query("SELECT value, fetched_at FROM cache WHERE key=?", (key,))
    if not rows:
        return None
    r = rows[0]
    if max_age is not None and time.time() - r["fetched_at"] > max_age:
        return None
    try:
        return json.loads(r["value"]), r["fetched_at"]
    except Exception:
        return None


def cache_put(key: str, value: Any, fetched_at: float | None = None) -> None:
    execute("INSERT OR REPLACE INTO cache(key, value, fetched_at) VALUES (?,?,?)",
            (key, json.dumps(value, default=str), fetched_at or time.time()))


# ---------- settings ----------

def setting_get(key: str, default: Any = None) -> Any:
    rows = query("SELECT value FROM settings WHERE key=?", (key,))
    if not rows:
        return default
    try:
        return json.loads(rows[0]["value"])
    except Exception:
        return default


def setting_put(key: str, value: Any) -> None:
    execute("INSERT OR REPLACE INTO settings(key, value) VALUES (?,?)", (key, json.dumps(value)))
