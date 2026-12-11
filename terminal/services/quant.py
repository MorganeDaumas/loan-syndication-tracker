"""Analysis & backtests: asset analysis, long-term trend, bear/bull markets, seasonality, valuation (MVRV / proxy),
sentiment, calendar-year returns, correlations, technical screener, rule-based trade ideas and the morning brief.
Everything is computed from provider data; nothing is forecast or invented."""
from __future__ import annotations

import asyncio
import bisect
import math
import statistics
import time
from datetime import date, datetime, timedelta, timezone

from .. import core
from ..providers import yahoo
from .ratelab import _rsi, line_stats
from .research import daily_closes, fred_series, percentile_of

core.provider("coinmetrics", "Coin Metrics Community API (on-chain)", "https://docs.coinmetrics.io/api/v4")
core.provider("alternative", "Alternative.me Crypto Fear & Greed Index", "https://alternative.me/crypto/fear-and-greed-index/")

CM_ASSET = {"BTC-USD": "btc", "ETH-USD": "eth", "SOL-USD": "sol"}
CALENDAR_ASSETS = [
    ("DBC", "Commodities", "tr"), ("IWM", "US small caps", "tr"), ("QQQ", "Nasdaq 100", "tr"), ("MDY", "US mid caps", "tr"),
    ("EEM", "Emerging markets", "tr"), ("VEU", "World ex-USA", "tr"), ("SPY", "US large caps (S&P 500)", "tr"),
    ("URTH", "World equities (MSCI World)", "tr"), ("TLT", "US Treasuries long term", "tr"), ("LQD", "Investment-grade bonds", "tr"),
    ("HYG", "High-yield bonds", "tr"), ("BIL", "Cash (T-bills 1-3M)", "tr"), ("GLD", "Gold", "tr"),
    ("^FCHI", "CAC 40", "px"), ("^STOXX50E", "Euro Stoxx 50", "px"), ("^N225", "Nikkei 225", "px"), ("000001.SS", "Shanghai Composite", "px"),
    ("BTC-USD", "Bitcoin", "px"),
]
CORR_ASSETS = [("^GSPC", "S&P 500"), ("^STOXX50E", "Euro Stoxx 50"), ("^N225", "Nikkei 225"), ("EEM", "MSCI Emerging Markets"),
               ("^TNX", "US 10Y"), ("TLT", "UST 20Y+ ETF"), ("DX-Y.NYB", "DXY"), ("EURUSD=X", "EUR/USD"), ("USDJPY=X", "USD/JPY"),
               ("AUDUSD=X", "AUD/USD"), ("GC=F", "Gold"), ("CL=F", "WTI"), ("HG=F", "Copper"), ("^VIX", "VIX"), ("HYG", "US High Yield"),
               ("BTC-USD", "Bitcoin")]
YIELDS = {"^TNX", "^FVX", "^TYX", "^IRX"}
SCREEN = CORR_ASSETS + [("^NDX", "Nasdaq 100"), ("^FCHI", "CAC 40"), ("^GDAXI", "DAX"), ("^FTSE", "FTSE 100"), ("^SSMI", "SMI"),
                        ("^HSI", "Hang Seng"), ("GBPUSD=X", "GBP/USD"), ("USDCHF=X", "USD/CHF"), ("SI=F", "Silver"), ("BZ=F", "Brent"),
                        ("NG=F", "Natural gas"), ("ETH-USD", "Ethereum"), ("ZW=F", "Wheat"), ("ZC=F", "Corn"), ("XLU", "Utilities")]
BENNER = {"A": [1927, 1945, 1965, 1981, 1999, 2019, 2035, 2053],
          "B": [1926, 1935, 1945, 1953, 1962, 1972, 1980, 1989, 1999, 2007, 2016, 2026, 2034, 2043, 2053],
          "C": [1924, 1931, 1942, 1951, 1958, 1969, 1978, 1985, 1996, 2005, 2012, 2023, 2032, 2040, 2050, 2059]}


def _dated(closes: list[tuple[float, float]]) -> list[tuple[str, float]]:
    m = {}
    for t, v in closes:
        if v:
            m[datetime.fromtimestamp(t, timezone.utc).strftime("%Y-%m-%d")] = v
    return sorted(m.items())


async def history(sym: str, rng: str = "max") -> list[tuple[str, float]]:
    return _dated(await daily_closes(sym, rng))


async def adj_monthly(sym: str) -> list[tuple[str, float]]:
    """Month-end adjusted closes (dividends reinvested for ETFs)."""
    async def fetch():
        d = await yahoo.chart(sym, "max", "1mo")
        return [(c["t"], c.get("a") or c["c"]) for c in d["candles"] if (c.get("a") or c["c"])]
    e = await core.cached(f"q:mon:{sym}", 6 * 3600, fetch, persist=True)
    if not e.value:
        raise core.ProviderError(e.error or f"No monthly history for {sym}")
    m = {}
    for t, v in e.value:
        m[datetime.fromtimestamp(t, timezone.utc).strftime("%Y-%m")] = v
    return sorted(m.items())


def _sma_list(c: list[float], n: int) -> list[float | None]:
    out, s = [], 0.0
    for i, v in enumerate(c):
        s += v
        if i >= n:
            s -= c[i - n]
        out.append(s / n if i >= n - 1 else None)
    return out


def _drawdown(c: list[float]) -> list[float]:
    peak, out = -1e18, []
    for v in c:
        peak = max(peak, v)
        out.append((v / peak - 1) * 100)
    return out


RANGE_DAYS = {"1m": 21, "3m": 63, "6m": 126, "ytd": None, "1y": 252, "2y": 504, "5y": 1260}


async def asset(sym: str, rng: str = "1y") -> dict:
    async def build():
        s = await history(sym, "10y")
        c = [v for _, v in s]
        if len(c) < 30:
            raise core.ProviderError(f"Not enough history for {sym}")
        ma = {n: _sma_list(c, n) for n in (20, 50, 200)}
        if rng == "ytd":
            start = next((i for i, (d, _) in enumerate(s) if d >= f"{s[-1][0][:4]}-01-01"), 0)
        else:
            start = max(0, len(s) - 1 - RANGE_DAYS.get(rng, 252))
        sub = s[start:]
        cs = c[start:]
        r = [math.log(cs[i] / cs[i - 1]) for i in range(1, len(cs)) if cs[i - 1] > 0 and cs[i] > 0]
        vol = statistics.pstdev(r) * math.sqrt(252) * 100 if len(r) > 5 else None
        mu = statistics.mean(r) * 252 if r else None
        dd = _drawdown(cs)
        is_y = sym in YIELDS
        return {"symbol": sym, "range": rng, "dates": [d for d, _ in sub], "close": cs,
                "ma": {str(n): v[start:] for n, v in ma.items()}, "drawdown": dd,
                "stats": {"last": c[-1], "chg_1d": (c[-1] / c[-2] - 1) * 100, "perf": (cs[-1] / cs[0] - 1) * 100, "vol": vol,
                          "max_dd": min(dd), "sharpe": (mu * 100 / vol) if vol and mu is not None else None, "rsi14": _rsi(c[-150:]),
                          "as_of": s[-1][0], "is_yield": is_y},
                "source": "Yahoo Finance (daily closes)"}
    e = await core.cached(f"q:asset:{sym}:{rng}", 300, build)
    return core.envelope(e)


# ------------------------------------------------------------------------------------------ deep analysis

def _monthly_from_daily(s: list[tuple[str, float]]) -> list[tuple[str, float]]:
    m = {}
    for d, v in s:
        m[d[:7]] = v
    return sorted(m.items())


def long_term_trend(mon: list[tuple[str, float]], since: str | None) -> dict | None:
    pts = [(k, v) for k, v in mon if v > 0 and (not since or k >= since)]
    if len(pts) < 60:
        return None
    t0 = date.fromisoformat(pts[0][0] + "-01")
    xs = [(date.fromisoformat(k + "-01") - t0).days / 365.25 for k, _ in pts]
    ys = [math.log(v) for _, v in pts]
    mx, my = statistics.mean(xs), statistics.mean(ys)
    b = sum((x - mx) * (y - my) for x, y in zip(xs, ys)) / sum((x - mx) ** 2 for x in xs)
    a = my - b * mx
    res = [y - (a + b * x) for x, y in zip(xs, ys)]
    sd = statistics.pstdev(res)
    dev = [r / sd for r in res]
    imax = max(range(len(dev)), key=lambda i: dev[i])
    imin = min(range(len(dev)), key=lambda i: dev[i])
    years = xs[-1]
    return {"slope_pct": (math.exp(b) - 1) * 100, "start": pts[0][0], "years": years, "deviation": dev[-1],
            "pct_below": sum(1 for d in dev if d < dev[-1]) / len(dev) * 100,
            "record_over": {"sigma": dev[imax], "date": pts[imax][0]}, "record_under": {"sigma": dev[imin], "date": pts[imin][0]},
            "dates": [k + "-01" for k, _ in pts], "price": [v for _, v in pts],
            "trend": [math.exp(a + b * x) for x in xs],
            "bands": {k: [math.exp(a + b * x + k * sd) for x in xs] for k in (-2, -1, 1, 2)},
            "dev": dev, "trend_last": math.exp(a + b * xs[-1]), "short_history": years < 25}


def episodes(s: list[tuple[str, float]], threshold: float = 20.0) -> tuple[list[dict], list[dict], dict | None]:
    """Bear markets (≥threshold% decline peak→trough) and bull markets (trough → next peak), plus the current drawdown."""
    c = [v for _, v in s]
    bears, i, n = [], 0, len(c)
    peak_i = 0
    trough_i = 0
    in_bear = False
    for i in range(1, n):
        if not in_bear:
            if c[i] > c[peak_i]:
                peak_i = i
            elif c[i] / c[peak_i] - 1 <= -threshold / 100:
                in_bear = True
                trough_i = i
        else:
            if c[i] < c[trough_i]:
                trough_i = i
            if c[i] >= c[peak_i]:
                bears.append({"peak": peak_i, "trough": trough_i, "end": i})
                in_bear = False
                peak_i = i
    current = None
    if in_bear:
        bears.append({"peak": peak_i, "trough": trough_i, "end": None})
    dd_now = c[-1] / max(c) - 1
    gmax = max(range(n), key=lambda k: c[k])

    def path(a: int, b: int | None, max_years: float = 6.0):
        b = b if b is not None else n - 1
        d0 = date.fromisoformat(s[a][0])
        out = []
        step = max(1, (b - a) // 300)
        for k in range(a, b + 1, step):
            yrs = (date.fromisoformat(s[k][0]) - d0).days / 365.25
            if yrs > max_years:
                break
            out.append((round(yrs, 3), c[k] / c[a] * 100))
        return out

    bear_out = []
    for e in bears:
        dd = c[e["trough"]] / c[e["peak"]] - 1
        yrs = max((date.fromisoformat(s[e["trough"]][0]) - date.fromisoformat(s[e["peak"]][0])).days / 365.25, 1 / 52)
        bear_out.append({"label": f"{s[e['peak']][0][:4]}–{s[e['end']][0][:4] if e['end'] else 'today'}", "peak": s[e["peak"]][0],
                         "trough": s[e["trough"]][0], "end": s[e["end"]][0] if e["end"] else None, "drawdown": dd * 100,
                         "ann": ((1 + dd) ** (1 / yrs) - 1) * 100, "path": path(e["peak"], e["end"] or (n - 1)), "ongoing": e["end"] is None})
    bulls = []
    starts = [e["trough"] for e in bears] or [0]
    for k, t in enumerate(starts):
        nxt_peak = bears[k + 1]["peak"] if k + 1 < len(bears) else (n - 1)
        if nxt_peak <= t:
            continue
        gain = c[nxt_peak] / c[t] - 1
        yrs = max((date.fromisoformat(s[nxt_peak][0]) - date.fromisoformat(s[t][0])).days / 365.25, 1 / 12)
        bulls.append({"label": f"{s[t][0][:4]}–{s[nxt_peak][0][:4] if k + 1 < len(bears) else 'today'}", "trough": s[t][0],
                      "peak": s[nxt_peak][0], "gain": gain * 100, "ann": ((1 + gain) ** (1 / yrs) - 1) * 100,
                      "path": path(t, nxt_peak, 15.0), "ongoing": k + 1 >= len(bears)})
    worst = sorted([b for b in bear_out if not b["ongoing"]], key=lambda b: b["drawdown"])[:3]
    if dd_now <= -0.10:
        cur = next((b for b in bear_out if b["ongoing"]), None)
        if cur is None:
            cur = {"label": f"{s[gmax][0][:4]}–today", "peak": s[gmax][0], "trough": s[-1][0], "end": None, "drawdown": dd_now * 100,
                   "ann": None, "path": path(gmax, n - 1), "ongoing": True}
        current = cur
    best = sorted(bulls, key=lambda b: -b["gain"])[:3]
    return worst, best, current


def calendar_year_returns(mon: list[tuple[str, float]]) -> dict[int, float]:
    ye = {}
    for k, v in mon:
        ye[int(k[:4])] = v
    yrs = sorted(ye)
    return {y: (ye[y] / ye[y - 1] - 1) * 100 for y in yrs if y - 1 in ye}


def cycles(mon: list[tuple[str, float]]) -> dict:
    yr = calendar_year_returns(mon)
    cur_year = date.today().year
    full = {y: r for y, r in yr.items() if y < cur_year}
    span = (max(full) - min(full) + 1) if full else 0
    out = {"years": span, "enough": span >= 30}
    if span >= 30:
        dec, pres = [], []
        for k in range(10):
            xs = [r for y, r in full.items() if y % 10 == k]
            dec.append({"digit": k, "avg": statistics.mean(xs) if xs else None, "median": statistics.median(xs) if xs else None,
                        "pos": sum(x > 0 for x in xs) / len(xs) * 100 if xs else None, "n": len(xs)})
        names = {1: "Year 1 (post-election)", 2: "Year 2 (midterm)", 3: "Year 3 (pre-election)", 4: "Year 4 (election)"}
        for k in (1, 2, 3, 4):
            xs = [r for y, r in full.items() if (y % 4 or 4) == k]
            pres.append({"year": k, "label": names[k], "avg": statistics.mean(xs) if xs else None,
                         "median": statistics.median(xs) if xs else None, "pos": sum(x > 0 for x in xs) / len(xs) * 100 if xs else None, "n": len(xs)})
        out.update({"decennial": dec, "presidential": pres, "current_digit": cur_year % 10, "current_pres": cur_year % 4 or 4})
    nxt = {k: [y for y in v if y >= cur_year][:4] for k, v in BENNER.items()}
    out["benner"] = nxt
    return out


def seasonality(s: list[tuple[str, float]], years: int = 15) -> dict:
    today = date.fromisoformat(s[-1][0])
    first_year = today.year - years
    by_year: dict[int, list[tuple[date, float]]] = {}
    for d, v in s:
        dd = date.fromisoformat(d)
        if dd.year >= first_year - 1:
            by_year.setdefault(dd.year, []).append((dd, v))
    yrs = [y for y in sorted(by_year) if y >= first_year and y - 1 in by_year]
    # average year path (day-of-year grid, forward-filled)
    paths = {}
    for y in yrs:
        base = by_year[y - 1][-1][1]
        grid, last, k = [], None, 0
        pts = by_year[y]
        for doy in range(1, 367):
            while k < len(pts) and pts[k][0].timetuple().tm_yday <= doy:
                last = (pts[k][1] / base - 1) * 100
                k += 1
            grid.append(last)
        paths[y] = grid
    complete = [y for y in yrs if y < today.year]
    avg_path, med_path = [], []
    for i in range(366):
        vals = [paths[y][i] for y in complete if paths[y][i] is not None]
        avg_path.append(statistics.mean(vals) if vals else None)
        med_path.append(statistics.median(vals) if vals else None)
    cur_path = paths.get(today.year, [])
    tdoy = today.timetuple().tm_yday
    cur_path = [v if i < tdoy else None for i, v in enumerate(cur_path)]
    # next 30 days, year by year
    ords = [date.fromisoformat(d).toordinal() for d, _ in s]
    vals = [v for _, v in s]
    last_ord = ords[-1]

    def val_at(d: date) -> float | None:
        k = bisect.bisect_right(ords, d.toordinal()) - 1
        return vals[k] if k >= 0 else None

    def ret_between(y: int, d0: date, d1: date) -> float | None:
        if d1.toordinal() > last_ord or d0.toordinal() < ords[0]:
            return None
        a, b = val_at(d0), val_at(d1)
        return (b / a - 1) * 100 if a and b else None
    nxt = []
    for y in complete:
        try:
            d0 = today.replace(year=y)
        except ValueError:
            d0 = today.replace(year=y, day=28)
        r = ret_between(y, d0, d0 + timedelta(days=30))
        if r is not None:
            nxt.append({"year": y, "ret": r})
    nvals = [x["ret"] for x in nxt]
    nxt_stats = {"avg": statistics.mean(nvals) if nvals else None, "median": statistics.median(nvals) if nvals else None,
                 "pos": sum(v > 0 for v in nvals) / len(nvals) * 100 if nvals else None, "n": len(nvals),
                 "window": f"{today.strftime('%d/%m')} → {(today + timedelta(days=30)).strftime('%d/%m')}"}
    # monthly statistics (complete months only)
    mon = {}
    for d, v in s:
        mon[d[:7]] = v
    mk = sorted(mon)
    mrets = {}
    for i in range(1, len(mk)):
        k = mk[i]
        if k >= f"{first_year}-01" and k < today.strftime("%Y-%m"):
            mrets.setdefault(int(k[5:]), []).append(mon[k] / mon[mk[i - 1]] - 1)
    months = []
    for m in range(1, 13):
        xs = [x * 100 for x in mrets.get(m, [])]
        pos = [x for x in xs if x > 0]
        neg = [x for x in xs if x <= 0]
        months.append({"month": m, "avg": statistics.mean(xs) if xs else None, "avg_pos": statistics.mean(pos) if pos else None,
                       "avg_neg": statistics.mean(neg) if neg else None, "pct_pos": len(pos) / len(xs) * 100 if xs else None,
                       "pct_neg": len(neg) / len(xs) * 100 if xs else None, "n_pos": len(pos), "n_neg": len(neg), "n": len(xs)})
    allm = [x * 100 for v in mrets.values() for x in v]
    summary = {"avg": statistics.mean(allm) if allm else None,
               "avg_pos": statistics.mean([x for x in allm if x > 0]) if allm else None,
               "avg_neg": statistics.mean([x for x in allm if x <= 0]) if allm else None,
               "pct_pos": sum(x > 0 for x in allm) / len(allm) * 100 if allm else None, "n": len(allm),
               "from": f"{first_year}-01", "to": (today.replace(day=1) - timedelta(days=1)).strftime("%Y-%m")}
    # most regular seasonal windows (≥70 % of years in the same direction, ≥8 years)
    cands = []
    for length in (14, 30, 45, 60):
        for doy in range(1, 366, 3):
            rs = []
            for y in complete:
                d0 = date(y, 1, 1) + timedelta(days=doy - 1)
                r = ret_between(y, d0, d0 + timedelta(days=length))
                if r is not None:
                    rs.append(r)
            if len(rs) < 8:
                continue
            p = sum(r > 0 for r in rs) / len(rs)
            avg = statistics.mean(rs)
            if p >= 0.7 and avg > 0:
                cands.append(("Bullish", doy, length, avg, p, len(rs)))
            elif p <= 0.3 and avg < 0:
                cands.append(("Bearish", doy, length, avg, p, len(rs)))
    chosen = []
    for kind, limit in (("Bullish", 5), ("Bearish", 3)):
        pool = sorted([c for c in cands if c[0] == kind], key=lambda c: (-abs(c[4] - 0.5), -abs(c[3])))
        taken: list[tuple[int, int]] = []
        for c in pool:
            a, b = c[1], c[1] + c[2]
            if any(not (b <= x or a >= y) for x, y in taken):
                continue
            taken.append((a, b))
            d0 = date(2001, 1, 1) + timedelta(days=c[1] - 1)
            d1 = d0 + timedelta(days=c[2])
            chosen.append({"type": kind, "window": f"{d0.strftime('%d/%m')} → {d1.strftime('%d/%m')}", "days": c[2],
                           "avg": c[3], "pct_pos": c[4] * 100, "years": c[5]})
            if len(taken) >= limit:
                break
    return {"years": years, "avg_path": avg_path, "median_path": med_path, "current_path": cur_path,
            "complete_years": f"{complete[0]}–{complete[-1]}" if complete else None, "current_year": today.year,
            "today_doy": tdoy, "next30": nxt, "next30_stats": nxt_stats, "months": months, "summary": summary, "windows": chosen,
            "current_month": today.month}


async def coinmetrics(sym: str) -> list[dict] | None:
    asset_id = CM_ASSET.get(sym)
    if not asset_id:
        return None

    async def fetch():
        rows, token = [], None
        url = "https://community-api.coinmetrics.io/v4/timeseries/asset-metrics"
        for _ in range(12):
            params = {"assets": asset_id, "metrics": "CapMVRVCur,CapMrktCurUSD,PriceUSD", "frequency": "1d", "page_size": 10000,
                      "start_time": "2010-07-18"}
            if token:
                params["next_page_token"] = token
            j = await core.http_get(url, provider_name="coinmetrics", params=params, expect="json", timeout=40)
            for r in j.get("data", []):
                try:
                    rows.append({"d": r["time"][:10], "mvrv": float(r["CapMVRVCur"]), "mc": float(r["CapMrktCurUSD"]), "px": float(r["PriceUSD"])})
                except (KeyError, TypeError, ValueError):
                    pass
            token = j.get("next_page_token")
            if not token:
                break
        if not rows:
            raise core.ProviderError("Coin Metrics returned no data")
        return rows
    e = await core.cached(f"cm:{asset_id}", 12 * 3600, fetch, persist=True)
    return e.value


def mvrv_from_cm(rows: list[dict]) -> dict:
    out_d, z, px, real = [], [], [], []
    n = 0
    mean = m2 = 0.0
    for r in rows:
        if r["mvrv"] <= 0:
            continue
        rc = r["mc"] / r["mvrv"]
        n += 1
        delta = r["mc"] - mean
        mean += delta / n
        m2 += delta * (r["mc"] - mean)
        sd = math.sqrt(m2 / n) if n > 1 else 0
        if n > 365 and sd > 0:
            out_d.append(r["d"])
            z.append((r["mc"] - rc) / sd)
            px.append(r["px"])
            real.append(r["px"] / r["mvrv"])
    return {"dates": out_d, "z": z, "price": px, "realized": real}


def proxy_valuation(s: list[tuple[str, float]], years: int) -> dict:
    n = int(252 * years)
    c = [v for _, v in s]
    ma = _sma_list(c, n)
    gaps = [(s[i][0], c[i], ma[i]) for i in range(len(c)) if ma[i]]
    devs = [p / m - 1 for _, p, m in gaps]
    z, dts, px, base = [], [], [], []
    mean = m2 = 0.0
    k = 0
    for (d, p, m), x in zip(gaps, devs):
        k += 1
        dl = x - mean
        mean += dl / k
        m2 += dl * (x - mean)
        sd = math.sqrt(m2 / k) if k > 1 else 0
        if k > 250 and sd > 0:
            z.append((x - mean) / sd)
            dts.append(d)
            px.append(p)
            base.append(m)
    return {"dates": dts, "z": z, "price": px, "realized": base}


async def fear_greed() -> dict | None:
    async def fetch():
        j = await core.http_get("https://api.alternative.me/fng/", provider_name="alternative", params={"limit": 400, "format": "json"}, expect="json")
        pts = sorted((datetime.fromtimestamp(int(x["timestamp"]), timezone.utc).strftime("%Y-%m-%d"), int(x["value"]), x.get("value_classification")) for x in j.get("data", []))
        return pts
    e = await core.cached("fng:crypto", 3 * 3600, fetch, persist=True)
    if not e.value:
        return None
    pts = e.value
    wk = pts[-8][1] if len(pts) > 7 else None
    return {"value": pts[-1][1], "label": pts[-1][2], "date": pts[-1][0], "chg_1w": pts[-1][1] - wk if wk is not None else None,
            "points": [(d, v) for d, v, _ in pts[-365:]], "source": "Alternative.me Crypto Fear & Greed Index"}


async def deep(sym: str, since: str = "all", seas_years: int = 15, cost_years: int = 1) -> dict:
    async def build():
        s = await history(sym, "max")
        if len(s) < 300:
            raise core.ProviderError(f"Not enough history for {sym}")
        mon = _monthly_from_daily(s)
        start_map = {"all": None, "1930": "1930-01", "1950": "1950-01", "1990": "1990-01"}
        trend = long_term_trend(mon, start_map.get(since))
        bears, bulls, current = episodes(s, 20.0)
        cyc = cycles(mon)
        seas = seasonality(s, seas_years)
        # valuation
        val = None
        method = None
        cm = None
        try:
            cm = await coinmetrics(sym)
        except Exception:  # noqa: BLE001
            cm = None
        if cm:
            val = mvrv_from_cm(cm)
            method = "on-chain"
        else:
            val = proxy_valuation(s, cost_years)
            method = "proxy"
        vz = val["z"]
        valuation = None
        if vz:
            pct = percentile_of(vz, vz[-1])
            hi = 7.0 if method == "on-chain" and sym == "BTC-USD" else (sorted(vz)[int(len(vz) * 0.95)] if len(vz) > 20 else None)
            lo = 0.0 if method == "on-chain" and sym == "BTC-USD" else (sorted(vz)[int(len(vz) * 0.05)] if len(vz) > 20 else None)
            step = max(1, len(vz) // 900)
            valuation = {"method": method, "z": vz[-1], "pct": pct, "expensive": hi, "cheap": lo,
                         "price_vs_cost": (val["price"][-1] / val["realized"][-1] - 1) * 100,
                         "as_of": val["dates"][-1], "dates": val["dates"][::step], "zs": vz[::step], "price": val["price"][::step],
                         "cost": val["realized"][::step], "cost_years": cost_years,
                         "source": "Coin Metrics Community API (MVRV, realised cap)" if method == "on-chain" else f"Yahoo Finance; cost basis proxy = {cost_years}-year moving average"}
        fg = await fear_greed() if sym in CM_ASSET or sym.endswith("-USD") else None
        # rule-based view
        score, notes, signals = 0.0, {}, 0
        if valuation:
            z = valuation["z"]
            if valuation["cheap"] is not None and z <= valuation["cheap"]:
                pts, txt = 2, "in the cheapest 5% of its history"
            elif valuation["expensive"] is not None and z >= valuation["expensive"]:
                pts, txt = -2, "in the most expensive 5% of its history"
            elif (valuation["pct"] or 50) <= 25:
                pts, txt = 1, "rather cheap"
            elif (valuation["pct"] or 50) >= 75:
                pts, txt = -1, "rather expensive"
            else:
                pts, txt = 0, "around its historical norm"
            score += pts
            signals += pts != 0
            notes["valuation"] = f"Z = {z:+.2f}, higher than {valuation['pct']:.0f}% of history: {txt}"
        ns = seas["next30_stats"]
        if ns["pos"] is not None:
            p = ns["pos"]
            pts = 2 if p >= 75 else -2 if p <= 25 else 0
            score += pts
            signals += pts != 0
            notes["seasonality"] = (f"next 30 days: {ns['avg']:+.1f}% on average, up in {p:.0f}% of the last {ns['n']} years: "
                                    + ("strong seasonal tailwind" if pts > 0 else "strong seasonal headwind" if pts < 0 else "no net seasonal bias"))
        if fg:
            v = fg["value"]
            pts = 0.5 if v <= 25 else -0.5 if v >= 75 else 0
            score += pts
            signals += pts != 0
            notes["sentiment"] = f"Crypto Fear & Greed {v}/100 ({fg['label']}): " + ("extreme fear (contrarian positive)" if pts > 0 else "extreme greed (contrarian negative)" if pts < 0 else "no excess")
        if score >= 3 and signals >= 2:
            verdict = "STRONG BUY BIAS"
        elif score >= 1.5 and signals >= 2:
            verdict = "BUY BIAS"
        elif score <= -3 and signals >= 2:
            verdict = "STRONG SELL BIAS"
        elif score <= -1.5 and signals >= 2:
            verdict = "SELL BIAS"
        else:
            verdict = "NEUTRAL" + (" (bullish tilt)" if score > 0 else " (bearish tilt)" if score < 0 else "")
        tl = {k: v for k, v in (trend or {}).items()} if trend else None
        if tl:
            step = max(1, len(tl["dates"]) // 700)
            for k in ("dates", "price", "trend", "dev"):
                tl[k] = tl[k][::step]
            tl["bands"] = {str(k): v[::step] for k, v in tl["bands"].items()}
        return {"symbol": sym, "as_of": s[-1][0], "first": s[0][0], "trend": tl, "bears": bears, "bulls": bulls, "current_bear": current,
                "cycles": cyc, "seasonality": seas, "valuation": valuation, "fear_greed": fg,
                "view": {"verdict": verdict, "score": score, "notes": notes,
                         "rules": "Valuation: +2 if the z-score is in the cheapest 5% of its history (≤ 0 for Bitcoin's on-chain MVRV), −2 in the "
                                  "most expensive 5% (≥ 7 for Bitcoin), ±1 in the cheapest/most expensive quartile. Seasonality: +2 if the asset rose "
                                  "over the next 30 days in ≥ 75% of past years, −2 if it fell in ≥ 75%. Sentiment (weight ½, contrarian): +½ at "
                                  "extreme fear (≤ 25), −½ at extreme greed (≥ 75). At least two concordant signals required: buy bias from +1.5, "
                                  "strong from +3 (symmetric for sell). Educational rule-based view, not investment advice."},
                "source": "Yahoo Finance (maximum available history)"}
    e = await core.cached(f"q:deep:{sym}:{since}:{seas_years}:{cost_years}", 3600, build, persist=True)
    return core.envelope(e)


# ------------------------------------------------------------------------------------------ backtests & screens

async def calendar(since: int = 2016) -> dict:
    async def build():
        res = await asyncio.gather(*(adj_monthly(s) for s, _, _ in CALENDAR_ASSETS), return_exceptions=True)
        rows = []
        cur_year = date.today().year
        for (sym, nm, kind), mon in zip(CALENDAR_ASSETS, res):
            if isinstance(mon, Exception) or not mon:
                rows.append({"symbol": sym, "name": nm, "kind": kind, "error": str(mon)})
                continue
            yr = calendar_year_returns(mon)
            rows.append({"symbol": sym, "name": nm, "kind": kind, "years": {str(y): r for y, r in yr.items() if y >= 2000},
                         "first": mon[0][0], "last_month": mon[-1][0]})
        return {"rows": rows, "current_year": cur_year,
                "note": "Year return = year-end close / previous year-end close − 1. ETFs use adjusted closes (dividends reinvested, fees "
                        "deducted). CAC 40, Euro Stoxx 50, Nikkei, Shanghai: price indices in local currency, dividends not reinvested. "
                        "Bitcoin in USD. Annualised = constant rate giving the cumulative return. Source: Yahoo Finance (LIVE)."}
    e = await core.cached("q:calendar", 6 * 3600, build, persist=True)
    env = core.envelope(e)
    d = env.get("data")
    if d:
        cy = d["current_year"]
        for r in d["rows"]:
            ys = r.get("years") or {}
            sel = [ys[str(y)] for y in range(since, cy + 1) if str(y) in ys]
            if sel:
                cum = 1.0
                for x in sel:
                    cum *= 1 + x / 100
                n_years = len([y for y in range(since, cy) if str(y) in ys]) + (date.today().timetuple().tm_yday / 365 if str(cy) in ys else 0)
                r["cum"] = (cum - 1) * 100
                r["ann"] = (cum ** (1 / n_years) - 1) * 100 if n_years > 0 else None
        d["since"] = since
    return env


async def _returns_table(assets: list[tuple[str, str]], rng: str = "2y") -> tuple[list[str], dict[str, list[float]], dict[str, str]]:
    res = await asyncio.gather(*(history(s, rng) for s, _ in assets), return_exceptions=True)
    maps = {s: dict(r) for (s, _), r in zip(assets, res) if not isinstance(r, Exception) and r}
    names = {s: n for s, n in assets if s in maps}
    if not maps:
        return [], {}, {}
    # union of trading days, forward fill within each series (handles different holidays / 24-7 crypto)
    days = sorted(set().union(*[set(m) for m in maps.values()]))
    start = max(min(m) for m in maps.values())
    days = [d for d in days if d >= start and datetime.fromisoformat(d).weekday() < 5]
    rets = {}
    for s, m in maps.items():
        last, col = None, []
        for d in days:
            last = m.get(d, last)
            col.append(last)
        if s in YIELDS:
            rets[s] = [(col[i] - col[i - 1]) for i in range(1, len(col))]
        else:
            rets[s] = [(col[i] / col[i - 1] - 1) if col[i - 1] else 0 for i in range(1, len(col))]
    return days[1:], rets, names


async def correlation(window: int = 120, a: str = "^GSPC", b: str = "^TNX") -> dict:
    async def build():
        days, rets, names = await _returns_table(CORR_ASSETS, "2y")
        if not days:
            raise core.ProviderError("No price history available for the correlation matrix")
        return {"days": days, "rets": rets, "names": names}
    e = await core.cached("q:corrbase", 1800, build)
    if e.value is None:
        return core.envelope(e)
    days, rets, names = e.value["days"], e.value["rets"], e.value["names"]
    keys = [s for s, _ in CORR_ASSETS if s in rets]

    def corr(x, y):
        try:
            return statistics.correlation(x, y)
        except statistics.StatisticsError:
            return None
    w = min(window, len(days))
    mat = [[(round(corr(rets[p][-w:], rets[q][-w:]), 2) if p != q else 1.0) for q in keys] for p in keys]
    roll = []
    if a in rets and b in rets:
        for i in range(60, len(days) + 1):
            c = corr(rets[a][i - 60:i], rets[b][i - 60:i])
            if c is not None:
                roll.append((days[i - 1], c))
    vals = [v for _, v in roll]
    return {"data": {"symbols": keys, "names": [names[k] for k in keys], "matrix": mat, "window": w, "a": a, "b": b,
                     "a_name": names.get(a, a), "b_name": names.get(b, b), "rolling": roll,
                     "stats": {"last": vals[-1], "mean": statistics.mean(vals), "min": min(vals), "max": max(vals)} if vals else None,
                     "note": "Daily returns; for yields (US 10Y) daily changes in yield are used, not price returns.",
                     "assets": [{"symbol": s, "name": n} for s, n in CORR_ASSETS]},
            "fetched_at": e.fetched_at, "stale": bool(e.error), "error": e.error}


async def screener() -> dict:
    async def build():
        res = await asyncio.gather(*(history(s, "2y") for s, _ in SCREEN), return_exceptions=True)
        rows = []
        for (sym, nm), s in zip(SCREEN, res):
            if isinstance(s, Exception) or len(s) < 210:
                continue
            r = line_stats(nm, sym, s)
            c = [v for _, v in s]
            sig = []
            if (r.get("rsi14") or 50) >= 70:
                sig.append("RSI overbought")
            if (r.get("rsi14") or 50) <= 30:
                sig.append("RSI oversold")
            if (r.get("z50") or 0) >= 2:
                sig.append("z-score ≥ +2")
            if (r.get("z50") or 0) <= -2:
                sig.append("z-score ≤ −2")
            if c[-1] >= r["high_52w"] * 0.995:
                sig.append("52-week high")
            if c[-1] <= r["low_52w"] * 1.005:
                sig.append("52-week low")
            if abs(r.get("sigma_1d") or 0) >= 2:
                sig.append(f"{r['sigma_1d']:+.1f}σ daily move")
            m50, m200 = _sma_list(c, 50), _sma_list(c, 200)
            for k in range(len(c) - 10, len(c)):
                if m50[k - 1] and m200[k - 1] and m50[k] and m200[k]:
                    if m50[k - 1] <= m200[k - 1] and m50[k] > m200[k]:
                        sig.append("Golden cross (50/200)")
                    if m50[k - 1] >= m200[k - 1] and m50[k] < m200[k]:
                        sig.append("Death cross (50/200)")
            r["signals"] = sig
            rows.append(r)
        return {"rows": rows, "ts": time.time()}
    e = await core.cached("q:screener", 300, build, persist=True)
    return core.envelope(e)


def _hit_rate(c: list[float], cond, horizon: int, direction: int) -> tuple[float | None, int, float | None]:
    hits = tot = 0
    for i in range(200, len(c) - horizon):
        if cond(i):
            tot += 1
            hits += (c[i + horizon] - c[i]) * direction > 0
    base = [(c[i + horizon] - c[i]) * direction > 0 for i in range(200, len(c) - horizon)]
    return (hits / tot if tot else None), tot, (sum(base) / len(base) if base else None)


def _z_series(c: list[float], i: int, n: int = 50) -> float | None:
    if i < n:
        return None
    w = c[i - n + 1:i + 1]
    sd = statistics.pstdev(w)
    return (c[i] - statistics.mean(w)) / sd if sd else None


def _rsi_at(c: list[float], i: int) -> float | None:
    return _rsi(c[max(0, i - 150):i + 1])


async def trade_ideas() -> dict:
    """Transparent quantitative rules, each with a 12-year historical check (hit rate vs unconditional base rate)."""
    async def build():
        ideas = []
        universe = [("DX-Y.NYB", "DXY", "FX"), ("EURUSD=X", "EUR/USD", "FX"), ("GBPUSD=X", "GBP/USD", "FX"), ("USDJPY=X", "USD/JPY", "FX"),
                    ("AUDUSD=X", "AUD/USD", "FX"), ("^GSPC", "S&P 500", "EQUITIES"), ("^STOXX50E", "Euro Stoxx 50", "EQUITIES"),
                    ("GC=F", "Gold", "COMMODITIES"), ("CL=F", "WTI", "COMMODITIES"), ("HG=F", "Copper", "COMMODITIES"), ("BTC-USD", "Bitcoin", "CRYPTO")]
        res = await asyncio.gather(*(history(s, "max") for s, _, _ in universe), return_exceptions=True)
        for (sym, nm, ac), s in zip(universe, res):
            if isinstance(s, Exception) or len(s) < 600:
                continue
            c = [v for _, v in s][-252 * 12:]
            i = len(c) - 1
            z, rsi = _z_series(c, i), _rsi_at(c, i)
            ret1m = (c[-1] / c[-22] - 1) * 100
            if z is not None and rsi is not None and z >= 2 and rsi >= 70:
                hr, n, br = _hit_rate(c, lambda k: (_z_series(c, k) or 0) >= 2 and (_rsi_at(c, k) or 0) >= 70, 10, -1)
                ideas.append({"asset_class": ac, "symbol": sym, "title": f"{nm} overextended: monetise the rally",
                              "trigger": f"z-score 50d {z:+.1f}, RSI {rsi:.0f}, {ret1m:+.2f}% over 1 month",
                              "thesis": "Price is more than two standard deviations above its 50-day average: the risk/reward of a new purchase deteriorates.",
                              "implementation": "For holders: overwrite (sell OTM calls) or a zero-cost collar to lock in gains.",
                              "risk": "Trends can stay stretched longer than expected.", "direction": "SHORT / HEDGE",
                              "hit_rate": hr, "signals": n, "base_rate": br, "horizon": "10 trading days"})
            elif z is not None and rsi is not None and z <= -2 and rsi <= 30:
                hr, n, br = _hit_rate(c, lambda k: (_z_series(c, k) or 0) <= -2 and (_rsi_at(c, k) or 100) <= 30, 10, 1)
                ideas.append({"asset_class": ac, "symbol": sym, "title": f"{nm} oversold: play the rebound with defined risk",
                              "trigger": f"z-score 50d {z:+.1f}, RSI {rsi:.0f}, {ret1m:+.2f}% over 1 month",
                              "thesis": "The decline is statistically stretched in the short term: the asymmetry favours a technical rebound.",
                              "implementation": "1–3 month call spread, or sell puts to enter at a better price.",
                              "risk": "Fundamental break (the market is right to sell).", "direction": "LONG",
                              "hit_rate": hr, "signals": n, "base_rate": br, "horizon": "10 trading days"})
        # rates: US 2s10s 1-month change
        try:
            t = await fred_series("T10Y2Y", "2010-01-01")
            v = [x * 100 for _, x in t]
            ch = v[-1] - v[-22]
            if abs(ch) >= 15:
                flat = ch < 0
                hits = tot = 0
                base_hits = base_tot = 0
                for k in range(22, len(v) - 21):
                    fwd = v[k + 21] - v[k]
                    base_tot += 1
                    base_hits += (fwd < 0) if flat else (fwd > 0)
                    if (v[k] - v[k - 21] <= -15) if flat else (v[k] - v[k - 21] >= 15):
                        tot += 1
                        hits += (fwd < 0) if flat else (fwd > 0)
                ideas.append({"asset_class": "RATES", "symbol": "T10Y2Y", "title": f"US curve {'flattening' if flat else 'steepening'}: {'flattener' if flat else 'steepener'} 2s10s",
                              "trigger": f"2s10s at {v[-1]:+.0f} bp, {ch:+.0f} bp over 1 month",
                              "thesis": "The curve is moving decisively: the market prices " + ("tighter policy or slower growth ahead." if flat else "rate cuts or higher term premium."),
                              "implementation": ("DV01-weighted flattener; for a corporate client, lock in long-term funding costs now." if flat
                                                 else "DV01-weighted steepener; for a corporate client, favour floating-rate funding."),
                              "risk": "Dovish surprise or a rise in the term premium." if flat else "Hawkish surprise compressing the long end.",
                              "direction": "FLATTENER" if flat else "STEEPENER", "hit_rate": hits / tot if tot >= 15 else None, "signals": tot,
                              "base_rate": base_hits / base_tot if base_tot else None, "horizon": "1 month"})
        except Exception:  # noqa: BLE001
            pass
        # credit carry
        try:
            hy = await fred_series("BAMLH0A0HYM2", "2015-01-01")
            vals = [x for d, x in hy if d >= (date.today() - timedelta(days=365 * 3)).isoformat()]
            pct = percentile_of(vals, hy[-1][1])
            if pct is not None and pct >= 85:
                ideas.append({"asset_class": "CREDIT", "symbol": "BAMLH0A0HYM2", "title": "Wide HY spreads: attractive carry",
                              "trigger": f"US HY OAS {hy[-1][1] * 100:.0f} bp, 3-year percentile {pct:.0f}%",
                              "thesis": "The spread already embeds a stress scenario: carry more than compensates the expected default risk.",
                              "implementation": "Target-maturity HY fund, or a credit-linked note on a credit basket.",
                              "risk": "Recession with rising defaults.", "direction": "LONG CREDIT", "hit_rate": None, "signals": 0,
                              "base_rate": None, "horizon": "6–12 months", "qualitative": True})
            elif pct is not None and pct <= 15:
                ideas.append({"asset_class": "CREDIT", "symbol": "BAMLH0A0HYM2", "title": "Tight HY spreads: little cushion",
                              "trigger": f"US HY OAS {hy[-1][1] * 100:.0f} bp, 3-year percentile {pct:.0f}%",
                              "thesis": "Spreads are near cyclical tights: limited compensation for a deterioration.",
                              "implementation": "Move up in quality (IG), or buy protection via a CDX HY payer.",
                              "risk": "Spreads can stay tight for long in an expansion.", "direction": "UNDERWEIGHT HY", "hit_rate": None,
                              "signals": 0, "base_rate": None, "horizon": "6–12 months", "qualitative": True})
        except Exception:  # noqa: BLE001
            pass
        for it in ideas:
            hr, br = it.get("hit_rate"), it.get("base_rate")
            if it.get("qualitative"):
                it["backtest"] = "No backtest for this rule (qualitative signal)."
                it["conviction"] = "MEDIUM"
            elif hr is None:
                it["backtest"] = f"Historical check: only {it['signals']} past signals — insufficient for a hit rate."
                it["conviction"] = "LOW"
            else:
                edge = hr - (br or 0.5)
                it["backtest"] = (f"12-year history: {hr * 100:.0f}% success over {it['signals']} signals vs {(br or 0) * 100:.0f}% without the signal: "
                                  + ("the signal helps." if edge > 0.03 else "the signal adds nothing." if edge > -0.03 else "the signal has historically hurt."))
                it["conviction"] = "HIGH" if edge > 0.10 and it["signals"] >= 30 else "MEDIUM" if edge > 0.03 else "LOW"
        return {"ideas": ideas, "ts": time.time(),
                "method": "Each rule is evaluated on the last 12 years of daily data: success = the move over the stated horizon went "
                          "in the idea's direction. The base rate is the same statistic on all days. Educational, not a recommendation."}
    e = await core.cached("q:ideas", 900, build, persist=True)
    return core.envelope(e)
