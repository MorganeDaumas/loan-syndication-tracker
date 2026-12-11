"""Loan Syndication Tracker – step 1 data: loan benchmark rates (Euribor, risk-free rates), credit-market
proxies (listed loan / CLO / high-yield / investment-grade ETFs) and the desk overview.

Rules (same as Markets Terminal): every value carries its source, date and delay; a failed source is
shown as unavailable, never estimated; implausible values are rejected, not displayed."""
from __future__ import annotations

import asyncio
import logging
import re
import time
import xml.etree.ElementTree as ET
from datetime import date, datetime, timedelta, timezone

from .. import config, core
from ..providers import fred, official as O, yahoo
from . import centralbanks, feeds, rates
from .store import store

log = logging.getLogger("mt")

# Plausibility bounds for money-market rates (percent). Anything outside is rejected and reported.
RATE_MIN, RATE_MAX = -2.0, 25.0


def _chg_bp(series: list[tuple[str, float]], days: int) -> float | None:
    if len(series) < 2:
        return None
    last_d, last_v = series[-1]
    if days == 1:
        return round((last_v - series[-2][1]) * 100, 2)
    tgt = (date.fromisoformat(last_d) - timedelta(days=days)).isoformat()
    base = None
    for d, v in series:
        if d <= tgt:
            base = v
        else:
            break
    return round((last_v - base) * 100, 2) if base is not None else None


def _sane(series: list[tuple[str, float]], label: str, problems: list[str]) -> list[tuple[str, float]]:
    today = date.today().isoformat()
    out = []
    for d, v in series:
        if d > today:
            problems.append(f"{label}: rejected an observation dated in the future ({d})")
            continue
        if not (RATE_MIN <= v <= RATE_MAX):
            problems.append(f"{label}: rejected an implausible value {v} on {d}")
            continue
        out.append((d, v))
    return out


def _row(code: str, name: str, series: list[tuple[str, float]], **meta) -> dict:
    last = series[-1] if series else None
    return {"code": code, "name": name, "value": last[1] if last else None, "date": last[0] if last else None,
            "chg_1d_bp": _chg_bp(series, 1), "chg_1m_bp": _chg_bp(series, 30), "chg_1y_bp": _chg_bp(series, 365),
            "series": series[-400:], **meta}


# ------------------------------------------------------------------ Euribor (Bank of Finland, 24 h delay)

BOF_URL = "https://reports.suomenpankki.fi/WebForms/ReportViewerPage.aspx"
BOF_PARAMS = {"report": "/tilastot/markkina-_ja_hallinnolliset_korot/euribor_korot_xml_short_en", "output": "xml"}
BOF_PAGE = "https://www.suomenpankki.fi/en/statistics/interest-rates-and-exchange-rates/euribor-rates/"
EURIBOR_TENORS = [("1 week", "1W", 7 / 365), ("1 month", "1M", 1 / 12), ("3 month", "3M", 0.25),
                  ("6 month", "6M", 0.5), ("12 month", "12M", 1.0)]


def _local(tag: str) -> str:
    return tag.rsplit("}", 1)[-1]


def parse_bof_euribor(text: str) -> dict[str, list[tuple[str, float]]]:
    """Bank of Finland XML: <period value=YYYY-MM-DD> … <rate name='3 month (act/360)'><intr value='2.811'/>."""
    root = ET.fromstring(text.lstrip("﻿").encode("utf-8"))
    out: dict[str, list[tuple[str, float]]] = {}
    for period in root.iter():
        if _local(period.tag) != "period":
            continue
        d = (period.get("value") or "")[:10]
        if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", d):
            continue
        for rate in period.iter():
            if _local(rate.tag) != "rate":
                continue
            name = (rate.get("name") or "").split(" (")[0].strip().lower()
            intr = next((c for c in rate if _local(c.tag) == "intr"), None)
            raw = (intr.get("value") if intr is not None else "") or ""
            if not raw.strip():
                continue
            try:
                out.setdefault(name, []).append((d, float(raw.replace(",", "."))))
            except ValueError:
                continue
    for k in out:
        out[k] = sorted(set(out[k]))
    return out


async def euribor() -> dict:
    async def fetch():
        text = await core.http_get(BOF_URL, provider_name="bankoffinland", params=BOF_PARAMS, timeout=40)
        parsed = parse_bof_euribor(text)
        problems: list[str] = []
        rows = []
        for key, code, years in EURIBOR_TENORS:
            s = _sane(parsed.get(key, []), f"Euribor {code}", problems)
            if s:
                rows.append(_row(code, f"Euribor {code}", s, tenor=years))
        if not rows:
            raise core.ProviderError("Bank of Finland: no Euribor observations in the file")
        return {"tenors": rows, "problems": problems}
    e = await core.cached("ls:euribor", 1800, fetch, persist=True)
    return core.envelope(e, source="Bank of Finland (Euribor® rates, © EMMI)", source_url=BOF_PAGE,
                         frequency="Daily, TARGET2 business days (fixed at 11:00 CET)",
                         status="Delayed 24 h (free publication)",
                         licence="Euribor® rates are the property of the European Money Markets Institute. "
                                 "Shown with a 24-hour delay for non-commercial, educational use only.")


# ------------------------------------------------------------------ risk-free overnight rates

async def _sofr() -> dict:
    async def fetch():
        start = (date.today() - timedelta(days=800)).isoformat()
        r = await fred.observations(["SOFR", "SOFR30DAYAVG", "SOFR90DAYAVG"], start=start)
        problems: list[str] = []
        s = _sane(r.get("SOFR", []), "SOFR", problems)
        if not s:
            raise core.ProviderError("SOFR: no observations")
        a30 = _sane(r.get("SOFR30DAYAVG", []), "SOFR 30d avg", problems)
        a90 = _sane(r.get("SOFR90DAYAVG", []), "SOFR 90d avg", problems)
        return _row("SOFR", "SOFR", s, ccy="USD", admin="Federal Reserve Bank of New York",
                    avg30=a30[-1][1] if a30 else None, avg90=a90[-1][1] if a90 else None, problems=problems)
    e = await core.cached("ls:sofr", 1800, fetch, persist=True)
    return core.envelope(e, source="Federal Reserve Bank of New York via FRED (SOFR, SOFR30DAYAVG, SOFR90DAYAVG)",
                         source_url="https://www.newyorkfed.org/markets/reference-rates/sofr",
                         frequency="Daily (published ~08:00 ET for the previous business day)", status="T+1")


async def _estr() -> dict:
    async def fetch():
        r = await O.ecb("EST", "B.EU000A2X2A25.WT", start=(date.today() - timedelta(days=800)).isoformat())
        problems: list[str] = []
        s = _sane(next(iter(r.values()), []), "€STR", problems)
        if not s:
            raise core.ProviderError("€STR: no observations")
        return _row("ESTR", "€STR", s, ccy="EUR", admin="European Central Bank", problems=problems)
    e = await core.cached("ls:estr", 1800, fetch, persist=True)
    return core.envelope(e, source="ECB Data Portal (EST.B.EU000A2X2A25.WT)",
                         source_url="https://data.ecb.europa.eu/data/datasets/EST",
                         frequency="Daily (published 08:00 CET for the previous TARGET2 day)", status="T+1")


async def _sonia() -> dict:
    async def fetch():
        r = await O.boe(["IUDSOIA"], date.today() - timedelta(days=800))
        problems: list[str] = []
        s = _sane(r.get("IUDSOIA", []), "SONIA", problems)
        if not s:
            raise core.ProviderError("SONIA: no observations")
        return _row("SONIA", "SONIA", s, ccy="GBP", admin="Bank of England", problems=problems)
    e = await core.cached("ls:sonia", 1800, fetch, persist=True)
    return core.envelope(e, source="Bank of England IADB (IUDSOIA)",
                         source_url="https://www.bankofengland.co.uk/markets/sonia-benchmark",
                         frequency="Daily (published 09:00 London for the previous business day)", status="T+1")


# Benchmarks we do not redistribute, with the reason (shown on the page instead of a number).
NOT_SHOWN = [
    {"code": "SARON", "name": "SARON (CHF)", "admin": "SIX",
     "reason": "SIX owns SARON; the SNB publishes it for information only and does not allow other uses. "
               "Not redistributed here.",
     "url": "https://www.snb.ch/en/the-snb/mandates-goals/statistics/statistics-pub/current_interest_exchange_rates"},
    {"code": "TONA", "name": "TONA (JPY)", "admin": "Bank of Japan",
     "reason": "No free machine-readable daily feed connected yet. See the official Bank of Japan page.",
     "url": "https://www.boj.or.jp/en/statistics/market/short/mutan/index.htm"},
    {"code": "TERM_SOFR", "name": "CME Term SOFR (1M/3M)", "admin": "CME Group",
     "reason": "Licensed by CME Group. SOFR and the NY Fed SOFR averages are shown instead.",
     "url": "https://www.cmegroup.com/market-data/cme-group-benchmark-administration/term-sofr.html"},
]


async def benchmarks() -> dict:
    eur, sofr, estr, sonia, cb = await asyncio.gather(euribor(), _sofr(), _estr(), _sonia(),
                                                      centralbanks.overview(), return_exceptions=True)

    def ok(x):
        return x if isinstance(x, dict) else {"data": None, "error": str(x), "stale": False, "fetched_at": None}
    return {"euribor": ok(eur), "rfr": [ok(sofr), ok(estr), ok(sonia)], "not_shown": NOT_SHOWN,
            "central_banks": ok(cb), "ts": time.time()}


# ------------------------------------------------------------------ credit-market proxies (listed ETFs)

CREDIT_ETFS = [
    # symbol, name, segment, region
    ("BKLN", "Invesco Senior Loan ETF", "Leveraged loans", "US"),
    ("SRLN", "SPDR Blackstone Senior Loan ETF", "Leveraged loans", "US"),
    ("JAAA", "Janus Henderson AAA CLO ETF", "CLO", "US"),
    ("JBBB", "Janus Henderson B-BBB CLO ETF", "CLO", "US"),
    ("HYG", "iShares iBoxx $ High Yield Corporate Bond ETF", "High yield", "US"),
    ("JNK", "SPDR Bloomberg High Yield Bond ETF", "High yield", "US"),
    ("IHYG.L", "iShares € High Yield Corp Bond UCITS ETF", "High yield", "Europe"),
    ("LQD", "iShares iBoxx $ Investment Grade Corporate Bond ETF", "Investment grade", "US"),
    ("IEAC.L", "iShares Core € Corp Bond UCITS ETF", "Investment grade", "Europe"),
]
ETF_SYMBOLS = [s for s, *_ in CREDIT_ETFS]

# ICE BofA spreads (FRED). ICE's notice forbids reproduction without written permission, so the values are
# only served when the owner explicitly enables it (LS_SHOW_ICE_SPREADS=1); otherwise links are shown.
ICE_SERIES = [
    ("BAMLC0A0CM", "US investment grade OAS"), ("BAMLC0A4CBBB", "US BBB OAS"),
    ("BAMLH0A0HYM2", "US high yield OAS"), ("BAMLH0A1HYBB", "US BB OAS"), ("BAMLH0A2HYB", "US single-B OAS"),
    ("BAMLH0A3HYC", "US CCC & lower OAS"), ("BAMLHE00EHYIOAS", "Euro high yield OAS"),
    ("BAMLEMCBPIOAS", "EM corporate OAS"),
]
SHOW_ICE = config.env("LS_SHOW_ICE_SPREADS", "0") == "1"


def _ret(candles: list[dict], days: int | None, ytd: bool = False, key: str = "a") -> float | None:
    pts = [(c["t"], c.get(key) if c.get(key) is not None else c["c"]) for c in candles if c.get("c") is not None]
    if len(pts) < 2:
        return None
    last_t, last_v = pts[-1]
    if ytd:
        y0 = datetime(datetime.fromtimestamp(last_t, timezone.utc).year, 1, 1, tzinfo=timezone.utc).timestamp()
        prior = [p for p in pts if p[0] < y0]
        base = prior[-1][1] if prior else None
    else:
        tgt = last_t - days * 86400
        prior = [p for p in pts if p[0] <= tgt]
        base = prior[-1][1] if prior else None
    return (last_v / base - 1) * 100 if base else None


async def _etf_history(sym: str) -> dict:
    async def fetch():
        c = await yahoo.chart(sym, "1y", "1d")
        cs = c["candles"]
        if len(cs) < 20:
            raise core.ProviderError(f"{sym}: not enough history")
        closes = [x["c"] for x in cs]
        hi = max(closes)
        return {"tr_1m": _ret(cs, 30), "tr_3m": _ret(cs, 91), "tr_ytd": _ret(cs, None, ytd=True),
                "tr_1y": _ret(cs, 365), "pr_1m": _ret(cs, 30, key="c"),
                "from_high_pct": (closes[-1] / hi - 1) * 100 if hi else None,
                "series": [[datetime.fromtimestamp(x["t"], timezone.utc).date().isoformat(), x["c"]] for x in cs],
                "last_date": datetime.fromtimestamp(cs[-1]["t"], timezone.utc).date().isoformat()}
    return core.envelope(await core.cached(f"ls:etfhist:{sym}", 1800, fetch, persist=True))


async def credit() -> dict:
    await store.ensure(ETF_SYMBOLS, max_age=40)
    hist = await asyncio.gather(*[_etf_history(s) for s in ETF_SYMBOLS])
    rows = []
    for (sym, name, seg, region), h in zip(CREDIT_ETFS, hist):
        rows.append({"symbol": sym, "name": name, "segment": seg, "region": region,
                     "quote": store.public(sym), "history": h})
    ice = None
    if SHOW_ICE:
        ice = await rates.credit()
    return {
        "etfs": rows,
        "etf_note": "Listed ETFs are traded proxies for each credit segment, not the loan or bond indices themselves. "
                    "Total returns use Yahoo's dividend-adjusted closes; 'from 52w high' uses prices only.",
        "etf_source": "Yahoo Finance (exchange-delayed quotes; see the badge on each line)",
        "ice": ice, "ice_enabled": SHOW_ICE,
        "ice_links": [{"id": sid, "name": nm, "url": f"https://fred.stlouisfed.org/series/{sid}"} for sid, nm in ICE_SERIES],
        "ice_note": "ICE BofA option-adjusted spreads are published on FRED, but ICE Data Indices forbids "
                    "reproducing them without written permission, so they are linked rather than copied here.",
        "ts": time.time(),
    }


# ------------------------------------------------------------------ desk overview

# Headline filter: applied to the TITLE only (summaries are too noisy), with personal-finance stories excluded.
CREDIT_NEWS_RE = re.compile(
    r"\b(loans?|lenders?|lending|borrow\w*|credit(?!\s+cards?)|private credit|debt|refinanc\w*|bonds?|notes? sale|"
    r"default\w*|downgrad\w*|rating (?:cut|outlook)|junk|high.yield|investment.grade|leveraged|buyouts?|LBO|"
    r"private equity|direct lend\w*|CLOs?|syndicat\w*|bridge (?:loan|financing)|financing|acquisitions?|"
    r"acquires?|takeover|merger|IPO|bankrupt\w*|Chapter 11|restructur\w*|insolven\w*|project finance|"
    r"infrastructure|data cent(?:er|re)s?|Basel|capital requirements?|bank capital|risk transfer)\b", re.I)
NOT_DESK_RE = re.compile(
    r"(^[\'\u2018\u201c\"]?I\b|\bmy (?:wife|husband|mother|father|son|daughter|kids?|parents?)\b|\bhow do I\b|"
    r"\bshould I\b|\bretire\w*|\b401\(k\)|credit cards?|student loans?|mortgage rates? today|where to eat)", re.I)


MARKET_SYMBOLS = ["^STOXX50E", "^GSPC", "^VIX", "EURUSD=X", "EURGBP=X", "EURCHF=X", "^TNX", "BZ=F", "TTF=F", "GC=F"]


async def desk() -> dict:
    await store.ensure(ETF_SYMBOLS + MARKET_SYMBOLS, max_age=40)
    bench, de, news, cal = await asyncio.gather(benchmarks(), rates.de_curve(), feeds.news(), feeds.calendar(),
                                                return_exceptions=True)
    bench = bench if isinstance(bench, dict) else {}
    # Bund 10Y (Bundesbank, end of day)
    bund = None
    if isinstance(de, dict):
        snap = ((de.get("data") or {}).get("snapshots") or {})
        cur, prev = snap.get("current"), snap.get("prev_day")
        if cur:
            p10 = next((p for p in cur["points"] if abs(p["tenor"] - 10) < 1e-9), None)
            pp = next((p for p in (prev or {}).get("points", []) if abs(p["tenor"] - 10) < 1e-9), None)
            if p10:
                bund = {"value": p10["yield"], "date": cur["date"],
                        "chg_1d_bp": (p10["yield"] - pp["yield"]) * 100 if pp else None,
                        "source": "Deutsche Bundesbank (end of day)"}
    # credit-relevant headlines
    items = []
    if isinstance(news, dict):
        for it in ((news.get("data") or {}).get("items") or []):
            t = it.get("title") or ""
            if CREDIT_NEWS_RE.search(t) and not NOT_DESK_RE.search(t):
                items.append({k: it.get(k) for k in ("id", "title", "link", "source", "ts", "impact", "via")})
            if len(items) >= 14:
                break
    # agenda: central-bank decisions (official calendars) + high-impact releases, next 10 days
    now = time.time()
    agenda = [{"ts": m["ts"], "title": f"{m['name']} – policy decision", "country": m["country"],
               "kind": "central_bank", "approx_time": m.get("approx_time")}
              for m in centralbanks.upcoming(days=10) if m["bank"] != "PBOC"]
    if isinstance(cal, dict):
        for ev in (cal.get("data") or {}).get("events", []):
            if ev.get("impact") == "high" and ev.get("kind") != "central_bank" and ev.get("ts") and \
                    now - 3600 <= ev["ts"] <= now + 10 * 86400:
                agenda.append({"ts": ev["ts"], "title": ev.get("title"), "country": ev.get("country"),
                               "kind": "data", "forecast": ev.get("forecast"), "previous": ev.get("previous"),
                               "actual": ev.get("actual")})
    agenda.sort(key=lambda x: x["ts"])
    return {"benchmarks": bench, "bund10": bund,
            "etfs": [{"symbol": s, "name": n, "segment": g, "region": r, "quote": store.public(s)} for s, n, g, r in CREDIT_ETFS],
            "markets": [store.public(s) for s in MARKET_SYMBOLS if store.public(s)],
            "news": items, "agenda": agenda[:14],
            "news_note": "Credit-related headlines picked from the public news feeds by keywords in the title (loans, debt, "
                         "refinancing, defaults, M&A, IPOs, private credit…). Dedicated loan-market feeds arrive in step 2.",
            "ts": time.time()}
