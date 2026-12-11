"""Multi-source verification of central-bank policy rates.

Every bank is read from several independent official sources:

  Fed  – FOMC statement (federalreserve.gov) · NY Fed EFFR API (target range) · FRED
  ECB  – press release "Monetary policy decisions" · ECB key-rates table · ECB Data Portal
  BoE  – Monetary Policy Summary page · BoE Bank Rate history table · BoE IADB
  SNB  – SNB press release · SNB data portal
  BoJ  – BoJ statement / guideline change (PDF) · verified reference
  PBoC – National Interbank Funding Center LPR (chinamoney) · verified reference

The most recent official information wins; sources are cross-checked against each other, and
after every scheduled meeting the decision must be confirmed by an official statement. If it is
not (or if sources disagree), the card carries a visible warning instead of a figure that only
looks current. Nothing is estimated: each value is read verbatim from its source.
"""
from __future__ import annotations

import asyncio
import io
import logging
import re
import time
from datetime import date, datetime, timedelta
from email.utils import parsedate_to_datetime
from zoneinfo import ZoneInfo

from .. import core
from ..providers import official as O

log = logging.getLogger("mt.cbsources")

core.provider("nyfed", "Federal Reserve Bank of New York – Markets API", "https://markets.newyorkfed.org")
core.provider("ecbweb", "ECB website (press releases, key interest rates)", "https://www.ecb.europa.eu")
core.provider("boeweb", "Bank of England website (MPC decisions, Bank Rate history)", "https://www.bankofengland.co.uk")
core.provider("snbweb", "SNB website (monetary policy press releases)", "https://www.snb.ch")
core.provider("boj", "Bank of Japan (monetary policy statements)", "https://www.boj.or.jp/en/mopo/mpmdeci/index.htm")
core.provider("chinamoney", "China Foreign Exchange Trade System / NIFC (LPR)", "https://www.chinamoney.com.cn")

MONTHS = {m: i + 1 for i, m in enumerate(
    ["jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"])}
MONTH_NAMES = ["january", "february", "march", "april", "may", "june", "july", "august",
               "september", "october", "november", "december"]
SOURCE_TIMEOUT = 15.0          # never let one slow website hold the page
CONFIRM_GRACE_H = 3.0          # hours after a decision before a missing confirmation is flagged


def _clean(html: str) -> str:
    html = re.sub(r"<(script|style)[\s\S]*?</\1>", " ", html, flags=re.I)
    t = re.sub(r"<[^>]+>", " ", html)
    t = (t.replace("&nbsp;", " ").replace("&#160;", " ").replace("&ndash;", "–")
          .replace("&amp;", "&").replace("&#39;", "'"))
    return re.sub(r"\s+", " ", t)


def _num(s: str) -> float:
    return float(s.replace("−", "-"))


def _parse_day(s: str) -> date | None:
    """'05 Nov 26', '16 Sep. 2026', '23 December 2026', 'September 24, 2026' → date."""
    s = s.strip().replace(".", "").replace(",", "")
    m = re.match(r"(\d{1,2}) ([A-Za-z]{3})[a-z]* (\d{2,4})$", s)
    if m:
        d, mon, y = int(m.group(1)), MONTHS.get(m.group(2).lower()), int(m.group(3))
    else:
        m = re.match(r"([A-Za-z]{3})[a-z]* (\d{1,2}) (\d{4})$", s)
        if not m:
            return None
        mon, d, y = MONTHS.get(m.group(1).lower()), int(m.group(2)), int(m.group(3))
    if not mon:
        return None
    if y < 100:   # two-digit years: '26' → 2026 but '90' → 1990 (BoE history goes back to 1694)
        y += 2000 if 2000 + y <= date.today().year + 1 else 1900
    try:
        return date(y, mon, d)
    except ValueError:
        return None


async def _guard(coro, label: str):
    """Run one source with a timeout; a failing source returns an error record, never raises."""
    try:
        return await asyncio.wait_for(coro, timeout=SOURCE_TIMEOUT)
    except asyncio.TimeoutError:
        return {"source": label, "error": "timed out"}
    except Exception as e:  # noqa: BLE001 – a source must never break the monitor
        return {"source": label, "error": (str(e) or type(e).__name__)[:160]}


async def _cached_keep_latest(key: str, ttl: float, fetch, date_field: str = "decision_date"):
    """Cache a statement-type source, keeping the most recent statement ever seen (feeds and
    listings roll older items off; a statement stays valid until a newer one appears)."""
    async def f():
        prev = core.peek(key)
        pv = prev.value if prev and prev.value else None
        new = await fetch()
        if not new:
            return pv
        if pv and (pv.get(date_field) or "") > (new.get(date_field) or ""):
            return pv
        return new
    e = await core.cached(key, ttl, f, persist=True, stale_ttl=120 * 86400)
    if e.value is None and e.error:
        raise core.ProviderError(e.error)
    return e.value


def _ttl(code: str, base: float) -> float:
    """Re-check every minute around a decision, otherwise every `base` seconds."""
    from .centralbanks import CALENDARS
    cal = CALENDARS.get(code)
    if not cal:
        return base
    now = time.time()
    for ts in _meeting_times(code):
        if -3600 <= now - ts <= 8 * 3600:
            return 60.0
    return base


def _meeting_times(code: str) -> list[float]:
    from .centralbanks import CALENDARS
    cal = CALENDARS.get(code) or {}
    if not cal:
        return []
    t, tz = cal["time"]
    hh, mm = map(int, t.split(":"))
    out = []
    for ds in cal["dates"]:
        d = date.fromisoformat(ds)
        out.append(datetime(d.year, d.month, d.day, hh, mm, tzinfo=ZoneInfo(tz)).timestamp())
    return sorted(out)


def last_meeting(code: str, grace_h: float = 0.0) -> tuple[str, float] | None:
    """Most recent scheduled decision whose announcement time (+grace) has passed."""
    from .centralbanks import CALENDARS
    cal = CALENDARS.get(code) or {}
    now = time.time()
    best = None
    for ds, ts in zip(sorted(cal.get("dates", [])), _meeting_times(code)):
        if ts + grace_h * 3600 <= now:
            best = (ds, ts)
    return best


# ============================================================== Fed

async def fed_statement() -> dict | None:
    async def fetch():
        st = await O.fomc_latest()
        if not st:
            return None
        return {"source": "FOMC statement", "kind": "statement", "rate": st["upper"], "lower": st["lower"],
                "decision_date": st["date"], "effective": st["effective"], "action": st["action"], "url": st["url"]}
    return await _cached_keep_latest("cbs:fed:stmt", _ttl("FED", 120), fetch)


async def fed_nyfed() -> dict | None:
    async def fetch():
        j = await core.http_get("https://markets.newyorkfed.org/api/rates/unsecured/effr/last/1.json",
                                provider_name="nyfed", expect="json", timeout=15)
        r = (j.get("refRates") or [None])[0]
        if not r or r.get("targetRateTo") is None:
            return None
        return {"source": "NY Fed (EFFR target range)", "kind": "series", "rate": float(r["targetRateTo"]),
                "lower": float(r["targetRateFrom"]), "as_of": r["effectiveDate"],
                "effective_rate": r.get("percentRate"), "url": "https://www.newyorkfed.org/markets/reference-rates/effr"}
    e = await core.cached("cbs:fed:nyfed", _ttl("FED", 600), fetch, persist=True)
    if e.value is None and e.error:
        raise core.ProviderError(e.error)
    return e.value


# ============================================================== ECB

ECB_RE = re.compile(
    r"interest rates on the deposit facility, the main refinancing operations and the marginal lending facility "
    r"will (?:remain unchanged at|be (increased|raised|decreased|reduced|lowered|cut) to) "
    r"(-?\d+(?:\.\d+)?)\s?%, (-?\d+(?:\.\d+)?)\s?% and (-?\d+(?:\.\d+)?)\s?% respectively"
    r"(?:,? with effect from (\d{1,2} [A-Za-z]+ \d{4}))?", re.I)


def parse_ecb_statement(text: str) -> dict | None:
    m = ECB_RE.search(_clean(text))
    if not m:
        return None
    verb = (m.group(1) or "").lower()
    action = "hold" if not verb else ("raise" if verb in ("increased", "raised") else "cut")
    eff = _parse_day(m.group(5)) if m.group(5) else None
    return {"action": action, "dfr": _num(m.group(2)), "mro": _num(m.group(3)), "mlf": _num(m.group(4)),
            "effective": eff.isoformat() if eff else None}


async def ecb_statement() -> dict | None:
    async def fetch():
        xml = await core.http_get("https://www.ecb.europa.eu/rss/press.html", provider_name="ecbweb", timeout=20)
        for item in re.findall(r"<item>(.*?)</item>", xml, re.S):
            title = re.search(r"<title>(.*?)</title>", item, re.S)
            if not title or "monetary policy decisions" not in title.group(1).lower():
                continue
            link = re.search(r"<link>\s*(?:<!\[CDATA\[)?\s*(\S+?)\s*(?:\]\]>)?\s*</link>", item, re.S)
            pub = re.search(r"<pubDate>\s*(?:<!\[CDATA\[)?(.*?)(?:\]\]>)?\s*</pubDate>", item, re.S)
            if not link or not pub:
                continue
            url = link.group(1).replace("europa.eu//", "europa.eu/")
            if not url.startswith("https://www.ecb.europa.eu/"):
                continue
            d = parsedate_to_datetime(pub.group(1).strip()).astimezone(ZoneInfo("Europe/Berlin")).date()
            dec = parse_ecb_statement(await core.http_get(url, provider_name="ecbweb", timeout=20))
            if not dec:
                raise core.ProviderError("ECB decision press release found but the rates could not be read")
            return {"source": "ECB press release", "kind": "statement", "rate": dec["dfr"], "mro": dec["mro"],
                    "mlf": dec["mlf"], "decision_date": d.isoformat(), "effective": dec["effective"] or d.isoformat(),
                    "action": dec["action"], "url": url}
        return None
    return await _cached_keep_latest("cbs:ecb:stmt", _ttl("ECB", 600), fetch)


def parse_ecb_table(html: str) -> list[dict]:
    """ECB 'Key ECB interest rates' table → [{effective, dfr, mro, mlf}] newest first."""
    i = html.find("<table")
    rows = re.findall(r"<tr[\s\S]*?</tr>", html[i:i + 200000] if i >= 0 else "")
    out, year = [], None
    for r in rows:
        cells = [_clean(c).strip() for c in re.findall(r"<t[dh][^>]*>([\s\S]*?)</t[dh]>", r)]
        cells = [c for c in cells if c not in ("",)]
        if not cells:
            continue
        if re.fullmatch(r"\d{4}", cells[0]):
            year = cells[0]
            cells = cells[1:]
        if not cells or not year:
            continue
        d = _parse_day(f"{cells[0]} {year}")
        nums = [c for c in cells[1:] if re.fullmatch(r"-?\d+(?:\.\d+)?", c)]
        if d and len(nums) >= 3:
            out.append({"effective": d.isoformat(), "dfr": float(nums[0]), "mro": float(nums[1]), "mlf": float(nums[-1])})
    return sorted(out, key=lambda x: x["effective"], reverse=True)


async def ecb_table() -> dict | None:
    async def fetch():
        html = await core.http_get(
            "https://www.ecb.europa.eu/stats/policy_and_exchange_rates/key_ecb_interest_rates/html/index.en.html",
            provider_name="ecbweb", timeout=20)
        rows = parse_ecb_table(html)
        if not rows:
            raise core.ProviderError("ECB key interest rates table could not be read")
        r = rows[0]
        prev = rows[1] if len(rows) > 1 else None
        return {"source": "ECB key interest rates table", "kind": "table", "rate": r["dfr"], "mro": r["mro"], "mlf": r["mlf"],
                "effective": r["effective"], "prev_rate": prev["dfr"] if prev else None,
                "url": "https://www.ecb.europa.eu/stats/policy_and_exchange_rates/key_ecb_interest_rates/html/index.en.html"}
    e = await core.cached("cbs:ecb:table", _ttl("ECB", 900), fetch, persist=True)
    if e.value is None and e.error:
        raise core.ProviderError(e.error)
    return e.value


# ============================================================== BoE

BOE_TITLE_RE = re.compile(r"Bank Rate (increased|raised|reduced|cut|lowered|maintained|held|kept) (?:to|at) (\d+(?:\.\d+)?)\s?%", re.I)


async def boe_statement() -> dict | None:
    async def fetch():
        lm = last_meeting("BOE")
        if not lm:
            return None
        d = date.fromisoformat(lm[0])
        url = f"https://www.bankofengland.co.uk/monetary-policy-summary-and-minutes/{d.year}/{MONTH_NAMES[d.month - 1]}-{d.year}"
        html = await core.http_get(url, provider_name="boeweb", timeout=20)
        title = re.search(r"<title>([\s\S]*?)</title>", html)
        m = BOE_TITLE_RE.search(_clean(title.group(1)) if title else "")
        if not m:
            return None   # page exists but the decision is not published yet
        verb = m.group(1).lower()
        action = "hold" if verb in ("maintained", "held", "kept") else ("raise" if verb in ("increased", "raised") else "cut")
        return {"source": "BoE Monetary Policy Summary", "kind": "statement", "rate": float(m.group(2)),
                "decision_date": d.isoformat(), "effective": d.isoformat(), "action": action, "url": url}
    return await _cached_keep_latest("cbs:boe:stmt", _ttl("BOE", 600), fetch)


def parse_boe_table(html: str) -> list[tuple[str, float]]:
    out = []
    for r in re.findall(r"<tr[\s\S]*?</tr>", html):
        cells = [_clean(c).strip() for c in re.findall(r"<td[^>]*>([\s\S]*?)</td>", r)]
        if len(cells) >= 2:
            d = _parse_day(cells[0])
            if d and re.fullmatch(r"-?\d+(?:\.\d+)?", cells[1]):
                out.append((d.isoformat(), float(cells[1])))
    return sorted(out, reverse=True)


async def boe_table() -> dict | None:
    async def fetch():
        html = await core.http_get("https://www.bankofengland.co.uk/boeapps/database/Bank-Rate.asp",
                                   provider_name="boeweb", timeout=20)
        rows = parse_boe_table(html)
        if not rows:
            raise core.ProviderError("BoE Bank Rate table could not be read")
        return {"source": "BoE Bank Rate history", "kind": "table", "rate": rows[0][1], "effective": rows[0][0],
                "prev_rate": rows[1][1] if len(rows) > 1 else None,
                "url": "https://www.bankofengland.co.uk/boeapps/database/Bank-Rate.asp"}
    e = await core.cached("cbs:boe:table", _ttl("BOE", 900), fetch, persist=True)
    if e.value is None and e.error:
        raise core.ProviderError(e.error)
    return e.value


# ============================================================== SNB

SNB_RE = re.compile(r"(leaving|lowering|reducing|cutting|raising|increasing|leaves|lowers|raises|cuts)?[^.%]{0,40}"
                    r"SNB policy rate (?:unchanged at|by [\d.]+ percentage points? to|to) (-?\d+(?:\.\d+)?)\s?%", re.I)


def parse_snb_statement(text: str) -> dict | None:
    m = SNB_RE.search(_clean(text))
    if not m:
        return None
    seg = m.group(0).lower()
    action = "hold" if "unchanged" in seg else ("raise" if any(w in seg for w in ("rais", "increas")) else "cut")
    return {"action": action, "rate": _num(m.group(2))}


async def snb_statement() -> dict | None:
    async def fetch():
        lm = last_meeting("SNB")
        if not lm:
            return None
        d = date.fromisoformat(lm[0])
        url = f"https://www.snb.ch/en/publications/communication/press-releases-restricted/pre_{d:%Y%m%d}"
        try:
            html = await core.http_get(url, provider_name="snbweb", timeout=20)
        except core.NotFound:
            return None
        dec = parse_snb_statement(html)
        if not dec:
            return None
        # SNB rate changes apply from the following business day
        return {"source": "SNB press release", "kind": "statement", "rate": dec["rate"], "decision_date": d.isoformat(),
                "effective": d.isoformat(), "action": dec["action"], "url": url}
    return await _cached_keep_latest("cbs:snb:stmt", _ttl("SNB", 900), fetch)


# ============================================================== BoJ

BOJ_RATE_RE = re.compile(r"uncollateralized overnight call rate to remain at around (\d+(?:\.\d+)?) percent", re.I)
BOJ_EFF_RE = re.compile(r"effective from ([A-Z][a-z]+\.? \d{1,2}, \d{4})")


def parse_boj_statement(text: str) -> dict | None:
    t = re.sub(r"\s+", " ", text)
    m = BOJ_RATE_RE.search(t)
    if not m:
        return None
    eff = BOJ_EFF_RE.search(t)
    effd = _parse_day(eff.group(1)) if eff else None
    change = bool(re.search(r"Change in the Guideline for Money Market Operations", t, re.I))
    return {"rate": float(m.group(1)), "effective": effd.isoformat() if effd else None, "change": change}


async def boj_statement() -> dict | None:
    async def fetch():
        lm = last_meeting("BOJ")
        if not lm:
            return None
        d = date.fromisoformat(lm[0])
        from pypdf import PdfReader
        fetched = False
        for suffix in ("a", "b"):
            url = f"https://www.boj.or.jp/en/mopo/mpmdeci/mpr_{d.year}/k{d:%y%m%d}{suffix}.pdf"
            try:
                pdf = await core.http_get(url, provider_name="boj", expect="bytes", timeout=25)
            except core.NotFound:
                if not fetched:
                    return None   # not published yet
                break
            fetched = True
            text = " ".join((p.extract_text() or "") for p in PdfReader(io.BytesIO(pdf)).pages[:3])
            dec = parse_boj_statement(text)
            if dec:
                return {"source": "BoJ statement", "kind": "statement", "rate": dec["rate"],
                        "decision_date": d.isoformat(), "effective": dec["effective"] or d.isoformat(),
                        "action": "change" if dec["change"] else "hold", "url": url}
        raise core.ProviderError("BoJ statement found but the policy rate could not be read")
    return await _cached_keep_latest("cbs:boj:stmt", _ttl("BOJ", 900), fetch)


# ============================================================== PBoC

async def pboc_lpr() -> dict | None:
    async def fetch():
        j = await core.http_get("https://www.chinamoney.com.cn/r/cms/www/chinamoney/data/currency/bk-lpr.json",
                                provider_name="chinamoney", expect="json", timeout=15)
        recs = {r.get("termCode"): r.get("shibor") for r in j.get("records") or []}
        ds = ((j.get("data") or {}).get("showDateCN") or "")[:10]
        if not recs.get("1Y") or not re.fullmatch(r"\d{4}-\d{2}-\d{2}", ds):
            return None
        return {"source": "NIFC / chinamoney LPR fixing", "kind": "statement", "rate": float(recs["1Y"]),
                "rate_5y": float(recs["5Y"]) if recs.get("5Y") else None, "decision_date": ds, "effective": ds,
                "url": "https://www.chinamoney.com.cn/english/bmklpr/"}
    return await _cached_keep_latest("cbs:pboc:lpr", 1800, fetch)


# ============================================================== reconciliation

READERS = {
    "FED": [("FOMC statement", fed_statement), ("NY Fed (EFFR target range)", fed_nyfed)],
    "ECB": [("ECB press release", ecb_statement), ("ECB key interest rates table", ecb_table)],
    "BOE": [("BoE Monetary Policy Summary", boe_statement), ("BoE Bank Rate history", boe_table)],
    "SNB": [("SNB press release", snb_statement)],
    "BOJ": [("BoJ statement", boj_statement)],
    "PBOC": [("NIFC / chinamoney LPR fixing", pboc_lpr)],
}
SERIES_LABEL = {"FED": "FRED (DFEDTARU/DFEDTARL)", "ECB": "ECB Data Portal (FM)", "BOE": "BoE database (IUDBEDR)",
                "SNB": "SNB data portal"}


def _key(o: dict) -> str:
    return o.get("effective") or o.get("decision_date") or o.get("as_of") or ""


def _same(a: float | None, b: float | None) -> bool:
    return a is not None and b is not None and abs(a - b) < 1e-6


def _lpr_last_fixing(today: date | None = None) -> str:
    """Most recent 20th (next business day if weekend) on or before today, after 09:30 Beijing."""
    now = datetime.fromtimestamp(time.time(), ZoneInfo("Asia/Shanghai"))
    d = (today or now.date())
    for back in range(0, 3):
        y, m = (d.year, d.month - back) if d.month - back > 0 else (d.year - 1, d.month - back + 12)
        fix = date(y, m, 20)
        while fix.weekday() >= 5:
            fix += timedelta(days=1)
        if fix < d or (fix == d and (now.hour, now.minute) >= (9, 30)):
            return fix.isoformat()
    return ""


async def verify(code: str, row: dict) -> None:
    """Cross-check `row` (built from the primary feed / reference) against every other official
    source, adopt the most recent official figure, and attach `sources` + `checks`."""
    readers = READERS.get(code, [])
    results = await asyncio.gather(*[_guard(fn(), label) for label, fn in readers])
    obs: list[dict] = []
    sources: list[dict] = []
    for (label, _), r in zip(readers, results):
        if r is None:
            sources.append({"name": label, "status": "no recent release"})
        elif r.get("error"):
            sources.append({"name": label, "status": "unavailable", "detail": r["error"]})
        else:
            obs.append(r)
    today = datetime.fromtimestamp(time.time(), ZoneInfo("Europe/Paris")).date()
    horizon = (today + timedelta(days=45)).isoformat()
    for o in list(obs):
        if _key(o) > horizon or (o.get("decision_date") or "") > (today + timedelta(days=1)).isoformat():
            obs.remove(o)
            sources.append({"name": o["source"], "status": "unavailable", "detail": f"rejected: implausible date {_key(o)}"})
    # sanity: a policy rate outside -2%..25% is a parsing problem, never shown
    for o in list(obs):
        if not (-2 <= o["rate"] <= 25):
            obs.remove(o)
            sources.append({"name": o["source"], "status": "unavailable", "detail": f"rejected: implausible rate {o['rate']}"})
    # the primary feed already in the row
    primary = None
    if row.get("rate") is not None and code in SERIES_LABEL and row.get("data_status", "").startswith("Official"):
        primary = {"source": SERIES_LABEL[code], "kind": "series", "rate": row["rate"], "lower": row.get("lower"),
                   "as_of": row.get("date") or "", "url": None}
        obs.append(primary)
    elif code in SERIES_LABEL:
        sources.append({"name": SERIES_LABEL[code], "status": "unavailable", "detail": row.get("error") or "no data"})
    ref = None
    if row.get("verified") and row.get("rate") is not None:   # BoJ / PBoC manual reference
        ref = {"source": f"Verified reference ({row['verified']})", "kind": "reference", "rate": row["rate"],
               "as_of": (row.get("last_decision") or {}).get("date") or row["verified"]}
        obs.append(ref)

    messages: list[str] = []
    # Decision sources (statements, decision tables, verified references) define the rate; daily
    # series only confirm it. The most recent decision wins (statement > table > reference on ties).
    prio = {"statement": 3, "table": 2, "reference": 1, "series": 0}
    decisions = [o for o in obs if o["kind"] != "series"]
    pool = decisions or obs
    best = max(pool, key=lambda o: (_key(o), prio[o["kind"]]), default=None)

    if best and best is not primary and best is not ref:
        prev_rate = row.get("rate")
        if not _same(best["rate"], prev_rate) or (best.get("lower") is not None and not _same(best["lower"], row.get("lower"))):
            row["rate"] = best["rate"]
            if best.get("lower") is not None:
                row["lower"] = best["lower"]
            row["date"] = _key(best)
            if prev_rate is not None:
                row["last_change"] = {"date": _key(best), "from": prev_rate, "to": best["rate"],
                                      "bp": round((best["rate"] - prev_rate) * 100)}
            ser = [list(x) for x in (row.get("series") or []) if x[0] < _key(best)]
            if ser:
                ser.append([_key(best), best["rate"]])
                row["series"] = ser
        for k in ("mro", "mlf", "rate_5y"):
            if best.get(k) is not None:
                row[k] = best[k]
        row["source"] = best["source"]
    # latest official decision (statement sources only)
    stmts = [o for o in obs if o["kind"] == "statement" and o.get("decision_date")]
    if stmts:
        s = max(stmts, key=lambda o: o["decision_date"])
        act = {"raise": "Raised", "cut": "Cut", "hold": "Held", "change": "Changed"}.get(s.get("action") or "", "")
        lvl = f"{s['lower']:.2f}–{s['rate']:.2f}%" if s.get("lower") is not None else f"{s['rate']:.2f}%"
        outcome = (f"{act} {'at' if act == 'Held' else 'to'} {lvl}" if act else f"{lvl}") + f" ({s['source']})"
        if code == "PBOC":
            outcome = f"1Y LPR {s['rate']:.2f}%" + (f", 5Y LPR {s['rate_5y']:.2f}%" if s.get("rate_5y") else "") + " (monthly fixing)"
        row["last_decision"] = {"date": s["decision_date"], "outcome": outcome, "url": s.get("url")}

    # ---- cross-check: every source that is at least as recent as the adopted figure must agree
    if best:
        for o in obs:
            if o is best:
                continue
            o_key = o.get("as_of") if o["kind"] == "series" else _key(o)
            agrees = _same(o["rate"], row["rate"]) and (o.get("lower") is None or row.get("lower") is None
                                                         or _same(o["lower"], row.get("lower")))
            if agrees:
                status = "agrees"
            elif (o_key or "") >= _key(best) and o["kind"] != "reference":
                status = "disagrees"
                messages.append(f"{o['source']} shows {o['rate']:.2f}% vs {row['rate']:.2f}% from {best['source']}.")
            else:
                status = "not yet updated" if o["kind"] in ("series", "table") else "older"
            sources.append({"name": o["source"], "status": status, "rate": o["rate"], "lower": o.get("lower"),
                            "as_of": o_key, "url": o.get("url")})
        sources.insert(0, {"name": best["source"], "status": "used", "rate": best["rate"], "lower": best.get("lower"),
                           "as_of": _key(best), "url": best.get("url")})

    # ---- watchdog: the last scheduled decision must be confirmed by an official statement
    confirmers = stmts + ([{"decision_date": ref["as_of"]}] if ref else [])
    if code == "PBOC":
        fix = _lpr_last_fixing()
        if fix and not any((o.get("decision_date") or "") >= fix for o in confirmers):
            messages.append(f"LPR fixing of {fix} not yet confirmed by an official source — the rate shown may be outdated.")
    else:
        lm = last_meeting(code, CONFIRM_GRACE_H)
        lm_now = last_meeting(code)
        if lm and not any((o.get("decision_date") or "") >= lm[0] for o in confirmers):
            # a hold leaves decision tables unchanged: it is confirmed when a decision table (which
            # lists any change on decision day, even with a later effective date) was read
            # successfully AND a daily official series has been updated after the meeting day
            tables = [o for o in obs if o["kind"] == "table"]
            series_after = [o for o in obs if o["kind"] == "series" and (o.get("as_of") or "") > lm[0]]
            if not ((tables and series_after) or any((o.get("effective") or "") >= lm[0] for o in tables)):
                messages.append(f"Decision of {lm[0]} not yet confirmed by an official statement — the rate shown may be outdated.")
        if lm_now and (not lm or lm_now[0] != lm[0]) and not any((o.get("decision_date") or "") >= lm_now[0] for o in confirmers):
            row["pending_decision"] = lm_now[0]   # within the first hours after an announcement

    ny = next((o for o in obs if o["source"].startswith("NY Fed")), None)
    if ny and ny.get("effective_rate") is not None:
        row["effective"] = ny["effective_rate"]
        row["effective_date"] = ny.get("as_of")

    ok_sources = [s for s in sources if s["status"] in ("used", "agrees")]
    row["sources"] = sources
    row["checks"] = {"status": "warning" if messages else "verified", "messages": messages,
                     "n_agree": len(ok_sources), "checked_at": time.time()}
    if messages:
        row["data_status"] = "⚠ Check required – see warning"
    else:
        pending = sum(1 for s in sources if s["status"] == "not yet updated")
        tail = f" · {pending} not yet updated" if pending else ""
        row["data_status"] = (f"Verified · {len(ok_sources)} official sources agree{tail}" if len(ok_sources) > 1
                              else (f"{ok_sources[0]['name']}{tail}" if ok_sources[0]["name"].startswith("Verified reference")
                                    else f"Official: {ok_sources[0]['name']}{tail}") if ok_sources else row.get("data_status", ""))
