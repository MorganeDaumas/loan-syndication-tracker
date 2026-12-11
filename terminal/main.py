"""Loan Syndication Tracker – FastAPI application (API + static frontend). Built on the Markets Terminal engine."""
from __future__ import annotations

import asyncio
import logging
import logging.handlers
import time
from contextlib import asynccontextmanager
from datetime import date, timedelta

from fastapi import Body, FastAPI, HTTPException, Query, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles

from . import config, core, db, report, universe as U
from .providers import fred, misc, official as O, yahoo
from .services import alerts, analytics, centralbanks, cycle, feeds, fxlab, loans, macro, quant, ratelab, rates, research
from .services.store import hub, store

# ------------------------------------------------------------------ logging
_fmt = logging.Formatter("%(asctime)s %(levelname)s %(name)s: %(message)s")
_fh = logging.handlers.RotatingFileHandler(config.LOG_DIR / "server.log", maxBytes=2_000_000, backupCount=3)
_fh.setFormatter(_fmt)
_sh = logging.StreamHandler()
_sh.setFormatter(_fmt)
logging.basicConfig(level=logging.INFO, handlers=[_fh, _sh])
logging.getLogger("httpx").setLevel(logging.WARNING)
log = logging.getLogger("mt")
STARTED = time.time()


def _seed_watchlists():
    if db.query("SELECT COUNT(*) AS n FROM watchlists")[0]["n"]:
        return
    for pos, (name, syms) in enumerate(U.DEFAULT_WATCHLISTS.items()):
        lid = db.execute("INSERT INTO watchlists(name, position, created_at) VALUES (?,?,?)", (name, pos, time.time()))
        for i, s in enumerate(syms):
            meta = U.NAMES.get(s, {})
            db.execute("INSERT OR IGNORE INTO watchlist_items(list_id, symbol, name, asset_class, position, added_at) "
                       "VALUES (?,?,?,?,?,?)", (lid, s, meta.get("name"), meta.get("asset_class"), i, time.time()))


def _watchlist_symbols() -> set[str]:
    return {r["symbol"] for r in db.query("SELECT DISTINCT symbol FROM watchlist_items")}


@asynccontextmanager
async def lifespan(app: FastAPI):
    _seed_watchlists()
    store.extra_symbols |= _watchlist_symbols()
    # Credit ETFs are refreshed by the background loop like the core universe (on the cloud, Yahoo's batch
    # endpoint refuses requests and the per-symbol fallback is too slow for an on-demand fetch).
    store.extra_symbols |= set(loans.ETF_SYMBOLS) | set(loans.MARKET_SYMBOLS)
    tasks = [asyncio.create_task(store.core_loop()), asyncio.create_task(store.stock_loop()),
             asyncio.create_task(store.flush_ticks_loop()), asyncio.create_task(store.stream_manager_loop()),
             asyncio.create_task(alerts.loop(feeds.calendar)), asyncio.create_task(_warmup())]
    # No scheduled daily report here: the Loan Syndication report is generated on demand (button).
    log.info("Loan Syndication Tracker started on http://%s:%s", config.HOST, config.PORT)
    yield
    hub.shutdown()
    for t in tasks:
        t.cancel()
    if store.streamer:
        await store.streamer.stop()
    await core.close_client()


async def _warmup():
    """Pre-load slower datasets so the first page views are instant."""
    await asyncio.sleep(3)
    jobs = [loans.benchmarks(), loans.credit(),
            rates.us_curve(), rates.de_curve(), rates.uk_curve(), rates.ea_curve("A"),
            rates.policy_rates(), centralbanks.overview(), feeds.calendar(), feeds.news(), rates.euro_10y_monthly()]
    for j in jobs:
        try:
            await j
        except Exception as e:
            log.warning("warmup: %s", e)
    try:
        await macro.dashboard()
    except Exception as e:
        log.warning("warmup macro: %s", e)


app = FastAPI(title="Loan Syndication Tracker", version="1.0", lifespan=lifespan)
class NoStore:
    """Mark every /api response as non-cacheable so a page reload always gets fresh data."""
    def __init__(self, app_):
        self.app = app_

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            return await self.app(scope, receive, send)

        async def send_(msg):
            if msg["type"] == "http.response.start":
                hdrs = [(k, v) for k, v in msg.get("headers", []) if k.lower() != b"cache-control"]
                hdrs.append((b"cache-control", b"no-store, max-age=0"))
                msg = {**msg, "headers": hdrs}
            await send(msg)
        return await self.app(scope, receive, send_)


app.add_middleware(NoStore)
app.add_middleware(CORSMiddleware, allow_origins=["http://localhost:5173", "http://127.0.0.1:5173"],
                   allow_methods=["*"], allow_headers=["*"])


@app.exception_handler(core.ProviderError)
async def provider_error_handler(_: Request, exc: core.ProviderError):
    return JSONResponse(status_code=502, content={"error": str(exc)})


# ------------------------------------------------------------------ health & meta

@app.get("/api/health")
async def health():
    return {"ok": True, "started_at": STARTED, "now": time.time(), "store": store.status(),
            "providers": [p.as_dict() for p in core.PROVIDERS.values()],
            "keys": {"FRED_API_KEY": fred.has_key(), "COINGECKO_API_KEY": bool(config.COINGECKO_API_KEY)}}


@app.get("/api/universe")
async def universe():
    return {
        "indices": [{"region": r, "symbol": s, "name": n, "short": sh, "country": c} for r, s, n, sh, c in U.INDICES],
        "overview": U.OVERVIEW_SNAPSHOT,
        "futures": [{"symbol": s, "name": n, "country": c} for s, n, c in U.FUTURES],
        "fx": {"majors": U.FX_MAJORS, "crosses": U.FX_CROSSES, "em": U.FX_EM, "strength": U.STRENGTH_CCYS},
        "commodities": [{"symbol": s, "name": n, "group": g, "unit": u, "currency": c, "note": no}
                        for s, n, g, u, c, no in U.COMMODITIES],
        "crypto": [{"symbol": s, "id": i, "name": n} for s, i, n in U.CRYPTO],
        "vol": [{"symbol": s, "name": n, "group": g, "source": src} for s, n, g, src in U.VOL],
        "stocks": [{"symbol": s, "name": n, "sector": sec, "region": r} for s, n, sec, r in U.STOCKS],
        "sectors": U.SECTORS,
        "sector_etfs": [{"symbol": s, "sector": sec} for s, sec in U.SECTOR_ETFS],
        "macro": [{"id": m["id"], "name": m["name"], "country": m["country"]} for m in macro.M],
    }


# ------------------------------------------------------------------ loan syndication

@app.get("/api/ls/desk")
async def ls_desk():
    return await loans.desk()


@app.get("/api/ls/benchmarks")
async def ls_benchmarks():
    return await loans.benchmarks()


@app.get("/api/ls/credit")
async def ls_credit():
    return await loans.credit()


# ------------------------------------------------------------------ quotes

def _syms(param: str) -> list[str]:
    return [s.strip() for s in param.split(",") if s.strip()][:200]


@app.get("/api/quotes")
async def quotes(symbols: str = Query(...)):
    syms = _syms(symbols)
    store.touch(syms)
    q = await store.ensure(syms, max_age=45)
    return {"quotes": {s: store.public(s) for s in syms if s in q}, "missing": [s for s in syms if s not in q],
            "ts": time.time()}


@app.post("/api/touch")
async def touch(symbols: list[str] = Body(..., embed=True)):
    store.touch(symbols[:100])
    return {"ok": True}


def _pub(syms: list[str]) -> list[dict]:
    return [store.public(s) for s in syms if store.public(s)]


@app.get("/api/overview")
async def overview():
    idx_syms = [s for _, s, *_ in U.INDICES]
    await store.ensure(U.OVERVIEW_SNAPSHOT + idx_syms, max_age=40)
    allq = store.q
    idx = [q for q in _pub(idx_syms) if q["symbol"] != "^VIX" and q.get("change_pct") is not None
           and not q.get("proxy_note")]
    idx_sorted = sorted(idx, key=lambda q: q["change_pct"], reverse=True)
    stocks = [q for q in _pub([s for s, *_ in U.STOCKS]) if q.get("change_pct") is not None]
    st_sorted = sorted(stocks, key=lambda q: q["change_pct"], reverse=True)
    credit = (await rates.credit()).get("data") if core.peek("credit") else None
    return {
        "snapshot": _pub(U.OVERVIEW_SNAPSHOT),
        "best_indices": idx_sorted[:6], "worst_indices": idx_sorted[-6:][::-1],
        "gainers": st_sorted[:8], "losers": st_sorted[-8:][::-1],
        "futures": _pub([s for s, *_ in U.FUTURES]),
        "fx": _pub([U.fx_symbol(p) for p in U.FX_MAJORS] + [U.DXY, "EURGBP=X", "EURCHF=X", "EURJPY=X"]),
        "strength": analytics.currency_strength(allq),
        "rates": _pub([s for s, *_ in U.RATES_INTRADAY]),
        "commodities": _pub(["BZ=F", "CL=F", "NG=F", "TTF=F", "GC=F", "SI=F", "HG=F", "ZW=F"]),
        "vol": _pub(["^VIX", "^VVIX", "^MOVE", "^VXN", "^OVX", "^GVZ"]),
        "crypto": _pub(["BTC-USD", "ETH-USD", "SOL-USD", "XRP-USD"]),
        "risk": analytics.risk_gauge(allq, credit),
        "sessions": analytics.sessions(allq),
        "sectors": _pub([s for s, _ in U.SECTOR_ETFS]),
        "ts": time.time(),
    }


@app.get("/api/indices")
async def indices():
    syms = [s for _, s, *_ in U.INDICES] + [s for s, *_ in U.FUTURES]
    await store.ensure(syms, max_age=40)
    groups = {}
    for region, s, name, short, cc in U.INDICES:
        q = store.public(s)
        groups.setdefault(region, []).append({"meta": {"symbol": s, "name": name, "short": short, "country": cc},
                                              "quote": q})
    return {"groups": groups, "futures": _pub([s for s, *_ in U.FUTURES]), "sessions": analytics.sessions(store.q)}


def _usd_mcap(q: dict | None) -> float | None:
    if not q or not q.get("market_cap"):
        return None
    ccy = q.get("currency") or "USD"
    if ccy == "USD":
        return q["market_cap"]
    conv = U.FX_TO_USD.get(ccy)
    if not conv:
        return None
    fx = store.q.get(conv[0])
    if not fx or not fx.get("price"):
        return None
    return q["market_cap"] * fx["price"] if conv[1] else q["market_cap"] / fx["price"]


@app.get("/api/stocks")
async def stocks():
    syms = [s for s, *_ in U.STOCKS]
    await store.ensure(syms + list({v[0] for v in U.FX_TO_USD.values()}), max_age=40)
    rows = []
    for s, name, sector, region in U.STOCKS:
        q = store.public(s)
        if q:
            q["market_cap_usd"] = _usd_mcap(q)
        rows.append({"symbol": s, "name": name, "sector": sector, "region": region, "quote": q})
    return {"rows": rows, "sectors": _pub([s for s, _ in U.SECTOR_ETFS]), "ts": store.last_stock_refresh}


@app.get("/api/stocks/movers")
async def market_movers():
    async def fetch():
        g, l, a = await asyncio.gather(yahoo.screener("day_gainers"), yahoo.screener("day_losers"),
                                       yahoo.screener("most_actives"))
        return {"gainers": g, "losers": l, "actives": a}
    e = await core.cached("movers:us", 120, fetch)
    return core.envelope(e, source="Yahoo Finance predefined screeners (US-listed)")


# ------------------------------------------------------------------ FX

async def _fx_history_changes(period: str) -> dict[str, float]:
    days = {"1w": 7, "1m": 30, "3m": 91, "ytd": None}[period]

    async def fetch():
        out = {}
        sem = asyncio.Semaphore(4)

        async def one(pair):
            async with sem:
                try:
                    c = await yahoo.chart(U.fx_symbol(pair), "6mo" if period != "ytd" else "ytd", "1d")
                except core.ProviderError:
                    return
            cs = c["candles"]
            if len(cs) < 2:
                return
            last = cs[-1]
            if days is None:
                base = cs[0]
            else:
                tgt = last["t"] - days * 86400
                base = next((x for x in reversed(cs) if x["t"] <= tgt), cs[0])
            if base["c"]:
                out[pair] = (last["c"] / base["c"] - 1) * 100
        await asyncio.gather(*(one(p) for p in U.strength_pairs()))
        if not out:
            raise core.ProviderError("no FX history")
        return out
    e = await core.cached(f"fxhist:{period}", 1800, fetch)
    return e.value or {}


@app.get("/api/fx")
async def fx():
    syms = [U.fx_symbol(p) for p in U.FX_MAJORS + U.FX_CROSSES + U.FX_EM + U.strength_pairs()] + [U.DXY]
    await store.ensure(syms, max_age=60)
    return {"majors": _pub([U.fx_symbol(p) for p in U.FX_MAJORS]),
            "crosses": _pub([U.fx_symbol(p) for p in U.FX_CROSSES]),
            "em": _pub([U.fx_symbol(p) for p in U.FX_EM]),
            "dxy": store.public(U.DXY),
            "strength": analytics.currency_strength(store.q)}


@app.get("/api/fx/strength")
async def fx_strength(period: str = "1d"):
    if period == "1d":
        await store.ensure([U.fx_symbol(p) for p in U.strength_pairs()], max_age=60)
        return analytics.currency_strength(store.q)
    if period not in ("1w", "1m", "3m", "ytd"):
        raise HTTPException(400, "period must be 1d, 1w, 1m, 3m or ytd")
    ch = await _fx_history_changes(period)
    return analytics.currency_strength(store.q, changes=ch)


# ------------------------------------------------------------------ commodities & crypto

@app.get("/api/commodities")
async def commodities():
    syms = [s for s, *_ in U.COMMODITIES]
    await store.ensure(syms, max_age=40)

    async def monthly():
        r = await fred.observations([m[0] for m in U.MONTHLY_COMMODITIES], start="2015-01-01")
        out = []
        for sid, name, group, unit, note in U.MONTHLY_COMMODITIES:
            s = r.get(sid, [])
            if s:
                out.append({"id": sid, "name": name, "group": group, "unit": unit, "note": note,
                            "date": s[-1][0], "value": s[-1][1], "prev": s[-2][1] if len(s) > 1 else None,
                            "series": s})
        return out
    e = await core.cached("commod:monthly", 12 * 3600, monthly, persist=True)
    return {"futures": _pub(syms), "monthly": core.envelope(e, source="IMF Primary Commodity Prices via FRED"),
            "lithium": {"available": False,
                        "note": "No reliable free lithium price feed exists (Fastmarkets, Benchmark Mineral "
                                "Intelligence and CME lithium hydroxide futures data are licensed). "
                                "Global X Lithium & Battery Tech ETF (LIT) is shown as an equity proxy only.",
                        "proxy": (await store.ensure(["LIT"], max_age=40)).get("LIT") and store.public("LIT")}}


@app.get("/api/crypto")
async def crypto():
    ysyms = [s for s, *_ in U.CRYPTO]
    await store.ensure(ysyms, max_age=60)
    m = await core.cached("cg:markets", 240, lambda: misc.coingecko_markets(25))
    g = await core.cached("cg:global", 300, misc.coingecko_global)
    return {"markets": core.envelope(m, source="CoinGecko"), "global": core.envelope(g, source="CoinGecko"),
            "yahoo": _pub(ysyms)}


# ------------------------------------------------------------------ volatility

@app.get("/api/vol")
async def vol():
    syms = [s for s, *_ in U.VOL]
    await store.ensure(syms + ["^GSPC", "^STOXX50E"], max_age=40)
    term = []
    for s, days in U.VIX_TERM:
        q = store.public(s)
        if q and q.get("price") is not None:
            term.append({"symbol": s, "days": days, "value": q["price"], "prev": q.get("prev_close")})
    v2 = await core.cached("stoxx:v2tx", 6 * 3600, lambda: O.stoxx_history("v2tx"), persist=True)
    pc = await core.cached("cboe:pc", 3 * 3600, O.cboe_put_call, persist=True)

    async def rv():
        out = {}
        for s in ("^GSPC", "^STOXX50E", "^NDX"):
            try:
                c = await yahoo.chart(s, "2y", "1d")
            except core.ProviderError:
                continue
            closes = [(x["t"], x["c"]) for x in c["candles"]]
            out[s] = {"rv20": analytics.realized_vol([x[1] for x in closes], 20),
                      "rv60": analytics.realized_vol([x[1] for x in closes], 60),
                      "series20": analytics.realized_vol_series(closes, 20)[-260:]}
        return out
    r = await core.cached("vol:rv", 1800, rv)
    v2s = v2.value or []
    vix = store.public("^VIX")
    rv_spx = (r.value or {}).get("^GSPC", {})
    return {
        "quotes": _pub(syms), "vix_term": term,
        "vstoxx": {"date": v2s[-1][0] if v2s else None, "value": v2s[-1][1] if v2s else None,
                   "prev": v2s[-2][1] if len(v2s) > 1 else None, "series": v2s[-520:],
                   "source": "STOXX Ltd. daily index history (end of day)", "error": v2.error},
        "put_call": core.envelope(pc, source="Cboe daily market statistics (end of day)"),
        "realized": core.envelope(r, method="Annualised close-to-close log-return volatility (calculated)"),
        "vrp": {"value": (vix["price"] - rv_spx["rv20"]) if vix and vix.get("price") and rv_spx.get("rv20") else None,
                "method": "VIX minus S&P 500 20-day realised volatility (calculated proxy of the variance risk premium)"},
    }


# ------------------------------------------------------------------ rates

@app.get("/api/rates/curves")
async def curves():
    us, de, gb, eaa, eac = await asyncio.gather(rates.us_curve(), rates.de_curve(), rates.uk_curve(),
                                                rates.ea_curve("A"), rates.ea_curve("C"))
    return {"US": us, "DE": de, "GB": gb, "EA_AAA": eaa, "EA_ALL": eac,
            "unavailable": {"FR": "No free official daily OAT curve API. France 10Y shown monthly (ECB). "
                                  "Daily OAT curve: paid feed (e.g. Refinitiv/LSEG, Bloomberg, EODHD 'GBOND').",
                            "IT": "No free official daily BTP curve API. Italy 10Y shown monthly (ECB). "
                                  "Daily BTP curve: paid feed (e.g. LSEG, Bloomberg, EODHD)."}}


@app.get("/api/rates/spreads")
async def spreads():
    return await rates.spreads()


@app.get("/api/rates/credit")
async def credit():
    return await rates.credit()


@app.get("/api/rates/euro10y")
async def euro10y():
    return await rates.euro_10y_monthly()


@app.get("/api/rates/intraday")
async def rates_intraday():
    syms = [s for s, *_ in U.RATES_INTRADAY]
    await store.ensure(syms, max_age=60)
    return {"quotes": _pub(syms)}


@app.get("/api/centralbanks")
async def central_banks():
    return await centralbanks.overview()


# ------------------------------------------------------------------ macro

@app.get("/api/macro")
async def macro_dashboard():
    rows = await macro.dashboard()
    cal = (await feeds.calendar()).get("data", {}).get("events", [])
    by_macro = {}
    now = time.time()
    for e in cal:
        if e.get("macro_id"):
            prev = by_macro.get(e["macro_id"])
            # prefer the next upcoming event, otherwise the most recent
            if prev is None or (e["ts"] >= now - 3600 and (prev["ts"] < now - 3600 or e["ts"] < prev["ts"])):
                by_macro[e["macro_id"]] = e
    for r in rows:
        ev = by_macro.get(r["id"])
        if ev:
            r["calendar"] = {k: ev.get(k) for k in ("title", "ts", "forecast", "previous", "actual", "impact", "source")}
    return {"indicators": rows, "countries": macro.COUNTRY_NAMES, "fred_key": fred.has_key()}


@app.get("/api/macro/{ind_id}")
async def macro_series(ind_id: str):
    if ind_id not in macro.CATALOG:
        raise HTTPException(404, "unknown indicator")
    m = macro.CATALOG[ind_id]
    if m["source"] == "unavailable":
        return {"summary": macro.summarize(m, core.Entry([], 0)), "series": []}
    e = await macro.series(ind_id)
    nxt = None
    if m["source"] == "fred" and fred.has_key():
        try:
            ne = await core.cached(f"nextrel:{m['series']}", 12 * 3600, lambda: fred.next_release(m["series"]), persist=True)
            nxt = ne.value
        except Exception:
            nxt = None
    return {"summary": macro.summarize(m, e), "series": e.value or [], "next_release": nxt}


@app.get("/api/macro/{ind_id}/vintage")
async def macro_vintage(ind_id: str, date_: str = Query(..., alias="date")):
    m = macro.CATALOG.get(ind_id)
    if not m or m["source"] != "fred":
        raise HTTPException(400, "Vintages (ALFRED) are available for FRED-sourced US indicators")
    pts = await core.cached(f"alfred:{m['series']}:{date_}", 7 * 86400,
                            lambda: fred.as_of(m["series"], date_, start="1990-01-01"), persist=True)
    if pts.value is None:
        raise core.ProviderError(pts.error or "ALFRED unavailable")
    return {"vintage": date_, "series": macro._transform(pts.value, m), "source": "ALFRED (St. Louis Fed)",
            "note": "Values exactly as published on the vintage date – what markets knew at that time."}


@app.get("/api/macro/{ind_id}/revisions")
async def macro_revisions(ind_id: str):
    m = macro.CATALOG.get(ind_id)
    if not m or m["source"] != "fred":
        raise HTTPException(400, "Revisions are available for FRED-sourced US indicators")
    if not fred.has_key():
        return {"available": False, "reason": "Add a free FRED_API_KEY in .env to see first-release vs latest revisions."}
    fr = await core.cached(f"firstrel:{m['series']}", 86400, lambda: fred.first_release(m["series"], "2015-01-01"),
                           persist=True)
    return {"available": True, "first_release": macro._transform(fr.value or [], m)}


# ------------------------------------------------------------------ news & calendar

@app.get("/api/news")
async def news():
    return await feeds.news()


@app.get("/api/calendar")
async def calendar():
    return await feeds.calendar()


# ------------------------------------------------------------------ history / series

SERIES_PREFIXES = ("FRED:", "UST:", "BBK:", "BOE:", "STOXX:", "IRS:", "MACRO:")


def _range_start(rng: str) -> str:
    days = {"1d": 5, "5d": 10, "1mo": 31, "3mo": 92, "6mo": 183, "1y": 366, "2y": 731, "5y": 1827,
            "10y": 3653, "max": 36500}.get(rng)
    if rng == "ytd":
        return date(date.today().year, 1, 1).isoformat()
    return (date.today() - timedelta(days=days or 366)).isoformat()


async def _special_series(sid: str, rng: str) -> dict:
    start = _range_start(rng)
    kind, _, key = sid.partition(":")
    name, unit, src = sid, "%", ""
    pts: list[tuple[str, float]] = []
    if kind == "FRED":
        e = await core.cached(f"fredser:{key}", 3600, lambda: fred.observations([key], start="1950-01-01"), persist=True)
        pts = (e.value or {}).get(key, [])
        src = "FRED"
    elif kind == "UST":
        d = (await rates.us_curve()).get("data") or {}
        pts = d.get("series", {}).get(key, [])
        if rng in ("5y", "10y", "max"):
            fid = {"2": "DGS2", "5": "DGS5", "10": "DGS10", "30": "DGS30", "0.25": "DGS3MO"}.get(key)
            if fid:
                e = await core.cached(f"fredser:{fid}", 3600, lambda: fred.observations([fid], start="1962-01-01"), persist=True)
                pts = (e.value or {}).get(fid, pts)
        name, src = f"US Treasury {key}Y", "US Treasury / FRED"
    elif kind == "BBK":
        e = await core.cached(f"bbk:{key}:{rng}", 3600, lambda: O.bundesbank_curve(start, [int(key)]), persist=True)
        pts = (e.value or {}).get(int(key), []) or (e.value or {}).get(key, [])
        name, src = f"German Bund {key}Y", "Deutsche Bundesbank"
    elif kind == "BOE":
        e = await core.cached(f"boe:{key}:{rng}", 3600, lambda: O.boe([key], date.fromisoformat(start)), persist=True)
        pts = (e.value or {}).get(key, [])
        name, src = f"BoE {key}", "Bank of England"
    elif kind == "STOXX":
        e = await core.cached(f"stoxx:{key.lower()}", 6 * 3600, lambda: O.stoxx_history(key.lower()), persist=True)
        pts = e.value or []
        name, unit, src = key.upper(), "", "STOXX"
    elif kind == "IRS":
        d = (await rates.euro_10y_monthly()).get("data") or {}
        pts = d.get(key, [])
        name, src = f"{key} 10Y (monthly)", "ECB"
    elif kind == "MACRO":
        e = await macro.series(key)
        pts = e.value or []
        m = macro.CATALOG[key]
        name, unit, src = m["name"], m["unit"], m["source"]
    pts = [(d, v) for d, v in pts if d >= start]
    return {"id": sid, "name": name, "unit": unit, "source": src, "kind": "series",
            "points": [{"t": d, "v": v} for d, v in pts]}


@app.get("/api/history")
async def history(symbol: str, range_: str = Query("1y", alias="range"), prepost: bool = False, daily: bool = False):
    if symbol.startswith(SERIES_PREFIXES):
        return await _special_series(symbol, range_)
    rng, interval = yahoo.RANGE_INTERVAL.get(range_, ("1y", "1d"))
    if daily and interval not in ("1d", "1wk", "1mo"):
        interval = "1d"
    if daily and range_ in ("5y", "10y", "max"):
        interval = "1d" if range_ == "5y" else "1wk"
    ttl = 20 if interval in ("1m", "2m", "5m") else 60 if interval in ("15m", "30m", "60m", "90m") else 300
    e = await core.cached(f"chart:{symbol}:{range_}:{prepost}:{interval}", ttl,
                          lambda: yahoo.chart(symbol, rng, interval, prepost=prepost))
    if e.value is None:
        raise core.ProviderError(e.error or "history unavailable")
    meta = e.value.get("meta", {})
    return {"symbol": symbol, "kind": "ohlc", "range": range_, "interval": interval, "candles": e.value["candles"],
            "currency": meta.get("currency"), "tz": meta.get("exchangeTimezoneName"),
            "prev_close": meta.get("chartPreviousClose") or meta.get("previousClose"),
            "trading_period": meta.get("currentTradingPeriod"), "fetched_at": e.fetched_at, "stale": bool(e.error)}


# ------------------------------------------------------------------ search

@app.get("/api/search")
async def search(q: str = Query(..., min_length=1)):
    ql = q.lower().strip()
    local = []
    for s, meta in U.NAMES.items():
        hay = f"{s} {meta.get('name', '')} {meta.get('short', '')} {meta.get('pair', '')}".lower()
        if ql in hay.replace("/", "") or ql in hay:
            score = 0 if s.lower() == ql or meta.get("short", "").lower() == ql else 1 if s.lower().startswith(ql) else 2
            local.append({**meta, "symbol": s, "_score": score, "source": "universe"})
    for m in macro.M:
        if ql in m["name"].lower() or ql in m["id"].lower() or ql in macro.COUNTRY_NAMES.get(m["country"], "").lower():
            local.append({"symbol": f"MACRO:{m['id']}", "name": f"{m['name']} – {macro.COUNTRY_NAMES[m['country']]}",
                          "asset_class": "macro", "_score": 2, "source": "macro"})
    for extra, nm in (("UST:10", "US Treasury 10Y yield (official EOD)"), ("UST:2", "US Treasury 2Y yield (official EOD)"),
                      ("BBK:10", "German Bund 10Y yield (Bundesbank)"), ("BBK:2", "German Schatz 2Y yield (Bundesbank)"),
                      ("BOE:IUDMNPY", "UK gilt 10Y par yield (BoE)"), ("STOXX:V2TX", "VSTOXX (EOD)"),
                      ("IRS:IT", "Italy 10Y BTP yield (monthly, ECB)"), ("IRS:FR", "France 10Y OAT yield (monthly, ECB)")):
        if ql in nm.lower() or ql in extra.lower():
            local.append({"symbol": extra, "name": nm, "asset_class": "rate", "_score": 2, "source": "series"})
    local.sort(key=lambda x: (x["_score"], x.get("name", "")))
    remote = []
    if len(ql) >= 2:
        try:
            e = await core.cached(f"ysearch:{ql}", 3600, lambda: yahoo.search(q, 10))
            known = {x["symbol"] for x in local}
            remote = [r for r in (e.value or []) if r["symbol"] not in known]
        except Exception:
            remote = []
    for x in local:
        x.pop("_score", None)
    return {"results": local[:25] + remote[:10]}


# ------------------------------------------------------------------ watchlists

@app.get("/api/watchlists")
async def get_watchlists():
    lists = db.query("SELECT * FROM watchlists ORDER BY position, id")
    items = db.query("SELECT * FROM watchlist_items ORDER BY position, id")
    for wl in lists:
        wl["items"] = [i for i in items if i["list_id"] == wl["id"]]
    return {"lists": lists}


@app.post("/api/watchlists")
async def create_watchlist(name: str = Body(..., embed=True)):
    pos = db.query("SELECT COALESCE(MAX(position)+1,0) AS p FROM watchlists")[0]["p"]
    lid = db.execute("INSERT INTO watchlists(name, position, created_at) VALUES (?,?,?)", (name.strip()[:60] or "New list", pos, time.time()))
    return {"id": lid}


@app.patch("/api/watchlists/{lid}")
async def rename_watchlist(lid: int, name: str = Body(..., embed=True)):
    db.execute("UPDATE watchlists SET name=? WHERE id=?", (name.strip()[:60], lid))
    return {"ok": True}


@app.delete("/api/watchlists/{lid}")
async def delete_watchlist(lid: int):
    db.execute("DELETE FROM watchlist_items WHERE list_id=?", (lid,))
    db.execute("DELETE FROM watchlists WHERE id=?", (lid,))
    return {"ok": True}


@app.post("/api/watchlists/{lid}/items")
async def add_item(lid: int, symbol: str = Body(...), name: str | None = Body(None), asset_class: str | None = Body(None)):
    meta = U.NAMES.get(symbol, {})
    pos = db.query("SELECT COALESCE(MAX(position)+1,0) AS p FROM watchlist_items WHERE list_id=?", (lid,))[0]["p"]
    db.execute("INSERT OR IGNORE INTO watchlist_items(list_id, symbol, name, asset_class, position, added_at) VALUES (?,?,?,?,?,?)",
               (lid, symbol, name or meta.get("name") or symbol, asset_class or meta.get("asset_class"), pos, time.time()))
    if not symbol.startswith(SERIES_PREFIXES):
        store.extra_symbols.add(symbol)
    return {"ok": True}


@app.delete("/api/watchlists/{lid}/items/{symbol:path}")
async def remove_item(lid: int, symbol: str):
    db.execute("DELETE FROM watchlist_items WHERE list_id=? AND symbol=?", (lid, symbol))
    return {"ok": True}


@app.put("/api/watchlists/{lid}/order")
async def reorder(lid: int, symbols: list[str] = Body(..., embed=True)):
    for i, s in enumerate(symbols):
        db.execute("UPDATE watchlist_items SET position=? WHERE list_id=? AND symbol=?", (i, lid, s))
    return {"ok": True}


# ------------------------------------------------------------------ alerts

@app.get("/api/alerts")
async def get_alerts():
    return {"alerts": alerts.list_alerts(), "events": alerts.events(30)}


@app.post("/api/alerts")
async def create_alert(payload: dict = Body(...)):
    try:
        return alerts.create(payload)
    except (KeyError, ValueError) as e:
        raise HTTPException(400, f"invalid alert: {e}")


@app.delete("/api/alerts/events")
async def clear_alert_events():
    db.execute("DELETE FROM alert_events")
    return {"ok": True}


@app.patch("/api/alerts/{aid}")
async def patch_alert(aid: int, payload: dict = Body(...)):
    return alerts.update(aid, payload) or {}


@app.delete("/api/alerts/{aid}")
async def delete_alert(aid: int):
    alerts.delete(aid)
    return {"ok": True}


# ------------------------------------------------------------------ SSE stream

@app.get("/api/stream")
async def stream(request: Request):
    q = hub.subscribe()

    async def gen():
        try:
            yield "event: hello\ndata: {}\n\n"
            while not hub.closing:
                if await request.is_disconnected():
                    break
                try:
                    msg = await asyncio.wait_for(q.get(), timeout=15)
                    if msg is None:
                        break
                    yield msg
                except asyncio.TimeoutError:
                    yield ": keepalive\n\n"
        finally:
            hub.unsubscribe(q)
    return StreamingResponse(gen(), media_type="text/event-stream",
                             headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})


# ------------------------------------------------------------------ research (valuation, technicals, history, analytics)

@app.get("/api/valuation")
async def valuation_ep(symbol: str):
    return await research.valuation(symbol)


@app.get("/api/technicals")
async def technicals_ep(symbol: str):
    try:
        return await research.technicals(symbol)
    except core.ProviderError as e:
        raise HTTPException(502, str(e))


@app.get("/api/related")
async def related_ep(symbol: str):
    return await research.related(symbol)


@app.get("/api/futures-curve")
async def futures_curve_ep(symbol: str):
    if symbol not in research.CURVES:
        raise HTTPException(400, "No futures curve configured for this symbol")
    return await research.futures_curve(symbol)


@app.get("/api/longhistory/catalog")
async def longhistory_catalog():
    return {"series": research.catalog(), "events": research.events()}


@app.get("/api/events")
async def events_ep():
    return {"events": research.events()}


@app.get("/api/analytics")
async def analytics_ep():
    data = await research.analytics()
    cal = await feeds.calendar()
    data["surprise"] = research.surprise_index(((cal.get("data") or {}).get("events")) or [])
    return data


# ------------------------------------------------------------------ workstation analytics (phase 3)

@app.get("/api/fx/strength-lines")
async def fx_strength_lines(h: str = "1m"):
    if h not in fxlab.HORIZONS:
        raise HTTPException(400, f"h must be one of {', '.join(fxlab.HORIZONS)}")
    return await fxlab.strength(h)


@app.get("/api/fx/overview")
async def fx_overview(h: str = "1m"):
    return await fxlab.overview(h)


@app.get("/api/rates/global")
async def rates_global():
    return await ratelab.global_rates()


@app.get("/api/rates/us-detail")
async def rates_us_detail():
    return await ratelab.us_curve_detail()


@app.get("/api/rates/fred-table")
async def rates_fred_table():
    return await ratelab.fred_table()


@app.get("/api/vol/history")
async def vol_history():
    return await ratelab.credit_vol()


@app.get("/api/cycle")
async def cycle_ep():
    return await cycle.cycle()


@app.get("/api/quant/asset")
async def quant_asset(symbol: str, range: str = "1y"):
    return await quant.asset(symbol, range)


@app.get("/api/quant/deep")
async def quant_deep(symbol: str, since: str = "all", years: int = 15, cost: int = 1):
    if years not in (10, 15, 20) or cost not in (1, 2, 4) or since not in ("all", "1930", "1950", "1990"):
        raise HTTPException(400, "invalid parameters")
    return await quant.deep(symbol, since, years, cost)


@app.get("/api/quant/calendar")
async def quant_calendar(since: int = 2016):
    return await quant.calendar(max(2000, min(since, date.today().year)))


@app.get("/api/quant/correlation")
async def quant_correlation(window: int = 120, a: str = "^GSPC", b: str = "^TNX"):
    return await quant.correlation(window if window in (60, 120, 250) else 120, a, b)


@app.get("/api/quant/screener")
async def quant_screener():
    return await quant.screener()


@app.get("/api/quant/ideas")
async def quant_ideas():
    return await quant.trade_ideas()


@app.get("/api/brief")
async def brief_ep():
    return await report.morning_brief()


# ------------------------------------------------------------------ daily market intelligence

@app.get("/api/reports")
async def reports_list():
    return {"reports": report.archive(), "status": report.status()}


@app.post("/api/reports/generate")
async def reports_generate():
    if report.STATUS["running"]:
        return {"started": False, "running": True}

    async def run():
        try:
            await report.generate("manual")
        except Exception:  # noqa: BLE001 - status records the error
            pass
    asyncio.create_task(run())
    await asyncio.sleep(0.2)
    return {"started": True, "running": True}


@app.get("/api/reports/file/{name}")
async def reports_file(name: str, download: bool = False):
    p = report.find(name)
    if not p:
        raise HTTPException(404, "report not found")
    return FileResponse(p, media_type="application/pdf", filename=name if download else None,
                        headers=None if download else {"Content-Disposition": f'inline; filename="{name}"'})


# ------------------------------------------------------------------ static frontend

if config.FRONTEND_DIST.exists():
    app.mount("/assets", StaticFiles(directory=config.FRONTEND_DIST / "assets"), name="assets")

    @app.get("/{full_path:path}")
    async def spa(full_path: str):
        if full_path.startswith("api/"):
            raise HTTPException(404)
        f = config.FRONTEND_DIST / full_path
        if full_path and f.is_file():
            return FileResponse(f)
        return FileResponse(config.FRONTEND_DIST / "index.html")
else:
    @app.get("/")
    async def root():
        return {"message": "Frontend not built. Run the build step (see README)."}
