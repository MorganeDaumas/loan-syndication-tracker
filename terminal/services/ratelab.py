"""Rates, credit & volatility analytics (shared by the website and the PDF).

Sources (all free and official unless stated):
  US  — FRED constant-maturity Treasury yields (DGS*), daily since 1962
  DE  — Deutsche Bundesbank term-structure yields, daily since 1997
  UK  — Bank of England IADB nominal par yields (5Y/10Y/20Y), daily
  JP  — Japan Ministry of Finance JGB benchmark yields (jgbcme*.csv), daily since 1974
  FR/IT/ES — ECB long-term interest rates (monthly averages); no free official daily OAT/BTP curve exists
  CN  — no free official machine-readable source accessible (ChinaBond requires subscription) → shown as unavailable
  Credit OAS — ICE BofA via FRED; vol indices — Cboe/ICE via Yahoo Finance.
"""
from __future__ import annotations

import asyncio
import csv
import io
import math
import statistics
import time
from datetime import date, datetime, timedelta, timezone

from .. import core
from ..providers import official as O
from . import rates
from .research import daily_closes, fred_series, percentile_of

core.provider("mof", "Japan Ministry of Finance – JGB interest rates", "https://www.mof.go.jp/english/policy/jgbs/reference/interest_rate/")

MOF_CUR = "https://www.mof.go.jp/english/policy/jgbs/reference/interest_rate/jgbcme.csv"
MOF_ALL = "https://www.mof.go.jp/english/policy/jgbs/reference/interest_rate/historical/jgbcme_all.csv"
US_CMT = {"1M": ("DGS1MO", 1 / 12), "3M": ("DGS3MO", 0.25), "6M": ("DGS6MO", 0.5), "1Y": ("DGS1", 1), "2Y": ("DGS2", 2),
          "3Y": ("DGS3", 3), "5Y": ("DGS5", 5), "7Y": ("DGS7", 7), "10Y": ("DGS10", 10), "20Y": ("DGS20", 20), "30Y": ("DGS30", 30)}
COUNTRY = {"US": "United States", "DE": "Germany", "FR": "France", "GB": "United Kingdom", "JP": "Japan", "CN": "China",
           "IT": "Italy", "ES": "Spain"}


def _parse_mof(text: str) -> dict[str, list[tuple[str, float]]]:
    out: dict[str, list[tuple[str, float]]] = {}
    hdr = None
    for row in csv.reader(io.StringIO(text)):
        if not row:
            continue
        if row[0] == "Date":
            hdr = row
            for h in hdr[1:]:
                out.setdefault(h, [])
            continue
        if hdr is None or "/" not in row[0]:
            continue
        try:
            y, m, d = (int(x) for x in row[0].split("/"))
            ds = f"{y:04d}-{m:02d}-{d:02d}"
        except ValueError:
            continue
        for h, v in zip(hdr[1:], row[1:]):
            v = v.strip()
            if v and v != "-":
                try:
                    out[h].append((ds, float(v)))
                except ValueError:
                    pass
    return out


async def jgb() -> dict[str, list[tuple[str, float]]]:
    async def fetch():
        allt, cur = await asyncio.gather(core.http_get(MOF_ALL, provider_name="mof", timeout=60),
                                         core.http_get(MOF_CUR, provider_name="mof", timeout=30), return_exceptions=True)
        out: dict[str, dict[str, float]] = {}
        for t in (allt, cur):
            if isinstance(t, Exception):
                continue
            for k, s in _parse_mof(t).items():
                out.setdefault(k, {}).update(dict(s))
        if not out:
            raise core.ProviderError("MOF JGB files unavailable")
        return {k: sorted(v.items()) for k, v in out.items() if k in ("1Y", "2Y", "3Y", "5Y", "7Y", "10Y", "20Y", "30Y", "40Y")}
    e = await core.cached("mof:jgb", 6 * 3600, fetch, persist=True)
    if e.value is None:
        raise core.ProviderError(e.error or "MOF JGB unavailable")
    return e.value


async def bund(start: str = "1997-01-01") -> dict[int, list[tuple[str, float]]]:
    async def fetch():
        r = await O.bundesbank_curve(start, maturities=[1, 2, 3, 5, 7, 10, 15, 20, 30])
        return {str(k): v for k, v in r.items()}
    e = await core.cached(f"bbk:long:{start}", 6 * 3600, fetch, persist=True)
    if e.value is None:
        raise core.ProviderError(e.error or "Bundesbank unavailable")
    return {int(k): v for k, v in e.value.items()}


async def gilts() -> dict[str, list[tuple[str, float]]]:
    async def fetch():
        return await O.boe(["IUDSNPY", "IUDMNPY", "IUDLNPY"], date.today() - timedelta(days=365 * 12))
    e = await core.cached("boe:long", 6 * 3600, fetch, persist=True)
    if e.value is None:
        raise core.ProviderError(e.error or "BoE unavailable")
    return e.value


def _near(s: list[tuple[str, float]], target: str):
    best = None
    for d, v in s:
        if d <= target:
            best = (d, v)
        else:
            break
    return best


def _chg(s: list[tuple[str, float]], days: int) -> float | None:
    if not s:
        return None
    t = (date.fromisoformat(s[-1][0]) - timedelta(days=days)).isoformat()
    p = _near(s, t)
    return (s[-1][1] - p[1]) * 100 if p else None


def _diff(a: list[tuple[str, float]], b: list[tuple[str, float]], scale: float = 100) -> list[tuple[str, float]]:
    db = dict(b)
    return [(d, (v - db[d]) * scale) for d, v in a if d in db]


def _thin(s: list[tuple[str, float]], max_pts: int = 900) -> list[tuple[str, float]]:
    if len(s) <= max_pts:
        return s
    step = len(s) / max_pts
    out = [s[int(i * step)] for i in range(max_pts)]
    if out[-1] != s[-1]:
        out.append(s[-1])
    return out


async def recessions() -> list[dict]:
    """NBER recession periods from FRED USREC (monthly 0/1)."""
    try:
        s = await fred_series("USREC", "1950-01-01")
    except Exception:  # noqa: BLE001
        return []
    out, start = [], None
    for d, v in s:
        if v >= 1 and start is None:
            start = d
        elif v < 1 and start is not None:
            out.append({"start": start, "end": d})
            start = None
    if start:
        out.append({"start": start, "end": s[-1][0]})
    return out


def slope_diag(name: str, s: list[tuple[str, float]]) -> dict | None:
    if not s:
        return None
    last = s[-1][1]
    ch3 = _chg([(d, v / 100) for d, v in s], 91)
    inv = [d for d, v in s if v < 0]
    state = "INVERTED" if last < 0 else "FLAT" if last < 50 else "STEEP"
    txt = {"INVERTED": "Inverted curve: short rates above long rates — the market prices future rate cuts; historically a recession warning.",
           "FLAT": "Flat curve: typical of a late cycle after central-bank hikes.",
           "STEEP": "Positively sloped curve: normal expansion configuration, no recession signal."}[state]
    return {"name": name, "bp": last, "date": s[-1][0], "chg_3m": ch3, "state": state, "reading": txt,
            "last_inversion": inv[-1] if inv else None}


async def global_rates() -> dict:
    async def build():
        out: dict = {"cards": [], "history": {}, "spreads": {}, "slopes": {}, "unavailable": {}, "sources": {}}
        us = {}
        for k in ("3M", "2Y", "5Y", "10Y", "30Y"):
            try:
                us[k] = await fred_series(US_CMT[k][0], "1990-01-01")
            except Exception as ex:  # noqa: BLE001
                out["unavailable"][f"US {k}"] = str(ex)
        try:
            de = await bund()
        except Exception as ex:  # noqa: BLE001
            de = {}
            out["unavailable"]["DE"] = str(ex)
        try:
            jp = await jgb()
        except Exception as ex:  # noqa: BLE001
            jp = {}
            out["unavailable"]["JP"] = str(ex)
        try:
            gb = await gilts()
        except Exception as ex:  # noqa: BLE001
            gb = {}
            out["unavailable"]["GB"] = str(ex)
        irs = ((await rates.euro_10y_monthly()).get("data") or {})
        ten = {"US": us.get("10Y", []), "DE": de.get(10, []), "GB": gb.get("IUDMNPY", []), "JP": jp.get("10Y", []),
               "FR": irs.get("FR", []), "IT": irs.get("IT", []), "ES": irs.get("ES", [])}
        freq = {"US": "Daily", "DE": "Daily", "GB": "Daily", "JP": "Daily", "FR": "Monthly", "IT": "Monthly", "ES": "Monthly"}
        src = {"US": "FRED DGS10 (US Treasury CMT)", "DE": "Deutsche Bundesbank", "GB": "Bank of England IUDMNPY",
               "JP": "Japan MOF JGB benchmark", "FR": "ECB long-term rates (monthly avg)", "IT": "ECB long-term rates (monthly avg)",
               "ES": "ECB long-term rates (monthly avg)"}
        out["sources"] = src
        for cc in ("US", "DE", "FR", "GB", "JP", "IT", "ES"):
            s = ten[cc]
            if not s:
                continue
            daily = freq[cc] == "Daily"
            prev = s[-2] if len(s) > 1 else None
            out["cards"].append({"cc": cc, "name": COUNTRY[cc], "tenor": "10Y", "yield": s[-1][1], "date": s[-1][0],
                                 "chg": (s[-1][1] - prev[1]) * 100 if prev else None, "chg_label": "1D" if daily else "1M",
                                 "chg_1m": _chg(s, 30), "chg_1y": _chg(s, 365), "frequency": freq[cc], "source": src[cc]})
            cut = (date.today() - timedelta(days=365 * 12)).isoformat()
            out["history"][cc] = _thin([x for x in s if x[0] >= cut], 1200)
        out["unavailable"]["CN"] = "No free official machine-readable source for China government bond yields (ChinaBond requires a subscription)."
        bund10 = ten["DE"]
        for cc, nm in (("US", "UST – Bund"), ("GB", "Gilt – Bund"), ("JP", "JGB – Bund"), ("FR", "OAT – Bund"), ("IT", "BTP – Bund"), ("ES", "Bonos – Bund")):
            if not ten[cc] or not bund10:
                continue
            if freq[cc] == "Daily":
                sp = _diff(ten[cc], bund10)
            else:
                bm = {}
                for d, v in bund10:
                    bm.setdefault(d[:7], []).append(v)
                sp = [(d, (v - statistics.mean(bm[d[:7]])) * 100) for d, v in ten[cc] if d[:7] in bm]
            if sp:
                out["spreads"][cc] = {"name": nm, "bp": sp[-1][1], "date": sp[-1][0], "frequency": freq[cc],
                                      "chg_1m": sp[-1][1] - (_near(sp, (date.fromisoformat(sp[-1][0]) - timedelta(days=30)).isoformat()) or sp[-1])[1],
                                      "series": _thin([x for x in sp if x[0] >= (date.today() - timedelta(days=365 * 12)).isoformat()], 900)}
        # 2s10s slopes: US, Germany, Japan (France has no free daily 2Y)
        try:
            us_s = await fred_series("T10Y2Y", "1976-01-01")
            us_s = [(d, v * 100) for d, v in us_s]
        except Exception:  # noqa: BLE001
            us_s = _diff(us.get("10Y", []), us.get("2Y", []))
        de_s = _diff(de.get(10, []), de.get(2, []))
        jp_s = _diff(jp.get("10Y", []), jp.get("2Y", []))
        for cc, s in (("US", us_s), ("DE", de_s), ("JP", jp_s)):
            if s:
                out["slopes"][cc] = {**(slope_diag(COUNTRY[cc], s) or {}),
                                     "series": _thin([x for x in s if x[0] >= "1997-01-01"], 1500)}
        out["unavailable"]["FR 2s10s"] = "France 2Y: no free official daily series (Banque de France Webstat needs a registered API key)."
        out["recessions"] = await recessions()
        # multi-country curves (latest)
        curves = []
        if all(us.get(k) for k in ("3M", "2Y", "5Y", "10Y", "30Y")):
            curves.append({"cc": "US", "name": "United States", "points": [{"tenor": US_CMT[k][1], "yield": us[k][-1][1]} for k in ("3M", "2Y", "5Y", "10Y", "30Y")], "date": us["10Y"][-1][0]})
        if de:
            curves.append({"cc": "DE", "name": "Germany", "points": [{"tenor": m, "yield": de[m][-1][1]} for m in sorted(de) if de[m]], "date": de[10][-1][0] if de.get(10) else None})
        if gb:
            curves.append({"cc": "GB", "name": "United Kingdom", "points": [{"tenor": t, "yield": gb[c][-1][1]} for c, t in (("IUDSNPY", 5), ("IUDMNPY", 10), ("IUDLNPY", 20)) if gb.get(c)], "date": (gb.get("IUDMNPY") or [[None]])[-1][0]})
        if jp:
            curves.append({"cc": "JP", "name": "Japan", "points": [{"tenor": int(k[:-1]), "yield": jp[k][-1][1]} for k in ("1Y", "2Y", "3Y", "5Y", "7Y", "10Y", "20Y", "30Y", "40Y") if jp.get(k)], "date": jp["10Y"][-1][0] if jp.get("10Y") else None})
        try:
            ea = (await rates.ea_curve("A")).get("data") or {}
            cur = (ea.get("snapshots") or {}).get("current")
            if cur:
                curves.append({"cc": "EA", "name": "Euro area AAA", "points": cur["points"], "date": cur["date"]})
        except Exception:  # noqa: BLE001
            pass
        out["curves"] = curves
        out["ts"] = time.time()
        return out
    e = await core.cached("rl:global", 1800, build, persist=True)
    return core.envelope(e)


def _deform_read(d2: float | None, d10: float | None) -> str:
    if d2 is None or d10 is None:
        return "n/a"
    if d2 > 0 and d10 > 0:
        return "Bear flattening" if d2 > d10 else "Bear steepening"
    if d2 < 0 and d10 < 0:
        return "Bull steepening" if d2 < d10 else "Bull flattening"
    return "Steepening twist" if d10 > d2 else "Flattening twist"


async def us_curve_detail() -> dict:
    async def build():
        ser = {}
        res = await asyncio.gather(*(fred_series(sid, "2014-01-01") for sid, _ in US_CMT.values()), return_exceptions=True)
        for (k, (sid, t)), r in zip(US_CMT.items(), res):
            if not isinstance(r, Exception) and r:
                ser[k] = r
        if "10Y" not in ser:
            raise core.ProviderError("FRED Treasury yields unavailable")
        last = ser["10Y"][-1][0]
        ld = date.fromisoformat(last)
        snaps = {}
        for lab, days in (("today", 0), ("1w", 7), ("1m", 30), ("1y", 365)):
            tgt = (ld - timedelta(days=days)).isoformat()
            pts = []
            for k, (sid, t) in US_CMT.items():
                if k in ser:
                    nb = _near(ser[k], tgt)
                    if nb:
                        pts.append({"tenor": t, "label": k, "yield": nb[1], "date": nb[0]})
            snaps[lab] = pts
        deform = {}
        for lab in ("1w", "1m", "1y"):
            old = {p["label"]: p["yield"] for p in snaps[lab]}
            bars = [{"label": p["label"], "bp": (p["yield"] - old[p["label"]]) * 100} for p in snaps["today"] if p["label"] in old]
            d2 = next((b["bp"] for b in bars if b["label"] == "2Y"), None)
            d10 = next((b["bp"] for b in bars if b["label"] == "10Y"), None)
            deform[lab] = {"bars": bars, "reading": _deform_read(d2, d10), "d2": d2, "d10": d10}
        sp = {}
        if "2Y" in ser:
            sp["2s10s"] = _diff(ser["10Y"], ser["2Y"])
        if "3M" in ser:
            sp["3m10y"] = _diff(ser["10Y"], ser["3M"])
        if "5Y" in ser and "30Y" in ser:
            sp["5s30s"] = _diff(ser["30Y"], ser["5Y"])
        cards = []
        for k in ("3M", "2Y", "5Y", "10Y", "30Y"):
            if k in ser:
                cards.append({"label": f"UST {k}", "value": ser[k][-1][1], "unit": "%", "chg": _chg(ser[k], 7), "chg_label": "1W"})
        for k, s in sp.items():
            p = _near(s, (ld - timedelta(days=30)).isoformat())
            cards.append({"label": k, "value": s[-1][1], "unit": "bp", "chg": s[-1][1] - p[1] if p else None, "chg_label": "1M"})
        return {"snapshots": snaps, "deformation": deform, "cards": cards, "as_of": last,
                "spreads": {k: [x for x in v if x[0] >= (ld - timedelta(days=365 * 3)).isoformat()] for k, v in sp.items()},
                "source": "FRED – US Treasury constant-maturity yields (H.15), published with a one-day lag"}
    e = await core.cached("rl:uscurve", 1800, build, persist=True)
    return core.envelope(e)


FRED_TABLE = [
    ("Fed funds effective", "DFF"), ("SOFR", "SOFR"), ("ECB deposit facility rate", "ECBDFR"),
    ("US 10Y real yield (TIPS)", "DFII10"), ("US 10Y breakeven inflation", "T10YIE"), ("5y5y forward inflation", "T5YIFR"),
    ("US high-yield OAS", "BAMLH0A0HYM2"), ("US investment-grade OAS", "BAMLC0A0CM"), ("Euro high-yield OAS", "BAMLHE00EHYIOAS"),
    ("Bund 10Y (monthly, OECD)", "IRLTLT01DEM156N"), ("OAT 10Y (monthly, OECD)", "IRLTLT01FRM156N"),
    ("Gilt 10Y (monthly, OECD)", "IRLTLT01GBM156N"), ("JGB 10Y (monthly, OECD)", "IRLTLT01JPM156N"),
]


async def fred_table() -> dict:
    async def build():
        res = await asyncio.gather(*(fred_series(sid, "2010-01-01") for _, sid in FRED_TABLE), return_exceptions=True)
        rows = []
        for (nm, sid), s in zip(FRED_TABLE, res):
            if isinstance(s, Exception) or not s:
                rows.append({"name": nm, "id": sid, "error": str(s) if isinstance(s, Exception) else "no data"})
                continue
            cut = (date.fromisoformat(s[-1][0]) - timedelta(days=365 * 3)).isoformat()
            rows.append({"name": nm, "id": sid, "last": s[-1][1], "date": s[-1][0], "chg_1w": _chg(s, 7), "chg_1m": _chg(s, 30),
                         "chg_1y": _chg(s, 365), "pct_3y": percentile_of([v for d, v in s if d >= cut], s[-1][1]),
                         "spark": [v for _, v in s[-260:]][::5]})
        by = {r["id"]: r for r in rows}
        decomp = None
        try:
            n10 = await fred_series("DGS10", "2020-01-01")
            if by.get("DFII10", {}).get("last") is not None and by.get("T10YIE", {}).get("last") is not None:
                decomp = {"real": by["DFII10"]["last"], "breakeven": by["T10YIE"]["last"], "nominal": n10[-1][1], "date": n10[-1][0]}
        except Exception:  # noqa: BLE001
            pass
        return {"rows": rows, "decomposition": decomp}
    e = await core.cached("rl:fredtable", 1800, build, persist=True)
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


def line_stats(name: str, sym: str, s: list[tuple[str, float]]) -> dict:
    """Return/vol/RSI/z-score row used by the 'credit & vol lines' table and the technical screener."""
    c = [v for _, v in s]
    if len(c) < 60:
        return {"name": name, "symbol": sym, "error": "insufficient history"}

    def ret(n):
        return (c[-1] / c[-1 - n] - 1) * 100 if len(c) > n and c[-1 - n] else None
    ytd0 = next((v for d, v in reversed(s) if d < f"{s[-1][0][:4]}-01-01"), None)
    r = [math.log(c[i] / c[i - 1]) for i in range(1, len(c)) if c[i - 1] > 0 and c[i] > 0]
    sd = statistics.pstdev(r[-250:]) if len(r) > 30 else None
    m50 = statistics.mean(c[-50:])
    s50 = statistics.pstdev(c[-50:])
    hi, lo = max(c[-252:]), min(c[-252:])
    sma200 = statistics.mean(c[-200:]) if len(c) >= 200 else None
    return {"name": name, "symbol": sym, "last": c[-1], "date": s[-1][0], "r1d": ret(1), "r1w": ret(5), "r1m": ret(21), "r3m": ret(63),
            "ytd": (c[-1] / ytd0 - 1) * 100 if ytd0 else None, "r1y": ret(252),
            "sigma_1d": (r[-1] / sd) if sd else None, "vol_1m": statistics.pstdev(r[-21:]) * math.sqrt(252) * 100 if len(r) > 21 else None,
            "rsi14": _rsi(c[-150:]), "z50": (c[-1] - m50) / s50 if s50 else None,
            "range_pos": (c[-1] - lo) / (hi - lo) * 100 if hi > lo else None, "high_52w": hi, "low_52w": lo,
            "trend": None if sma200 is None else ("Uptrend" if c[-1] > sma200 and m50 > sma200 else "Downtrend" if c[-1] < sma200 and m50 < sma200 else "Neutral"),
            "spark": c[-22:]}


def _dated(closes: list[tuple[float, float]]) -> list[tuple[str, float]]:
    m = {}
    for t, v in closes:
        m[datetime.fromtimestamp(t, timezone.utc).strftime("%Y-%m-%d")] = v
    return sorted(m.items())


async def credit_vol() -> dict:
    async def build():
        syms = {"^VIX": "VIX", "^VIX3M": "VIX3M", "^GSPC": "S&P 500", "^MOVE": "MOVE (rates vol)", "^OVX": "OVX (crude vol)",
                "^GVZ": "GVZ (gold vol)", "^VVIX": "VVIX"}
        res = await asyncio.gather(*(daily_closes(s, "5y") for s in syms), return_exceptions=True)
        d = {s: _dated(r) for s, r in zip(syms, res) if not isinstance(r, Exception) and r}
        out: dict = {"series": {}, "lines": []}
        if "^GSPC" in d:
            spx = d["^GSPC"]
            c = [v for _, v in spx]
            rv = []
            for i in range(21, len(c)):
                r = [math.log(c[j] / c[j - 1]) for j in range(i - 20, i + 1)]
                rv.append((spx[i][0], statistics.pstdev(r) * math.sqrt(252) * 100))
            out["series"]["rv21"] = rv
        if "^VIX" in d:
            out["series"]["vix"] = d["^VIX"]
        if "^VIX" in d and "^VIX3M" in d:
            v3 = dict(d["^VIX3M"])
            out["series"]["vix_vix3m"] = [(dt, v / v3[dt] - 1) for dt, v in d["^VIX"] if v3.get(dt)]
        for s in ("^MOVE", "^OVX", "^GVZ"):
            if s in d:
                out["series"][s] = d[s]
        oas = {}
        for sid, nm in (("BAMLH0A0HYM2", "US HY OAS"), ("BAMLC0A0CM", "US IG OAS"), ("BAMLHE00EHYIOAS", "Euro HY OAS")):
            try:
                s = await fred_series(sid, "2015-01-01")
                oas[sid] = {"name": nm, "points": [(dt, v * 100) for dt, v in s]}
            except Exception:  # noqa: BLE001
                pass
        out["oas"] = oas
        for s, nm in syms.items():
            if s in d and s != "^GSPC":
                out["lines"].append(line_stats(nm, s, d[s]))
        for sid, o in oas.items():
            out["lines"].append(line_stats(o["name"] + " (bp)", sid, o["points"]))
        out["ts"] = time.time()
        return out
    e = await core.cached("rl:creditvol", 900, build, persist=True)
    return core.envelope(e)
