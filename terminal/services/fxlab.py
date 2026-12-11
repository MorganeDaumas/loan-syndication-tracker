"""FX relative currency strength — one shared calculation used by the website and the PDF.

Methodology (documented in the API payload and the UI):
  * Universe: the 8 majors (USD EUR GBP JPY CHF AUD CAD NZD) and the 28 crosses between them.
  * For every pair B/Q we take log prices. A rise of B/Q is a gain for B and an equal loss for Q,
    so each pair contributes +r to the base currency and −r to the quote currency.
  * Strength of currency C over a window = average, over its 7 crosses, of the signed cumulative
    log return since the start of the window, ×100 (≈ % move of C against an equal-weighted basket
    of the other seven). Every pair is used exactly once per currency, so there is no double counting,
    and the eight strengths sum to zero by construction.
  * Optional volatility-normalised view: each line is divided by the average daily realised
    volatility of the currency's crosses over the window, so low- and high-volatility currencies
    are comparable (units: standard deviations).
Nothing is extrapolated: windows with missing pairs simply use the crosses that are available
(at least 5 of 7 required per currency) and the payload says so.
"""
from __future__ import annotations

import asyncio
import math
import statistics
import time
from datetime import datetime, timezone

from .. import core
from .. import universe as U
from ..providers import yahoo
from . import centralbanks
from .research import CCY_BANK, REER, daily_closes, fred_series, percentile_of

CCYS = ["USD", "EUR", "GBP", "JPY", "CHF", "AUD", "CAD", "NZD"]
HORIZONS = {
    # key: (label, yahoo range, interval, trailing seconds or trading days)
    "intraday": ("Intraday", "1d", "5m", None),
    "1d": ("1 day", "5d", "15m", 86400),
    "5d": ("5 days", "5d", "30m", None),
    "1m": ("1 month", "1mo", "60m", None),
    "3m": ("3 months", None, "1d", 63),
    "6m": ("6 months", None, "1d", 126),
    "1y": ("1 year", None, "1d", 252),
}
HEAT_DAYS = {"1D": 1, "5D": 5, "1M": 21, "3M": 63, "6M": 126, "1Y": 252}
# Short-rate fallbacks (OECD immediate rates via FRED, monthly) for currencies whose central bank is not covered live
SHORT_RATE_FRED = {"AUD": "IRSTCI01AUM156N", "CAD": "IRSTCI01CAM156N", "NZD": "IRSTCI01NZM156N"}

METHOD = ("Strength = average signed cumulative log-return of each currency against its 7 crosses among the "
          "28 G8 pairs (+ when the currency is the base, − when it is the quote), ×100 ≈ % vs an equal-weighted "
          "basket. The eight lines sum to zero; no pair is double counted. Normalised view divides by the "
          "average realised volatility of the currency's crosses. Calculated indicator, not a trading signal.")


def pairs() -> list[str]:
    return U.strength_pairs()


def _sym(p: str) -> str:
    return U.fx_symbol(p)


async def _intraday(p: str, rng: str, interval: str) -> list[tuple[float, float]]:
    async def fetch():
        d = await yahoo.chart(_sym(p), rng, interval)
        return [(c["t"], c["c"]) for c in d["candles"] if c["c"]]
    e = await core.cached(f"fx:ia:{p}:{rng}:{interval}", 120 if rng in ("1d", "5d") else 900, fetch)
    if e.value is None:
        raise core.ProviderError(e.error or f"No intraday data for {p}")
    return e.value


async def _series_for(h: str) -> dict[str, list[tuple[float, float]]]:
    label, rng, interval, trail = HORIZONS[h]
    ps = pairs()
    if rng is None:
        res = await asyncio.gather(*(daily_closes(_sym(p), "2y") for p in ps), return_exceptions=True)
    else:
        res = await asyncio.gather(*(_intraday(p, rng, interval) for p in ps), return_exceptions=True)
    out = {}
    for p, r in zip(ps, res):
        if isinstance(r, Exception) or not r:
            continue
        s = sorted((t, c) for t, c in r if c and c > 0)
        if rng is None and trail:
            s = s[-(trail + 1):]
        elif h == "1d" and s:
            cut = s[-1][0] - 86400
            s = [x for x in s if x[0] >= cut]
        out[p] = s
    return out


def _align(data: dict[str, list[tuple[float, float]]], daily: bool) -> tuple[list[float], dict[str, list[float]]]:
    """Common time grid; forward-fill each pair; start where every available pair has a value."""
    key = (lambda t: datetime.fromtimestamp(t, timezone.utc).date().toordinal()) if daily else (lambda t: int(t // 300) * 300)
    maps = {p: {key(t): c for t, c in s} for p, s in data.items() if s}
    if not maps:
        return [], {}
    grid = sorted(set().union(*[set(m) for m in maps.values()]))
    start = max(min(m) for m in maps.values())
    grid = [g for g in grid if g >= start]
    out: dict[str, list[float]] = {}
    for p, m in maps.items():
        last, col = None, []
        for g in grid:
            if g in m:
                last = m[g]
            col.append(last)
        if all(v is not None for v in col):
            out[p] = col
    return grid, out


def strength_lines(grid: list, px: dict[str, list[float]]) -> dict:
    """Core shared calculation. Returns per-currency cumulative strength (% vs basket) along the grid."""
    contrib: dict[str, list[tuple[int, str]]] = {c: [] for c in CCYS}
    for p in px:
        b, q = p[:3], p[3:]
        if b in contrib:
            contrib[b].append((1, p))
        if q in contrib:
            contrib[q].append((-1, p))
    lines, norm, used = {}, {}, {}
    for c, lst in contrib.items():
        if len(lst) < 5:
            continue
        used[c] = len(lst)
        series = []
        for i in range(len(grid)):
            acc = 0.0
            for sgn, p in lst:
                acc += sgn * (math.log(px[p][i]) - math.log(px[p][0]))
            series.append(acc / len(lst) * 100)
        lines[c] = series
        vols = []
        for _, p in lst:
            r = [math.log(px[p][i] / px[p][i - 1]) for i in range(1, len(grid)) if px[p][i - 1] > 0]
            if len(r) > 3:
                vols.append(statistics.pstdev(r))
        v = statistics.mean(vols) * 100 if vols else None
        norm[c] = [x / v if v else None for x in series] if v else None
    return {"lines": lines, "norm": norm, "pairs_used": used}


def _momentum(series: list[float]) -> float | None:
    if len(series) < 6:
        return None
    k = max(1, len(series) // 5)
    return series[-1] - series[-1 - k]


async def strength(h: str = "1m") -> dict:
    if h not in HORIZONS:
        raise core.ProviderError(f"horizon must be one of {', '.join(HORIZONS)}")

    async def build():
        daily = HORIZONS[h][1] is None
        data = await _series_for(h)
        grid, px = _align(data, daily)
        if len(grid) < 3 or len(px) < 20:
            raise core.ProviderError(f"Not enough FX data for the {HORIZONS[h][0]} window ({len(px)}/28 pairs)")
        res = strength_lines(grid, px)
        if daily:
            times = [datetime.fromordinal(g).strftime("%Y-%m-%d") for g in grid]
        else:
            times = [datetime.fromtimestamp(g, timezone.utc).strftime("%Y-%m-%dT%H:%M") for g in grid]
        # thin very long intraday series for transport (keep last point)
        step = max(1, len(times) // 400)
        idx = list(range(0, len(times), step))
        if idx[-1] != len(times) - 1:
            idx.append(len(times) - 1)
        last = {c: s[-1] for c, s in res["lines"].items()}
        mom = {c: _momentum(s) for c, s in res["lines"].items()}
        k = max(1, len(grid) // 5)
        prev_rank = sorted(res["lines"], key=lambda c: -res["lines"][c][-1 - k])
        rank = sorted(last, key=lambda c: -last[c])
        table = [{"ccy": c, "strength": last[c], "norm": (res["norm"][c] or [None])[-1] if res["norm"].get(c) else None,
                  "momentum": mom[c], "rank": rank.index(c) + 1, "rank_prev": prev_rank.index(c) + 1,
                  "trend": "Gaining momentum" if (mom[c] or 0) > 0.05 else "Losing momentum" if (mom[c] or 0) < -0.05 else "Stable",
                  "pairs": res["pairs_used"][c]} for c in rank]
        return {"horizon": h, "label": HORIZONS[h][0], "times": [times[i] for i in idx],
                "lines": {c: [round(s[i], 4) for i in idx] for c, s in res["lines"].items()},
                "norm": {c: ([round(s[i], 4) if s[i] is not None else None for i in idx] if s else None) for c, s in res["norm"].items()},
                "table": table, "pairs_available": len(px), "method": METHOD, "source": "Yahoo Finance FX quotes (28 G8 crosses)",
                "as_of": times[-1], "ts": time.time()}
    e = await core.cached(f"fx:strength:{h}", 60 if h in ("intraday", "1d") else 600, build)
    return core.envelope(e)


def _rsi(c: list[float], n: int = 14) -> float | None:
    if len(c) <= n:
        return None
    g = l = 0.0
    for i in range(1, n + 1):
        d = c[i] - c[i - 1]
        g += max(d, 0)
        l += max(-d, 0)
    g, l = g / n, l / n
    for i in range(n + 1, len(c)):
        d = c[i] - c[i - 1]
        g = (g * (n - 1) + max(d, 0)) / n
        l = (l * (n - 1) + max(-d, 0)) / n
    return 100 - 100 / (1 + g / l) if l else 100.0


async def overview(h: str = "1m") -> dict:
    """Heatmap across horizons, pair opportunities (with simple historical check), carry, REER, vol, correlations."""
    async def build():
        res = await asyncio.gather(*(daily_closes(_sym(p), "2y") for p in pairs()), return_exceptions=True)
        data = {p: sorted(r) for p, r in zip(pairs(), res) if not isinstance(r, Exception) and r}
        grid, px = _align(data, True)
        if len(grid) < 260 or len(px) < 20:
            raise core.ProviderError(f"Not enough daily FX history ({len(px)}/28 pairs, {len(grid)} days)")
        dates = [datetime.fromordinal(g).strftime("%Y-%m-%d") for g in grid]
        n = len(grid)

        logs = {p: [math.log(v) for v in vals] for p, vals in px.items()}
        members: dict[str, list[tuple[int, str]]] = {c: [] for c in CCYS}
        for p in logs:
            if p[:3] in members:
                members[p[:3]].append((1, p))
            if p[3:] in members:
                members[p[3:]].append((-1, p))
        members = {c: m for c, m in members.items() if len(m) >= 5}

        def strength_at(end: int, days: int) -> dict[str, float]:
            """Same formula as strength_lines(), evaluated at one point (fast path)."""
            st = end - days
            if st < 0:
                return {}
            return {c: sum(sg * (logs[p][end] - logs[p][st]) for sg, p in m) / len(m) * 100 for c, m in members.items()}

        heat = {lab: strength_at(n - 1, d) for lab, d in HEAT_DAYS.items()}
        heat_rows = []
        for c in CCYS:
            if all(c in heat[l] for l in HEAT_DAYS):
                heat_rows.append({"ccy": c, **{l: heat[l][c] for l in HEAT_DAYS}})
        for lab in HEAT_DAYS:
            order = sorted(heat_rows, key=lambda r: -r[lab])
            for i, r in enumerate(order):
                r.setdefault("ranks", {})[lab] = i + 1
        heat_rows.sort(key=lambda r: -r["1M"])

        # ---- opportunities: strength differential between base and quote over the chosen horizon
        hd = {"1d": 1, "5d": 5, "1m": 21, "3m": 63, "6m": 126, "1y": 252}.get(h, 21)
        hd = max(hd, 5)
        # rolling differential history (for momentum + historical check), computed every day over the last ~1y
        roll = {}
        for end in range(max(hd, n - 260), n):
            roll[end] = strength_at(end, hd)
        cur = roll[n - 1]
        short = strength_at(n - 1, 5)
        diffs_hist = [abs(s[a] - s[b]) for s in roll.values() for a in s for b in s if a < b]
        thr = statistics.quantiles(diffs_hist, n=4)[2] if len(diffs_hist) > 20 else None   # top quartile of |differential|
        opps = []
        for p, closes in px.items():
            b, q = p[:3], p[3:]
            if b not in cur or q not in cur or thr is None:
                continue
            d = cur[b] - cur[q]
            if abs(d) < thr:
                continue
            side = "LONG" if d > 0 else "SHORT"
            prev = roll.get(n - 6)
            mom = d - (prev[b] - prev[q]) if prev and b in prev and q in prev else None
            sd = short[b] - short[q] if b in short and q in short else None
            sma50 = statistics.mean(closes[-50:])
            rsi = _rsi(closes[-120:])
            above = closes[-1] > sma50
            tech_ok = (above and (rsi or 50) < 70) if side == "LONG" else ((not above) and (rsi or 50) > 30)
            # historical check: days in the last ~1y when |diff| ≥ thr in the same direction → next 10-day pair return sign
            hits = tot = 0
            for end, s in roll.items():
                if end + 10 >= n or b not in s or q not in s:
                    continue
                dd = s[b] - s[q]
                if (dd >= thr and side == "LONG") or (dd <= -thr and side == "SHORT"):
                    fwd = closes[end + 10] / closes[end] - 1
                    tot += 1
                    hits += (fwd > 0) if side == "LONG" else (fwd < 0)
            base_rate = None
            ups = [closes[i + 10] > closes[i] for i in range(max(0, n - 260), n - 10)]
            if ups:
                base_rate = (sum(ups) / len(ups)) if side == "LONG" else (1 - sum(ups) / len(ups))
            strong, weak = (b, q) if side == "LONG" else (q, b)
            opps.append({"pair": f"{b}/{q}", "symbol": _sym(p), "side": side, "strong": strong, "weak": weak,
                         "differential": d, "momentum_5d": mom, "short_term_diff": sd,
                         "confirmed_short_term": sd is not None and (sd > 0) == (d > 0),
                         "momentum_ok": mom is not None and (mom > 0) == (d > 0),
                         "ret_horizon": (closes[-1] / closes[-1 - hd] - 1) * 100, "price": closes[-1],
                         "sma50": sma50, "rsi14": rsi, "technical_ok": tech_ok,
                         "hist_hit_rate": hits / tot if tot >= 15 else None, "hist_signals": tot, "base_rate": base_rate})
        opps.sort(key=lambda o: -abs(o["differential"]))

        # ---- realised vol & correlation of each currency vs USD
        usd_pairs = {c: (p, 1 if p.startswith(c) else -1) for c in CCYS if c != "USD"
                     for p in px if (p == c + "USD" or p == "USD" + c)}
        vol = []
        rets = {}
        for c, (p, sgn) in usd_pairs.items():
            cl = px[p]
            r = [sgn * math.log(cl[i] / cl[i - 1]) for i in range(1, n)]
            rets[c] = r
            v20 = statistics.pstdev(r[-20:]) * math.sqrt(252) * 100
            v250 = statistics.pstdev(r[-250:]) * math.sqrt(252) * 100
            hist = [statistics.pstdev(r[i - 20:i]) * math.sqrt(252) * 100 for i in range(20, len(r), 5)]
            vol.append({"ccy": c, "pair": f"{p[:3]}/{p[3:]}", "hv20": v20, "hv1y": v250, "pct_2y": percentile_of(hist, v20)})
        keys = list(rets)
        corr = [[round(statistics.correlation(rets[a][-120:], rets[b][-120:]), 2) if a != b else 1.0 for b in keys] for a in keys]

        # ---- carry & rate differentials
        cb = await centralbanks.overview()
        by_code = {b["code"]: b for b in cb.get("banks", [])}
        rates: dict[str, dict] = {}
        for c in CCYS:
            code = CCY_BANK.get(c)
            if code and by_code.get(code, {}).get("rate") is not None:
                rates[c] = {"rate": by_code[code]["rate"], "source": by_code[code].get("short", code), "kind": "policy rate"}
        for c, sid in SHORT_RATE_FRED.items():
            if c not in rates:
                try:
                    s = await fred_series(sid, "2015-01-01")
                    if s:
                        rates[c] = {"rate": s[-1][1], "source": f"OECD via FRED ({sid}), {s[-1][0][:7]}", "kind": "short-term rate"}
                except Exception:  # noqa: BLE001
                    pass
        carry = []
        for p, cl in px.items():
            b, q = p[:3], p[3:]
            if b in rates and q in rates:
                r = [math.log(cl[i] / cl[i - 1]) for i in range(max(1, n - 252), n)]
                v = statistics.pstdev(r) * math.sqrt(252) * 100
                diff = rates[b]["rate"] - rates[q]["rate"]
                carry.append({"pair": f"{b}/{q}", "differential": diff, "vol_1y": v, "carry_to_vol": diff / v if v else None,
                              "ret_3m": (cl[-1] / cl[-64] - 1) * 100})
        carry.sort(key=lambda x: -abs(x["carry_to_vol"] or 0))

        # ---- valuation: BIS real effective exchange rates (monthly)
        reer = []
        for c in CCYS:
            sid = REER.get(c)
            if not sid:
                continue
            try:
                s = await fred_series(sid, "1994-01-01")
            except Exception:  # noqa: BLE001
                continue
            if len(s) < 130:
                continue
            vals = [v for _, v in s]
            avg10 = statistics.mean(vals[-120:])
            reer.append({"ccy": c, "series_id": sid, "last": vals[-1], "date": s[-1][0], "avg_10y": avg10,
                         "dev_pct": (vals[-1] / avg10 - 1) * 100, "pct_10y": percentile_of(vals[-120:], vals[-1]),
                         "points": s[-240:]})
        meetings = [{"bank": m.get("bank"), "date": m.get("date"), "sep": m.get("sep")} for m in cb.get("meetings", [])][:10]
        return {"heat": heat_rows, "heat_cols": list(HEAT_DAYS), "opportunities": opps[:10], "threshold": thr,
                "horizon": h, "horizon_days": hd, "vol": vol, "corr": {"ccys": keys, "matrix": corr, "window": 120},
                "carry": carry[:14], "rates": rates, "reer": reer, "meetings": meetings, "as_of": dates[-1],
                "method": METHOD,
                "opp_method": ("Candidates are crosses where the strength differential (base − quote) over the horizon is in the top "
                               "quartile of the last year's differentials. Confirmation flags: same sign over 5 days, rising "
                               "differential over the last 5 days, price vs 50-day average and RSI not stretched. Historical check: "
                               "share of the last year's days with an equally strong differential that were followed by a 10-day "
                               "move in the same direction (shown only with ≥15 occurrences), versus the unconditional rate. "
                               "Analytical signals, not recommendations.")}
    e = await core.cached(f"fx:overview:{h}", 600, build, persist=True)
    return core.envelope(e)
