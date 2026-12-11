"""Yahoo Finance provider.

Yahoo does not offer a supported public API. We use the same JSON endpoints that the
yfinance library uses (cookie + crumb handshake handled by yfinance's YfData session,
which impersonates a browser via curl_cffi). Treat it as best-effort: requests are batched,
cached and throttled, and every failure is surfaced to the UI instead of being hidden.

Delays: Yahoo reports per-quote `exchangeDataDelayedBy` (minutes) and `quoteSourceName`;
we pass these through so the UI can label each price as real-time or delayed."""
from __future__ import annotations

import asyncio
import base64
import json
import logging
import math
import time
from typing import Any, Callable

from .. import core
from ..universe import NAMES

log = logging.getLogger("mt.yahoo")
PROVIDER = "yahoo"
core.provider(PROVIDER, "Yahoo Finance (unofficial endpoints)", "https://finance.yahoo.com")

Q1 = "https://query1.finance.yahoo.com"
Q2 = "https://query2.finance.yahoo.com"

_yd = None
_sem = asyncio.Semaphore(3)
_last_call = 0.0
_min_gap = 0.35   # seconds between Yahoo calls (polite pacing)
_pace_lock = asyncio.Lock()
_unavailable: dict[str, float] = {}   # symbols Yahoo does not serve -> retry-after timestamp
_v7_off_until = 0.0   # v7 quote API refused (401 crumb) -> use v8 chart fallback until then
_plain = None


def _plain_session():
    """Browser-impersonating session WITHOUT crumb (v8 chart endpoint does not need one)."""
    global _plain
    if _plain is None:
        from curl_cffi import requests as creq
        _plain = creq.Session(impersonate="chrome")
    return _plain


def _reset_session():
    global _yd
    _yd = None
    try:
        from yfinance.data import YfData
        d = YfData()
        for attr in ("_crumb", "_cookie"):
            if hasattr(d, attr):
                setattr(d, attr, None)
        try:
            from yfinance import cache
            cache.get_cookie_cache().store("csrf", None)
            cache.get_cookie_cache().store("basic", None)
        except Exception:
            pass
    except Exception:
        pass


def _session():
    global _yd
    if _yd is None:
        from yfinance.data import YfData
        _yd = YfData()
    return _yd


async def _get_json(url: str, params: dict, plain: bool = False, _retry: bool = True) -> Any:
    global _last_call
    if core.in_cooldown(PROVIDER):
        raise core.ProviderError("Yahoo Finance temporarily unavailable (automatic back-off after repeated errors)")
    async with _sem:
        async with _pace_lock:
            wait = _last_call + _min_gap - time.monotonic()
            if wait > 0:
                await asyncio.sleep(wait)
            _last_call = time.monotonic()
        try:
            if plain:
                def _do():
                    r = _plain_session().get(url, params=params, timeout=10)
                    if r.status_code >= 400:
                        raise RuntimeError(f"HTTP Error {r.status_code}")
                    return r.json()
                data = await asyncio.to_thread(_do)
            else:
                data = await asyncio.to_thread(lambda: _session().get_raw_json(url, params=params, timeout=10))
            core.mark_ok(PROVIDER)
            return data
        except Exception as e:  # curl_cffi HTTPError, JSON errors, ...
            msg = str(e)
            if "401" in msg or "Unauthorized" in msg or "Invalid Crumb" in msg:
                # crumb/cookie rejected: never put the whole provider in cooldown for this
                if _retry and not plain:
                    _reset_session()
                    raise _Auth(msg)
                raise _Auth(msg)
            if "404" in msg:
                raise core.NotFound(f"Yahoo: not found ({url.rsplit('/', 1)[-1][:40]})") from e
            cooldown = 90 if ("429" in msg or "Too Many" in msg) else 0
            core.mark_err(PROVIDER, f"{type(e).__name__}: {msg}", cooldown=cooldown)
            raise core.ProviderError(msg[:200]) from e


class _Auth(core.ProviderError):
    pass


def _num(v) -> float | None:
    if v is None:
        return None
    try:
        f = float(v)
    except (TypeError, ValueError):
        return None
    if math.isnan(f) or math.isinf(f):
        return None
    return f


def _status(q: dict) -> dict:
    """Derive a human-readable data-freshness label for one quote from Yahoo's own metadata."""
    delay = q.get("exchangeDataDelayedBy")
    qt = (q.get("quoteType") or "").upper()
    src = q.get("quoteSourceName") or ""
    state = (q.get("marketState") or "").upper()
    interval = q.get("sourceInterval")
    if qt in ("CURRENCY", "CRYPTOCURRENCY"):
        label, kind = "Real-time (indicative)", "realtime"
    elif "real time" in src.lower() or "realtime" in src.lower():
        label, kind = ("Real-time" if not delay else f"Real-time ({src})"), "realtime"
    elif delay:
        label, kind = f"Delayed {int(delay)} min", "delayed"
    elif "delayed" in src.lower():
        label, kind = (f"Delayed (≤{int(interval)} min)" if interval and interval <= 30 else "Delayed"), "delayed"
    else:
        label, kind = "No delay reported", "unknown"
    closed = state in ("CLOSED", "POSTPOST", "PREPRE", "PRE", "POST") and qt != "CRYPTOCURRENCY"
    return {"kind": kind, "label": label, "delay_min": delay, "source_name": src or None,
            "market_state": state or None, "market_open": state == "REGULAR" if qt != "CRYPTOCURRENCY" else True,
            "closed": closed}


def normalize_quote(q: dict) -> dict:
    sym = q.get("symbol")
    meta = NAMES.get(sym, {})
    price = _num(q.get("regularMarketPrice"))
    prev = _num(q.get("regularMarketPreviousClose"))
    chg = _num(q.get("regularMarketChange"))
    pct = _num(q.get("regularMarketChangePercent"))
    if chg is None and price is not None and prev:
        chg = price - prev
    if pct is None and chg is not None and prev:
        pct = chg / prev * 100
    div = _num(q.get("dividendYield"))              # Yahoo v7: already in percent
    tdiv = _num(q.get("trailingAnnualDividendYield"))  # fraction
    if div is None and tdiv is not None:
        div = tdiv * 100
    out = {
        "symbol": sym,
        "name": meta.get("name") or q.get("shortName") or q.get("longName") or sym,
        "long_name": q.get("longName") or q.get("shortName"),
        "asset_class": meta.get("asset_class") or (q.get("quoteType") or "").lower(),
        "quote_type": q.get("quoteType"),
        "price": price, "change": chg, "change_pct": pct, "prev_close": prev,
        "open": _num(q.get("regularMarketOpen")),
        "high": _num(q.get("regularMarketDayHigh")), "low": _num(q.get("regularMarketDayLow")),
        "volume": _num(q.get("regularMarketVolume")),
        "avg_volume": _num(q.get("averageDailyVolume3Month")),
        "w52_high": _num(q.get("fiftyTwoWeekHigh")) or None, "w52_low": _num(q.get("fiftyTwoWeekLow")) or None,
        "bid": _num(q.get("bid")) or None, "ask": _num(q.get("ask")) or None,
        "market_cap": _num(q.get("marketCap")),
        "pe": _num(q.get("trailingPE")), "forward_pe": _num(q.get("forwardPE")),
        "eps": _num(q.get("epsTrailingTwelveMonths")),
        "div_yield": div,
        "currency": q.get("currency") or q.get("financialCurrency"),
        "exchange": q.get("fullExchangeName") or q.get("exchange"),
        "tz": q.get("exchangeTimezoneShortName"),
        "tz_name": q.get("exchangeTimezoneName"),
        "ts": q.get("regularMarketTime"),
        "price_hint": q.get("priceHint"),
        "pre_price": _num(q.get("preMarketPrice")), "pre_change_pct": _num(q.get("preMarketChangePercent")),
        "post_price": _num(q.get("postMarketPrice")), "post_change_pct": _num(q.get("postMarketChangePercent")),
        "fifty_day_avg": _num(q.get("fiftyDayAverage")), "two_hundred_day_avg": _num(q.get("twoHundredDayAverage")),
        "status": _status(q),
        "provider": "Yahoo Finance",
    }
    for k in ("sector", "region", "group", "unit", "note", "pair", "pip", "country", "short",
              "coingecko_id", "tenor"):
        if k in meta:
            out[k] = meta[k]
    # sanity: drop crossed/implausible bid-ask (Yahoo FX bid/ask is sometimes inconsistent)
    if out["bid"] and out["ask"] and (out["bid"] > out["ask"] or (price and abs(out["ask"] - out["bid"]) / price > 0.02)):
        out["bid"] = out["ask"] = None
    from ..universe import PROXY_NOTES
    if sym in PROXY_NOTES:
        out["proxy_note"] = PROXY_NOTES[sym]
    if out["asset_class"] == "fx" and price is not None and prev is not None and meta.get("pip"):
        out["change_pips"] = (price - prev) / meta["pip"]
    return out


def _prev_close_from_candles(meta: dict, candles: list[dict] | None) -> float | None:
    """Previous session's close from daily candles: the close of the candle before the session of
    regularMarketTime (exchange-local dates). Returns None when it cannot be established."""
    if not candles or not meta.get("regularMarketTime"):
        return None
    from datetime import datetime, timezone
    off = meta.get("gmtoffset") or 0

    def day(t):
        return datetime.fromtimestamp(t + off, timezone.utc).date()
    d0 = day(meta["regularMarketTime"])
    idx = None
    for i, c in enumerate(candles):
        if day(c["t"]) == d0:
            idx = i
    if idx is None:
        last = candles[-1]
        return last["c"] if day(last["t"]) < d0 else None
    return candles[idx - 1]["c"] if idx >= 1 else None


def _from_chart_meta(sym: str, meta: dict, candles: list[dict] | None = None) -> dict:
    """Build a quote from v8 chart metadata (fallback when the batch quote API fails).
    Note: for a multi-day chart, meta.chartPreviousClose is the close BEFORE the chart range (e.g. 5 days
    ago), not the previous session, so it is never used as the previous close here."""
    prev = meta.get("previousClose")
    if prev is None and meta.get("range") == "1d":
        prev = meta.get("chartPreviousClose")      # one-day chart: the previous session's close
    if prev is None:
        prev = _prev_close_from_candles(meta, candles)
    q = {
        "symbol": sym, "shortName": meta.get("shortName") or meta.get("longName"),
        "regularMarketPrice": meta.get("regularMarketPrice"),
        "regularMarketPreviousClose": prev,
        "regularMarketDayHigh": meta.get("regularMarketDayHigh"),
        "regularMarketDayLow": meta.get("regularMarketDayLow"),
        "regularMarketVolume": meta.get("regularMarketVolume"),
        "fiftyTwoWeekHigh": meta.get("fiftyTwoWeekHigh"), "fiftyTwoWeekLow": meta.get("fiftyTwoWeekLow"),
        "currency": meta.get("currency"), "fullExchangeName": meta.get("fullExchangeName") or meta.get("exchangeName"),
        "exchangeTimezoneShortName": meta.get("timezone"), "exchangeTimezoneName": meta.get("exchangeTimezoneName"),
        "regularMarketTime": meta.get("regularMarketTime"), "quoteType": meta.get("instrumentType"),
        "priceHint": meta.get("priceHint"), "exchangeDataDelayedBy": meta.get("exchangeDataDelayedBy"),
    }
    return normalize_quote(q)


async def quotes(symbols: list[str]) -> dict[str, dict]:
    """Batch quotes. Returns {symbol: normalized quote}. Missing symbols are simply absent."""
    symbols = list(dict.fromkeys(s for s in symbols if s))
    out: dict[str, dict] = {}
    chunks = [symbols[i:i + 45] for i in range(0, len(symbols), 45)]
    failed: list[str] = []

    global _v7_off_until

    async def run(chunk):
        global _v7_off_until
        if time.time() < _v7_off_until:
            failed_auth.extend(chunk)
            return
        try:
            j = await _get_json(f"{Q1}/v7/finance/quote",
                                {"symbols": ",".join(chunk), "formatted": "false",
                                 "lang": "en-US", "region": "US"})
            for q in (j.get("quoteResponse") or {}).get("result") or []:
                if q.get("symbol"):
                    out[q["symbol"]] = normalize_quote(q)
        except _Auth:
            _v7_off_until = time.time() + 900
            failed_auth.extend(chunk)
        except core.ProviderError:
            failed.extend(chunk)

    failed_auth: list[str] = []
    await asyncio.gather(*(run(c) for c in chunks))
    if failed_auth and not core.in_cooldown(PROVIDER):
        # v7 refused (crumb). Rebuild quotes from the v8 chart endpoint, which needs no crumb.
        async def viachart(s):
            try:
                c = await chart(s, "1d", "1d")
                if c and c.get("meta", {}).get("regularMarketPrice") is not None:
                    out[s] = _from_chart_meta(s, c["meta"], c.get("candles"))
            except core.ProviderError:
                pass
        await asyncio.gather(*(viachart(s) for s in dict.fromkeys(failed_auth)))
        return out
    missing = [s for s in symbols if s not in out]
    # Fallback: per-symbol chart metadata for symbols the (successful) batch call did not return.
    # Skipped when the batch itself failed – that means Yahoo is unreachable or rate-limiting.
    now = time.time()
    missing = [s for s in missing if s not in failed and _unavailable.get(s, 0) < now][:12]
    if missing and not core.in_cooldown(PROVIDER):
        async def one(s):
            try:
                c = await chart(s, "1d", "1d")
                if c and c.get("meta", {}).get("regularMarketPrice") is not None:
                    out[s] = _from_chart_meta(s, c["meta"], c.get("candles"))
                else:
                    _unavailable[s] = time.time() + 3600
            except core.ProviderError:
                _unavailable[s] = time.time() + 3600
        await asyncio.gather(*(one(s) for s in missing))
    return out


RANGE_INTERVAL = {
    "intraday": ("1d", "1m"), "1d": ("1d", "5m"), "5d": ("5d", "15m"), "1mo": ("1mo", "60m"),
    "3mo": ("3mo", "1d"), "6mo": ("6mo", "1d"), "ytd": ("ytd", "1d"), "1y": ("1y", "1d"),
    "2y": ("2y", "1d"), "5y": ("5y", "1wk"), "10y": ("10y", "1wk"), "max": ("max", "1mo"),
}


async def chart(symbol: str, range_: str = "1y", interval: str = "1d",
                prepost: bool = False) -> dict:
    j = await _get_json(f"{Q2}/v8/finance/chart/{symbol}", plain=True, params=
                        {"range": range_, "interval": interval,
                         "includePrePost": "true" if prepost else "false",
                         "events": "div,split"})
    res = ((j or {}).get("chart") or {}).get("result") or []
    if not res:
        err = ((j or {}).get("chart") or {}).get("error") or {}
        raise core.ProviderError(err.get("description") or f"No chart data for {symbol}")
    r = res[0]
    ts = r.get("timestamp") or []
    ind = ((r.get("indicators") or {}).get("quote") or [{}])[0]
    adj = ((r.get("indicators") or {}).get("adjclose") or [{}])
    o, h, l, c, v = (ind.get(k) or [] for k in ("open", "high", "low", "close", "volume"))
    candles = []
    for i, t in enumerate(ts):
        cl = _num(c[i]) if i < len(c) else None
        if cl is None:
            continue
        a = (adj[0].get("adjclose") or []) if adj and isinstance(adj[0], dict) else []
        candles.append({"t": t, "a": _num(a[i]) if i < len(a) else None, "o": _num(o[i]) if i < len(o) else cl,
                        "h": _num(h[i]) if i < len(h) else cl,
                        "l": _num(l[i]) if i < len(l) else cl, "c": cl,
                        "v": _num(v[i]) if i < len(v) else None})
    return {"symbol": symbol, "meta": r.get("meta") or {}, "candles": candles,
            "range": range_, "interval": interval}


async def search(q: str, limit: int = 10) -> list[dict]:
    j = await _get_json(f"{Q2}/v1/finance/search",
                        {"q": q, "quotesCount": limit, "newsCount": 0, "listsCount": 0,
                         "enableFuzzyQuery": "false"})
    out = []
    for it in (j or {}).get("quotes") or []:
        if not it.get("symbol"):
            continue
        out.append({"symbol": it["symbol"], "name": it.get("longname") or it.get("shortname") or it["symbol"],
                    "asset_class": (it.get("quoteType") or "").lower(), "exchange": it.get("exchDisp"),
                    "sector": it.get("sectorDisp") or it.get("sector"), "source": "yahoo"})
    return out


async def screener(scr_id: str, count: int = 15) -> list[dict]:
    """Yahoo predefined screens: day_gainers, day_losers, most_actives (US market-wide)."""
    j = await _get_json(f"{Q1}/v1/finance/screener/predefined/saved",
                        {"scrIds": scr_id, "count": count, "formatted": "false", "lang": "en-US", "region": "US"})
    res = ((j or {}).get("finance") or {}).get("result") or [{}]
    return [normalize_quote(q) for q in (res[0].get("quotes") or [])]


# ------------------------------------------------------------------------- streaming
STREAM_URL = "wss://streamer.finance.yahoo.com/?version=2"


class Streamer:
    """Maintains a websocket subscription to Yahoo's price streamer (the feed used by the
    Yahoo Finance website). Ticks are forwarded to `on_tick`. Exchange delays still apply."""

    def __init__(self, on_tick: Callable[[dict], Any]):
        self.on_tick = on_tick
        self.symbols: set[str] = set()
        self._ws = None
        self._task: asyncio.Task | None = None
        self.connected = False
        self.last_msg: float | None = None
        self.msg_count = 0
        core.provider("yahoo_stream", "Yahoo Finance streamer (websocket)", STREAM_URL)

    def start(self):
        if self._task is None:
            self._task = asyncio.create_task(self._run())

    async def stop(self):
        if self._task:
            self._task.cancel()
        try:
            if self._ws:
                await self._ws.close()
        except Exception:
            pass

    async def set_symbols(self, symbols: set[str]):
        new = set(symbols)
        if new == self.symbols:
            return
        added, removed = new - self.symbols, self.symbols - new
        self.symbols = new
        if self._ws is not None and self.connected:
            try:
                if added:
                    await self._ws.send(json.dumps({"subscribe": sorted(added)}))
                if removed:
                    await self._ws.send(json.dumps({"unsubscribe": sorted(removed)}))
            except Exception:
                pass

    def _decode(self, b64: str) -> dict | None:
        try:
            from yfinance.pricing_pb2 import PricingData
            from google.protobuf.json_format import MessageToDict
            pd = PricingData()
            pd.ParseFromString(base64.b64decode(b64))
            return MessageToDict(pd, preserving_proto_field_name=True)
        except Exception:
            return None

    async def _run(self):
        from websockets.asyncio.client import connect
        backoff = 3
        while True:
            try:
                async with connect(STREAM_URL, open_timeout=15, ping_interval=20,
                                   user_agent_header=None) as ws:
                    self._ws = ws
                    self.connected = True
                    backoff = 3
                    core.mark_ok("yahoo_stream")
                    if self.symbols:
                        await ws.send(json.dumps({"subscribe": sorted(self.symbols)}))
                    last_resub = time.time()
                    async for raw in ws:
                        try:
                            msg = json.loads(raw)
                        except Exception:
                            continue
                        d = self._decode(msg.get("message", ""))
                        if not d or "id" not in d:
                            continue
                        self.last_msg = time.time()
                        self.msg_count += 1
                        tick = self._normalize(d)
                        if tick:
                            res = self.on_tick(tick)
                            if asyncio.iscoroutine(res):
                                await res
                        if time.time() - last_resub > 15 and self.symbols:
                            # heartbeat re-subscribe (the server drops idle subscriptions)
                            await ws.send(json.dumps({"subscribe": sorted(self.symbols)}))
                            last_resub = time.time()
            except asyncio.CancelledError:
                break
            except Exception as e:
                self.connected = False
                core.mark_err("yahoo_stream", f"{type(e).__name__}: {e}")
                await asyncio.sleep(backoff)
                backoff = min(backoff * 2, 120)
            finally:
                self.connected = False
                self._ws = None

    @staticmethod
    def _normalize(d: dict) -> dict | None:
        sym = d.get("id")
        price = _num(d.get("price"))
        if not sym or price is None:
            return None
        hint = d.get("price_hint")
        try:
            dec = int(hint) if hint is not None else (5 if sym.endswith("=X") else 4)
        except ValueError:
            dec = 4
        rnd = lambda x: round(x, max(dec, 2)) if x is not None else None  # noqa: E731
        t = d.get("time")
        try:
            ts = int(int(t) / 1000) if t is not None else int(time.time())
        except ValueError:
            ts = int(time.time())
        tick = {"symbol": sym, "price": rnd(price), "ts": ts,
                "change": rnd(_num(d.get("change"))),
                "change_pct": _num(d.get("change_percent")),
                "high": rnd(_num(d.get("day_high"))), "low": rnd(_num(d.get("day_low"))),
                "volume": _num(d.get("day_volume")),
                "bid": rnd(_num(d.get("bid"))), "ask": rnd(_num(d.get("ask")))}
        return {k: v for k, v in tick.items() if v is not None}
