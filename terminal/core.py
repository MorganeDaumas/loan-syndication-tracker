"""Core plumbing: async HTTP client with retry/backoff and per-host rate limiting,
an in-memory TTL cache with single-flight + stale-on-error, and provider health tracking."""
from __future__ import annotations

import asyncio
import logging
import time
from dataclasses import dataclass, field
from typing import Any, Awaitable, Callable
from urllib.parse import urlparse

import httpx

from . import db
from .config import USER_AGENT

log = logging.getLogger("mt")


# ---------------------------------------------------------------- provider health

@dataclass
class ProviderHealth:
    name: str
    label: str
    url: str = ""
    ok_count: int = 0
    err_count: int = 0
    consecutive_errors: int = 0
    last_ok: float | None = None
    last_error: str | None = None
    last_error_at: float | None = None
    cooldown_until: float = 0.0

    def as_dict(self) -> dict:
        status = "ok"
        if self.consecutive_errors >= 3:
            status = "down"
        elif self.consecutive_errors > 0:
            status = "degraded"
        elif self.last_ok is None:
            status = "idle"
        return {
            "name": self.name, "label": self.label, "url": self.url, "status": status,
            "ok_count": self.ok_count, "err_count": self.err_count,
            "last_ok": self.last_ok, "last_error": self.last_error,
            "last_error_at": self.last_error_at,
            "cooldown_until": self.cooldown_until if self.cooldown_until > time.time() else None,
        }


PROVIDERS: dict[str, ProviderHealth] = {}


def provider(name: str, label: str = "", url: str = "") -> ProviderHealth:
    if name not in PROVIDERS:
        PROVIDERS[name] = ProviderHealth(name=name, label=label or name, url=url)
    return PROVIDERS[name]


def mark_ok(name: str) -> None:
    p = provider(name)
    p.ok_count += 1
    p.consecutive_errors = 0
    p.last_ok = time.time()


def mark_err(name: str, err: str, cooldown: float = 0.0) -> None:
    p = provider(name)
    p.err_count += 1
    p.consecutive_errors += 1
    p.last_error = err[:300]
    p.last_error_at = time.time()
    if not cooldown and p.consecutive_errors >= 3:
        cooldown = min(30 * (p.consecutive_errors - 2), 300)   # progressive back-off when a source is down
    if cooldown:
        p.cooldown_until = max(p.cooldown_until, time.time() + cooldown)
    log.warning("provider %s error: %s", name, err[:300])


def in_cooldown(name: str) -> bool:
    return provider(name).cooldown_until > time.time()


class ProviderError(Exception):
    pass


class NotFound(ProviderError):
    """The provider answered, but the requested resource does not exist."""


# ---------------------------------------------------------------- HTTP

_client: httpx.AsyncClient | None = None
_cc_session = None          # curl_cffi AsyncSession (browser TLS fingerprint)
_host_locks: dict[str, asyncio.Lock] = {}
_host_last: dict[str, float] = {}
# Minimum spacing between requests per host (seconds) – polite rate limiting.
HOST_MIN_INTERVAL = {
    "api.coingecko.com": 2.5,
    "fred.stlouisfed.org": 0.25,
    "api.stlouisfed.org": 0.55,     # 120 req/min hard limit
    "alfred.stlouisfed.org": 0.5,
    "www.bankofengland.co.uk": 1.0,
    "nfs.faireconomy.media": 5.0,
    "sdmx.oecd.org": 1.5,
}


def client() -> httpx.AsyncClient:
    global _client
    if _client is None:
        _client = httpx.AsyncClient(
            timeout=httpx.Timeout(20.0, connect=10.0),
            follow_redirects=True,
            headers={"User-Agent": USER_AGENT, "Accept": "*/*",
                     "Accept-Language": "en-US,en;q=0.9"},
            limits=httpx.Limits(max_connections=20, max_keepalive_connections=10),
        )
    return _client


def cc_session():
    """Some public sites (e.g. FRED) tarpit non-browser TLS clients. curl_cffi reproduces a
    standard Chrome TLS handshake, which is what the FRED website itself expects."""
    global _cc_session
    if _cc_session is None:
        from curl_cffi.requests import AsyncSession
        _cc_session = AsyncSession(impersonate="chrome", timeout=25, max_clients=12)
    return _cc_session


async def close_client() -> None:
    global _client, _cc_session
    if _client is not None:
        await _client.aclose()
        _client = None
    if _cc_session is not None:
        try:
            await _cc_session.close()
        except Exception:
            pass
        _cc_session = None


class _Resp:
    def __init__(self, status: int, headers, content: bytes, encoding: str | None = None):
        self.status_code = status
        self.headers = headers
        self.content = content
        self._enc = encoding

    @property
    def text(self) -> str:
        try:
            return self.content.decode(self._enc or "utf-8")
        except (UnicodeDecodeError, LookupError):
            return self.content.decode("utf-8", "replace")

    def json(self):
        import json as _json
        return _json.loads(self.content)


async def _do_get(url, params, headers, timeout) -> _Resp:
    s = cc_session()
    r = await s.get(url, params=params, headers=headers, timeout=timeout or 25, allow_redirects=True)
    return _Resp(r.status_code, r.headers, r.content, r.encoding)


async def _respect_rate(host: str) -> None:
    gap = HOST_MIN_INTERVAL.get(host)
    if not gap:
        return
    lock = _host_locks.setdefault(host, asyncio.Lock())
    async with lock:
        wait = _host_last.get(host, 0) + gap - time.monotonic()
        if wait > 0:
            await asyncio.sleep(wait)
        _host_last[host] = time.monotonic()


async def http_get(url: str, *, provider_name: str, params: dict | None = None,
                   headers: dict | None = None, retries: int = 2, timeout: float | None = None,
                   expect: str = "text", not_found_codes: tuple = (404,)) -> Any:
    """GET with retries/backoff. Marks provider health. expect: text|json|bytes."""
    if in_cooldown(provider_name):
        raise ProviderError(f"{provider_name} cooling down after repeated errors")
    host = urlparse(url).hostname or ""
    last_exc: Exception | None = None
    for attempt in range(retries + 1):
        await _respect_rate(host)
        try:
            try:
                r = await _do_get(url, params, headers, timeout)
            except Exception as ce:  # curl errors (timeouts, DNS, TLS)
                raise httpx.TransportError(str(ce)[:200]) from ce
            if r.status_code == 429:
                ra = r.headers.get("Retry-After")
                delay = float(ra) if ra and ra.isdigit() else 5.0 * (attempt + 1)
                last_exc = ProviderError(f"HTTP 429 rate limited by {host}")
                if attempt < retries:
                    await asyncio.sleep(min(delay, 20))
                    continue
                mark_err(provider_name, str(last_exc), cooldown=60)
                raise last_exc
            if r.status_code >= 500:
                last_exc = ProviderError(f"HTTP {r.status_code} from {host}")
                if attempt < retries:
                    await asyncio.sleep(1.5 * (attempt + 1))
                    continue
                raise last_exc
            if r.status_code in not_found_codes:
                # a missing resource (unknown series / no data yet) is not a provider outage
                raise NotFound(f"HTTP {r.status_code} (not found) from {host}")
            if r.status_code >= 400:
                raise ProviderError(f"HTTP {r.status_code} from {host}: {r.text[:160]}")
            mark_ok(provider_name)
            if expect == "json":
                return r.json()
            if expect == "bytes":
                return r.content
            return r.text
        except (httpx.TimeoutException, httpx.TransportError) as e:
            last_exc = ProviderError(f"{type(e).__name__} contacting {host}")
            if attempt < retries:
                await asyncio.sleep(1.0 * (attempt + 1))
                continue
        except NotFound:
            raise
        except ProviderError as e:
            last_exc = e
            break
        except ValueError as e:   # JSON decode
            last_exc = ProviderError(f"Bad payload from {host}: {e}")
            break
    mark_err(provider_name, str(last_exc))
    raise last_exc or ProviderError("unknown error")


# ---------------------------------------------------------------- cache

@dataclass
class Entry:
    value: Any
    fetched_at: float
    error: str | None = None
    failed_at: float = 0.0


_mem: dict[str, Entry] = {}
_inflight: dict[str, asyncio.Future] = {}
RETRY_AFTER_FAILURE = 30.0   # seconds before retrying a failed fetch


async def cached(key: str, ttl: float, fetch: Callable[[], Awaitable[Any]], *,
                 persist: bool = False, stale_ttl: float = 14 * 86400) -> Entry:
    """Return a cached value if fresh; otherwise fetch (single-flight). On fetch failure,
    serve the last good value (memory or SQLite) flagged with `error` instead of raising,
    so the UI can show the value as stale with a warning instead of inventing anything."""
    now = time.time()
    e = _mem.get(key)
    if e is None and persist:
        row = db.cache_get(key)
        if row is not None:
            e = Entry(row[0], row[1])
            _mem[key] = e
    if e is not None:
        if e.error is None and now - e.fetched_at < ttl:
            return e
        if e.error is not None and now - e.failed_at < min(ttl, RETRY_AFTER_FAILURE):
            return e
    if key in _inflight:
        return await asyncio.shield(_inflight[key])

    loop = asyncio.get_running_loop()
    fut: asyncio.Future = loop.create_future()
    _inflight[key] = fut
    try:
        try:
            val = await fetch()
            ent = Entry(val, time.time())
            if persist:
                try:
                    db.cache_put(key, val, ent.fetched_at)
                except Exception as pe:  # never fail a request because of cache persistence
                    log.warning("cache persist failed for %s: %s", key, pe)
        except Exception as ex:
            msg = str(ex) or type(ex).__name__
            log.warning("fetch %s failed: %s", key, msg[:200])
            prev = _mem.get(key)
            if prev is not None and prev.value is not None and time.time() - prev.fetched_at < stale_ttl:
                ent = Entry(prev.value, prev.fetched_at, error=msg, failed_at=time.time())
            else:
                ent = Entry(None, 0, error=msg, failed_at=time.time())
        _mem[key] = ent
        fut.set_result(ent)
        return ent
    finally:
        _inflight.pop(key, None)


def peek(key: str) -> Entry | None:
    return _mem.get(key)


def put(key: str, value: Any) -> None:
    _mem[key] = Entry(value, time.time())


def envelope(entry: Entry, **meta) -> dict:
    """Standard API envelope carrying provenance and staleness."""
    return {"data": entry.value, "fetched_at": entry.fetched_at or None,
            "stale": entry.error is not None and entry.value is not None,
            "error": entry.error, **meta}
