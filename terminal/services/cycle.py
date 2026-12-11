"""US business cycle & recession monitor (shared by the website and the PDF).

Method (transparent, uses only data known at each date):
  * Each FRED indicator is converted to a monthly series and transformed (level, y/y %, 6-month change…).
  * It is then z-scored against its own trailing 10-year (120-month) window, and signed so that a
    positive value always means stronger activity.
  * Leading / coincident / lagging composites = average of the signed z-scores of their family (CFA /
    Conference Board classification). They are smoothed with a 3-month average for the cycle clock.
  * Cycle clock (OECD-style): x = coincident composite (activity vs trend), y = leading composite
    (momentum). Recovery (x<0, y>0) → Expansion (x>0, y>0) → Late cycle (x>0, y<0) → Contraction (x<0, y<0).
  * Recession probability: New York Fed term-spread probit P = Φ(−0.5333 − 0.6330 × (10Y − 3M)),
    approximated with FRED T10Y3M (constant-maturity 3M); plus Chauvet-Piger smoothed probabilities
    (FRED RECPROUSM156N) and the real-time Sahm rule (FRED SAHMREALTIME).
  * Asset returns by phase: monthly total returns (adjusted closes) grouped by the phase known the
    previous month (publication lag), annualised = mean monthly return × 12.
"""
from __future__ import annotations

import asyncio
import math
import statistics
import time
from datetime import date, datetime, timezone

from .. import core
from ..providers import yahoo
from .ratelab import recessions
from .research import fred_series

# id, name, FRED id, family, transform, sign, unit
INDICATORS = [
    ("slope_3m", "10Y – 3M slope (pts)", "T10Y3M", "Leading", "level", 1, "pts"),
    ("slope_2y", "10Y – 2Y slope (pts)", "T10Y2Y", "Leading", "level", 1, "pts"),
    ("permits", "Building permits (y/y)", "PERMIT", "Leading", "yoy", 1, "%"),
    ("hours", "Avg weekly hours, manufacturing (6m chg, h)", "AWHMAN", "Leading", "chg6", 1, "h"),
    ("claims", "Initial jobless claims (y/y)", "ICSA", "Leading", "yoy", -1, "%"),
    ("sentiment", "Consumer sentiment (6m chg)", "UMCSENT", "Leading", "chg6", 1, "pts"),
    ("hy", "High-yield spread (6m chg, pts)", "BAMLH0A0HYM2", "Leading", "chg6", -1, "pts"),
    ("payrolls", "Nonfarm payrolls (6m annualised)", "PAYEMS", "Coincident", "ann6", 1, "%"),
    ("indpro", "Industrial production (y/y)", "INDPRO", "Coincident", "yoy", 1, "%"),
    ("capacity", "Capacity utilisation vs 10Y avg (pts)", "TCU", "Coincident", "dev120", 1, "pts"),
    ("income", "Real personal income ex transfers (y/y)", "W875RX1", "Coincident", "yoy", 1, "%"),
    ("sales", "Real manufacturing & trade sales (y/y)", "CMRMTSPL", "Coincident", "yoy", 1, "%"),
    ("unrate", "Unemployment rate (%)", "UNRATE", "Lagging", "level", -1, "%"),
    ("duration", "Average duration of unemployment (weeks)", "UEMPMEAN", "Lagging", "level", -1, "wks"),
    ("services_cpi", "CPI services (y/y)", "CUSR0000SAS", "Lagging", "yoy", 1, "%"),
    ("ci_loans", "C&I loans (y/y)", "BUSLOANS", "Lagging", "yoy", 1, "%"),
    ("prime", "Bank prime rate (%)", "MPRIME", "Lagging", "level", 1, "%"),
]
PHASES = ["Recovery", "Expansion", "Late cycle", "Contraction"]
PLAYBOOK = {
    "Recovery": {"desc": "Activity is still below trend but leading indicators have turned up.",
                 "favour": "Equities (cyclicals, small caps), high-yield credit, commodities; reduce cash.",
                 "avoid": "Long-duration government bonds after the rally, defensives."},
    "Expansion": {"desc": "Activity above trend and still improving.",
                  "favour": "Equities (broad, growth), credit carry, moderate duration.",
                  "avoid": "Cash, gold (opportunity cost)."},
    "Late cycle": {"desc": "Activity above trend but leading indicators roll over; central banks often tight.",
                   "favour": "Energy & commodities, defensives, quality, short duration; gold as a hedge.",
                   "avoid": "Small caps, high-yield credit, highly leveraged cyclicals."},
    "Contraction": {"desc": "Activity below trend and still weakening.",
                    "favour": "Long-duration government bonds, cash, gold, defensives, USD/CHF/JPY.",
                    "avoid": "Cyclicals, high-yield credit, commodities."},
}
REGIMES = {
    (True, False): ("Healthy recovery", "Growth ↑ · Inflation ↓", "Growth accelerates without price pressure: the best environment for risk assets.",
                    "Equities (growth, small caps), HY credit, moderate duration", "e.g. 2017, 2019, 2023"),
    (True, True): ("Overheating", "Growth ↑ · Inflation ↑", "The economy accelerates and inflation rises: central banks end up hiking.",
                   "Commodities, cyclicals, value, banks, pro-cyclical currencies", "e.g. 2004–2006, 2021"),
    (False, True): ("Stagflation", "Growth ↓ · Inflation ↑", "Activity slows while prices keep rising: the worst mix for equities and bonds.",
                    "Gold, energy, cash, inflation-linked bonds, long volatility", "e.g. the 1970s, 2022"),
    (False, False): ("Slowdown", "Growth ↓ · Inflation ↓", "Activity and inflation fall together: rates fall and government bonds protect.",
                     "Long-duration government bonds, USD, CHF, JPY, defensives", "e.g. 2001, 2008–2009, 2020"),
}
PHASE_ASSETS = [("XLE", "Energy"), ("GLD", "Gold"), ("IWM", "US small caps"), ("SPY", "US equities (S&P 500)"),
                ("XLP", "Defensive equities (staples)"), ("DBC", "Commodities"), ("HYG", "High-yield credit"),
                ("LQD", "Investment-grade credit"), ("TLT", "US Treasuries 20Y+")]
REGIME_ASSETS = [("^RUT", "Russell 2000"), ("TLT", "UST 20Y+"), ("HG=F", "Copper"), ("^STOXX50E", "Euro Stoxx 50"),
                 ("DX-Y.NYB", "Dollar (DXY)"), ("UST10_TR", "UST 10Y (total return approx.)"), ("^GSPC", "S&P 500"),
                 ("EEM", "MSCI EM"), ("GC=F", "Gold"), ("CL=F", "WTI"), ("LQD", "US IG Corp"), ("DBC", "Commodity basket"),
                 ("HYG", "US High Yield")]
METHOD = ("Each indicator is transformed, z-scored against its own trailing 10-year window (only past data at each date) "
          "and signed so that positive = stronger activity. Composites = average of each family's z-scores (CFA/Conference "
          "Board classification: leading, coincident, lagging). Cycle clock: x = coincident composite (activity vs trend), "
          "y = leading composite (momentum), 3-month smoothed. Source: FRED (LIVE). US data; the euro area usually follows "
          "with a few months' lag.")


def _monthly(s: list[tuple[str, float]]) -> list[tuple[str, float]]:
    m: dict[str, list[float]] = {}
    for d, v in s:
        m.setdefault(d[:7], []).append(v)
    return [(k, statistics.mean(v)) for k, v in sorted(m.items())]


def _transform(s: list[tuple[str, float]], kind: str) -> list[tuple[str, float]]:
    vals = [v for _, v in s]
    out = []
    for i, (k, v) in enumerate(s):
        if kind == "level":
            out.append((k, v))
        elif kind == "yoy" and i >= 12 and vals[i - 12]:
            out.append((k, (v / vals[i - 12] - 1) * 100))
        elif kind == "chg6" and i >= 6:
            out.append((k, v - vals[i - 6]))
        elif kind == "ann6" and i >= 6 and vals[i - 6]:
            out.append((k, ((v / vals[i - 6]) ** 2 - 1) * 100))
        elif kind == "dev120" and i >= 120:
            out.append((k, v - statistics.mean(vals[i - 120:i])))
    return out


def _rolling_z(s: list[tuple[str, float]], win: int = 120, min_n: int = 60) -> list[tuple[str, float]]:
    vals = [v for _, v in s]
    out = []
    for i in range(len(s)):
        w = vals[max(0, i - win + 1):i + 1]
        if len(w) >= min_n:
            sd = statistics.pstdev(w)
            if sd > 0:
                out.append((s[i][0], (vals[i] - statistics.mean(w)) / sd))
    return out


def _phase(x: float, y: float) -> str:
    if x < 0 <= y:
        return "Recovery"
    if x >= 0 and y >= 0:
        return "Expansion"
    if x >= 0 > y:
        return "Late cycle"
    return "Contraction"


def _sma(s: list[tuple[str, float]], n: int = 3) -> list[tuple[str, float]]:
    return [(s[i][0], statistics.mean(v for _, v in s[i - n + 1:i + 1])) for i in range(n - 1, len(s))]


def _phi(x: float) -> float:
    return 0.5 * (1 + math.erf(x / math.sqrt(2)))


async def _monthly_returns(sym: str) -> dict[str, float]:
    """Monthly total returns from adjusted closes (falls back to closes for indices/futures)."""
    async def fetch():
        d = await yahoo.chart(sym, "max", "1mo")
        return [(c["t"], c.get("a") or c["c"]) for c in d["candles"] if (c.get("a") or c["c"])]
    e = await core.cached(f"cy:mret:{sym}", 6 * 3600, fetch, persist=True)
    if not e.value:
        return {}
    m = {}
    for t, v in e.value:
        m[datetime.fromtimestamp(t, timezone.utc).strftime("%Y-%m")] = v
    ks = sorted(m)
    return {ks[i]: m[ks[i]] / m[ks[i - 1]] - 1 for i in range(1, len(ks)) if m[ks[i - 1]]}


async def build() -> dict:
    sem = asyncio.Semaphore(6)

    async def get(sid):
        async with sem:
            return await fred_series(sid, "1960-01-01")
    raw = await asyncio.gather(*(get(i[2]) for i in INDICATORS), return_exceptions=True)
    rows, z_by_family, small = [], {"Leading": [], "Coincident": [], "Lagging": []}, {}
    for (iid, nm, sid, fam, tr, sign, unit), s in zip(INDICATORS, raw):
        if isinstance(s, Exception) or not s:
            rows.append({"id": iid, "name": nm, "fred": sid, "family": fam, "error": str(s) if isinstance(s, Exception) else "no data"})
            continue
        m = _transform(_monthly(s), tr)
        z = [(k, sign * v) for k, v in _rolling_z(m)]
        if not m or not z:
            continue
        zmap = dict(z)
        z_by_family[fam].append(zmap)
        last_k, last_v = m[-1]
        prev = m[-7] if len(m) > 6 else None
        better = None if prev is None else (sign * (last_v - prev[1]) > 0)
        zl = zmap.get(last_k)
        points = "Expansion" if zl is not None and zl > 0.5 else "Contraction" if zl is not None and zl < -0.5 else "—"
        if iid in ("slope_2y", "slope_3m") and last_v is not None:
            points = "Expansion" if last_v > 0.5 else "Late cycle" if last_v > 0 else "Contraction"
        reading = ("favourable to activity" if (zl or 0) > 0.5 else "unfavourable to activity" if (zl or 0) < -0.5 else "neutral")
        if iid == "slope_3m":
            reading = "steep curve: expansion" if last_v > 0.5 else "flat curve: late cycle" if last_v > 0 else "inverted curve: recession signal"
        if iid == "slope_2y":
            reading = "steep curve: expansion" if last_v > 0.5 else "flat curve: late cycle" if last_v > 0 else "inverted curve: recession signal"
        rows.append({"id": iid, "name": nm, "fred": sid, "family": fam, "unit": unit, "last": last_v, "prev_6m": prev[1] if prev else None,
                     "trend": None if better is None else ("improving" if better else "deteriorating"), "z": zl,
                     "points_to": points, "reading": reading, "date": last_k})
        small[iid] = {"name": nm, "family": fam, "unit": unit, "points": [(k + "-01", v) for k, v in m if k >= "2000-01"]}

    def composite(fam):
        maps = z_by_family[fam]
        keys = sorted(set().union(*[set(m) for m in maps])) if maps else []
        out = []
        for k in keys:
            vals = [m[k] for m in maps if k in m]
            if len(vals) >= max(2, len(maps) // 2):
                out.append((k, statistics.mean(vals)))
        return out
    comp = {f: composite(f) for f in z_by_family}
    lead_s, coin_s = dict(_sma(comp["Leading"])), dict(_sma(comp["Coincident"]))
    months = sorted(set(lead_s) & set(coin_s))
    clock = [{"m": k, "x": coin_s[k], "y": lead_s[k], "phase": _phase(coin_s[k], lead_s[k])} for k in months]
    rec = await recessions()

    def in_rec(k: str) -> bool:
        d = k + "-15"
        return any(r["start"] <= d <= r["end"] for r in rec)
    hist = [c for c in clock if c["m"] >= "1995-01"]
    rec_months = [c for c in hist if in_rec(c["m"])]
    check = None
    if rec_months:
        starts = [r["start"][:7] for r in rec if r["start"] >= "1996-01"]
        pre = []
        for st in starts:
            idx = next((i for i, c in enumerate(hist) if c["m"] == st), None)
            if idx is not None:
                pre += hist[max(0, idx - 12):idx]
        check = {"recession_months": len(rec_months),
                 "pct_contraction": sum(c["phase"] == "Contraction" for c in rec_months) / len(rec_months) * 100,
                 "pre_months": len(pre),
                 "pct_pre_late_or_contraction": (sum(c["phase"] in ("Late cycle", "Contraction") for c in pre) / len(pre) * 100) if pre else None}
    current = clock[-1] if clock else None

    # ---- recession probabilities
    prob = {}
    try:
        t3 = _monthly(await fred_series("T10Y3M", "1982-01-01"))
        prob["nyfed"] = [(k + "-01", _phi(-0.5333 - 0.6330 * v) * 100) for k, v in t3 if k >= "1990-01"]
        prob["slope_3m"] = [(k + "-01", v) for k, v in t3 if k >= "1990-01"]
    except Exception:  # noqa: BLE001
        pass
    try:
        prob["chauvet_piger"] = [(d, v) for d, v in await fred_series("RECPROUSM156N", "1990-01-01") if d >= "1990-01-01"]
    except Exception:  # noqa: BLE001
        pass
    try:
        prob["sahm"] = [(d, v) for d, v in await fred_series("SAHMREALTIME", "1990-01-01") if d >= "1990-01-01"]
        un = await fred_series("UNRATE", "1990-01-01")
        prob["unrate"] = un
        low12 = min(v for _, v in un[-12:])
        prob["unrate_note"] = {"last": un[-1][1], "date": un[-1][0], "low_12m": low12}
    except Exception:  # noqa: BLE001
        pass

    # ---- asset returns by cycle phase (since 2003) and by growth/inflation regime (since 2000)
    phase_of = {c["m"]: c["phase"] for c in clock}
    rets = await asyncio.gather(*(_monthly_returns(s) for s, _ in PHASE_ASSETS))
    try:
        cash = {k: v / 100 / 12 for k, v in _monthly(await fred_series("DTB3", "1990-01-01"))}
    except Exception:  # noqa: BLE001
        cash = {}

    def prev_month(k):
        y, m = int(k[:4]), int(k[5:])
        return f"{y - 1}-12" if m == 1 else f"{y}-{m - 1:02d}"
    by_phase = []
    for (sym, nm), r in zip(list(PHASE_ASSETS) + [("CASH", "Cash (3M T-bill)")], list(rets) + [cash]):
        cells = {}
        for ph in PHASES:
            xs = [v for k, v in r.items() if k >= "2003-01" and phase_of.get(prev_month(k)) == ph]
            cells[ph] = {"ann": statistics.mean(xs) * 12 * 100 if len(xs) >= 6 else None, "n": len(xs)}
        by_phase.append({"symbol": sym, "name": nm, "cells": cells})

    regime_rows, quad_month = [], {}
    try:
        gdp = await fred_series("GDPC1", "1990-01-01")
        cpi = _monthly(await fred_series("CPIAUCSL", "1990-01-01"))
        gyoy = [(gdp[i][0], gdp[i][1] / gdp[i - 4][1] - 1) for i in range(4, len(gdp))]
        g_acc = {}
        for i in range(1, len(gyoy)):
            q0 = date.fromisoformat(gyoy[i][0])
            acc = gyoy[i][1] > gyoy[i - 1][1]
            for k in range(4, 7):   # quarter known ~1 month after it ends → applies to months 4–6 after quarter start
                mm = q0.month + k - 1
                yy = q0.year + (mm - 1) // 12
                g_acc[f"{yy}-{(mm - 1) % 12 + 1:02d}"] = acc
        cvals = [v for _, v in cpi]
        cyoy = {cpi[i][0]: cvals[i] / cvals[i - 12] - 1 for i in range(12, len(cpi))}
        ck = sorted(cyoy)
        i_rise = {}
        for i in range(3, len(ck)):
            nxt = ck[i]
            y, m = int(nxt[:4]), int(nxt[5:]) + 1
            known = f"{y + (m - 1) // 12}-{(m - 1) % 12 + 1:02d}"    # CPI for month t is published in t+1
            i_rise[known] = cyoy[ck[i]] > cyoy[ck[i - 3]]
        for k in sorted(set(g_acc) & set(i_rise)):
            if k >= "2000-01":
                quad_month[k] = (g_acc[k], i_rise[k])
        dgs10 = _monthly(await fred_series("DGS10", "1990-01-01"))
        ust_tr = {}
        for i in range(1, len(dgs10)):
            y0, y1 = dgs10[i - 1][1] / 100, dgs10[i][1] / 100
            ust_tr[dgs10[i][0]] = y0 / 12 - 8.5 * (y1 - y0)       # carry − duration × Δyield (approximation, stated)
        rr = await asyncio.gather(*(_monthly_returns(s) if s != "UST10_TR" else asyncio.sleep(0, ust_tr) for s, _ in REGIME_ASSETS))
        for (sym, nm), r in zip(REGIME_ASSETS, rr):
            cells = {}
            for key, meta in REGIMES.items():
                xs = [v for k, v in r.items() if quad_month.get(k) == key]
                if len(xs) >= 12:
                    mu, sd = statistics.mean(xs), statistics.pstdev(xs)
                    cells[meta[0]] = {"ann": mu * 12 * 100, "sharpe": (mu / sd * math.sqrt(12)) if sd else None,
                                      "pos": sum(x > 0 for x in xs) / len(xs) * 100, "n": len(xs)}
                else:
                    cells[meta[0]] = {"ann": None, "sharpe": None, "pos": None, "n": len(xs)}
            regime_rows.append({"symbol": sym, "name": nm, "cells": cells})
    except Exception as ex:  # noqa: BLE001
        regime_rows = [{"error": str(ex)}]
    total = len(quad_month) or 1
    regimes = []
    cur_key = quad_month[max(quad_month)] if quad_month else None
    for key, (nm, axes, desc, winners, ex) in REGIMES.items():
        n = sum(1 for v in quad_month.values() if v == key)
        ranked = sorted([(r["name"], r["cells"].get(nm, {}).get("ann")) for r in regime_rows if r.get("cells") and r["cells"].get(nm, {}).get("ann") is not None], key=lambda x: -x[1])
        regimes.append({"name": nm, "axes": axes, "desc": desc, "expected": winners, "examples": ex, "months": n,
                        "share": n / total * 100, "current": key == cur_key, "best": ranked[:3], "worst": ranked[-3:][::-1]})
    return {"indicators": rows, "composites": {f: [(k + "-01", v) for k, v in s if k >= "1995-01"] for f, s in comp.items()},
            "clock": clock[-24:], "timeline": [{"m": c["m"], "phase": c["phase"], "x": c["x"], "y": c["y"]} for c in hist],
            "current": current, "check": check, "recessions": [r for r in rec if r["end"] >= "1990-01-01"],
            "probabilities": prob, "small": small, "by_phase": by_phase, "phases": PHASES, "playbook": PLAYBOOK,
            "regimes": regimes, "regime_rows": regime_rows, "current_regime": REGIMES[cur_key][0] if cur_key else None,
            "method": METHOD, "ts": time.time()}


async def cycle() -> dict:
    e = await core.cached("cy:all", 6 * 3600, build, persist=True)
    return core.envelope(e)
