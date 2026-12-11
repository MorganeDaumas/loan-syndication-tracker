"""Runtime configuration. Values come from environment variables or the project-level .env file.
Secrets (API keys) are only ever read server-side and never sent to the browser."""
from __future__ import annotations

import os
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BACKEND = ROOT / "backend"
FRONTEND_DIST = ROOT / "frontend" / "dist"
DATA_DIR = ROOT / "data"
LOG_DIR = ROOT / "logs"
DATA_DIR.mkdir(exist_ok=True)
LOG_DIR.mkdir(exist_ok=True)


def _load_dotenv(path: Path) -> None:
    if not path.exists():
        return
    for raw in path.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        k, v = line.split("=", 1)
        k, v = k.strip(), v.strip().strip('"').strip("'")
        if k and k not in os.environ:
            os.environ[k] = v


_load_dotenv(ROOT / ".env")


def env(name: str, default: str = "") -> str:
    return os.environ.get(name, default).strip()


HOST = env("MT_HOST", "127.0.0.1")
PORT = int(env("MT_PORT", "8765"))

# Optional keys. Everything works without them (with documented fallbacks).
FRED_API_KEY = env("FRED_API_KEY")            # unlocks ALFRED vintages + FRED release calendar
COINGECKO_API_KEY = env("COINGECKO_API_KEY")  # free "Demo" key: 100 req/min instead of ~5

# Refresh cadence (seconds) for the background refresher.
QUOTE_REFRESH_SEC = int(env("MT_QUOTE_REFRESH_SEC", "15"))
STOCK_REFRESH_SEC = int(env("MT_STOCK_REFRESH_SEC", "30"))
ENABLE_STREAMING = env("MT_ENABLE_STREAMING", "1") == "1"

DB_PATH = DATA_DIR / "terminal.sqlite3"

USER_AGENT = ("Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 "
              "(KHTML, like Gecko) Chrome/131.0 Safari/537.36")
