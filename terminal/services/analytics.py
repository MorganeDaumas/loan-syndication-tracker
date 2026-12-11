"""Calculated indicators. Everything here is derived from market data and labelled as such in
the UI ("Calculated"), never presented as a market quote."""
from __future__ import annotations

import math
from datetime import datetime, timezone
from zoneinfo import ZoneInfo

from .. import universe as U


def currency_strength(quotes: dict[str, dict], changes: dict[str, float] | None = None) -> dict:
    """Average % change of each currency against the 7 others (from the 28 crosses).
    changes: optional override {pair: pct_change} (e.g. 1W / 1M from history)."""
    ccys = U.STRENGTH_CCYS
    mat: dict[str, dict[str, float | None]] = {a: {b: None for b in ccys} for a in ccys}
    for pair in U.strength_pairs():
        base, quote = pair[:3], pair[3:]
        if changes is not None:
            pct = changes.get(pair)
        else:
            q = quotes.get(U.fx_symbol(pair))
            pct = q.get("change_pct") if q else None
        if pct is None:
            continue
        mat[base][quote] = pct          # base strengthened vs quote by pct
        # inverse pair move: (1/(1+p)) - 1
        mat[quote][base] = (1 / (1 + pct / 100) - 1) * 100
    scores = {}
    for a in ccys:
        vals = [v for b, v in mat[a].items() if b != a and v is not None]
        scores[a] = sum(vals) / len(vals) if vals else None
    ranked = sorted([c for c in ccys if scores[c] is not None], key=lambda c: scores[c], reverse=True)
    return {"currencies": ccys, "matrix": mat, "scores": scores, "ranking": ranked,
            "method": "Average % change of each currency versus the other seven, computed from the 28 "
                      "major crosses (Yahoo Finance quotes)."}


def realized_vol(closes: list[float], window: int = 20, periods_per_year: int = 252) -> float | None:
    if len(closes) < window + 1:
        return None
    rets = [math.log(closes[i] / closes[i - 1]) for i in range(len(closes) - window, len(closes))
            if closes[i - 1] > 0 and closes[i] > 0]
    if len(rets) < 2:
        return None
    mu = sum(rets) / len(rets)
    var = sum((r - mu) ** 2 for r in rets) / (len(rets) - 1)
    return math.sqrt(var * periods_per_year) * 100


def realized_vol_series(closes: list[tuple[int, float]], window: int = 20) -> list[tuple[int, float]]:
    out = []
    for i in range(window, len(closes)):
        seg = [c for _, c in closes[i - window:i + 1]]
        rv = realized_vol(seg, window)
        if rv is not None:
            out.append((closes[i][0], rv))
    return out


def risk_gauge(q: dict[str, dict], credit: list[dict] | None = None) -> dict:
    """Simple, transparent risk-on / risk-off composite. Each signal votes +1 (risk-on) / -1 (risk-off)."""
    sig = []

    def add(name, value, vote, detail):
        sig.append({"name": name, "value": value, "vote": vote, "detail": detail})

    def pct(s):
        x = q.get(s)
        return x.get("change_pct") if x else None

    def px(s):
        x = q.get(s)
        return x.get("price") if x else None

    for s, nm in (("^GSPC", "S&P 500"), ("^STOXX50E", "EURO STOXX 50"), ("^N225", "Nikkei 225")):
        p = pct(s)
        if p is not None:
            add(f"{nm} daily move", p, 1 if p > 0.15 else -1 if p < -0.15 else 0, "Equities up = risk-on")
    vix = px("^VIX")
    if vix is not None:
        add("VIX level", vix, 1 if vix < 16 else -1 if vix > 22 else 0, "<16 calm · >22 stressed")
    vp = pct("^VIX")
    if vp is not None:
        add("VIX daily change", vp, 1 if vp < -3 else -1 if vp > 5 else 0, "Falling implied vol = risk-on")
    for s, nm in (("AUDJPY=X", "AUD/JPY"), ("^GSPC", None)):
        if nm:
            p = pct(s)
            if p is not None:
                add(f"{nm} (carry proxy)", p, 1 if p > 0.1 else -1 if p < -0.1 else 0, "AUD/JPY up = risk appetite")
    g = pct("GC=F")
    if g is not None:
        add("Gold daily move", g, -1 if g > 0.8 else 1 if g < -0.5 else 0, "Strong gold bid = haven demand")
    chf = pct("USDCHF=X")
    if chf is not None:
        add("USD/CHF (CHF haven)", chf, 1 if chf > 0.15 else -1 if chf < -0.15 else 0, "CHF strength = risk-off")
    tnx = q.get("^TNX")
    if tnx and tnx.get("change") is not None:
        bp = tnx["change"] * 100 if abs(tnx["change"]) < 1 else tnx["change"]
        add("US 10Y yield change (bp)", bp, 1 if bp > 3 else -1 if bp < -5 else 0, "Bull-flattening rally = risk-off")
    hg = pct("HG=F")
    if hg is not None:
        add("Copper daily move", hg, 1 if hg > 0.5 else -1 if hg < -0.5 else 0, "Dr Copper = growth proxy")
    btc = pct("BTC-USD")
    if btc is not None:
        add("Bitcoin 24h", btc, 1 if btc > 2 else -1 if btc < -2 else 0, "Speculative appetite")
    if credit:
        hy = next((c for c in credit if c.get("short") == "US HY"), None)
        if hy and hy.get("chg_1d_bp") is not None:
            v = hy["chg_1d_bp"]
            add("US HY OAS 1d change (bp)", v, 1 if v < -3 else -1 if v > 5 else 0, "Spread tightening = risk-on")
    votes = [s["vote"] for s in sig]
    score = (sum(votes) / len(votes) * 100) if votes else None
    regime = None
    if score is not None:
        regime = ("Strong risk-on" if score >= 50 else "Risk-on" if score >= 15 else
                  "Strong risk-off" if score <= -50 else "Risk-off" if score <= -15 else "Neutral / mixed")
    return {"score": score, "regime": regime, "signals": sig,
            "method": "Equal-weighted vote of transparent cross-asset signals (calculated, not a market quote)."}


SESSIONS = [
    # region, label, tz, open, close, representative index
    ("ASIA", "Tokyo", "Asia/Tokyo", (9, 0), (15, 30), "^N225"),
    ("ASIA", "Hong Kong", "Asia/Hong_Kong", (9, 30), (16, 0), "^HSI"),
    ("ASIA", "Shanghai", "Asia/Shanghai", (9, 30), (15, 0), "000300.SS"),
    ("EU", "Frankfurt / Paris", "Europe/Paris", (9, 0), (17, 30), "^GDAXI"),
    ("EU", "London", "Europe/London", (8, 0), (16, 30), "^FTSE"),
    ("US", "New York", "America/New_York", (9, 30), (16, 0), "^GSPC"),
]


def sessions(q: dict[str, dict]) -> list[dict]:
    now = datetime.now(timezone.utc)
    out = []
    for region, label, tz, o, c, idx in SESSIONS:
        local = now.astimezone(ZoneInfo(tz))
        st = (q.get(idx) or {}).get("status", {}).get("market_state")
        weekday = local.weekday() < 5
        mins = local.hour * 60 + local.minute
        sched_open = weekday and o[0] * 60 + o[1] <= mins < c[0] * 60 + c[1]
        is_open = (st == "REGULAR") if st else sched_open
        out.append({"region": region, "label": label, "tz": tz, "local_time": local.strftime("%H:%M"),
                    "open": is_open, "market_state": st, "index": idx,
                    "hours": f"{o[0]:02d}:{o[1]:02d}–{c[0]:02d}:{c[1]:02d}"})
    return out
