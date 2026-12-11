"""Central bank monitor: live policy rates (from official APIs where available), verified
reference facts where no free API exists, and the official 2026–2027 meeting calendars."""
from __future__ import annotations

import asyncio
from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

from .. import core
from ..providers import official as O
from . import cbsources, rates

# Official meeting calendars (decision days). Sources checked 1 Dec 2026:
#  Fed  – federalreserve.gov/monetarypolicy/fomccalendars.htm (+ revised 2027 schedule, 12 Nov 2026)
#  ECB  – ecb.europa.eu/press/calendars/mgcgc/html/index.en.html
#  BoE  – bankofengland.co.uk/news/2026/september/mpc-dates-for-2027
#  SNB  – snb.ch "Time schedule" page
#  BoJ  – boj.or.jp/en/mopo/mpmsche_minu/index.htm
CALENDARS = {
    "FED": {"time": ("14:00", "America/New_York"), "dates": [
        "2026-10-28", "2026-12-09", "2027-01-27", "2027-03-17", "2027-04-28", "2027-06-09", "2027-07-28",
        "2027-09-15", "2027-11-17", "2028-01-26"],
        "notes": {"2027-10-27": "Oct 26–27, 2027 meeting is strategy-only (no policy decision)"},
        "sep": {"2026-12-09", "2027-03-17", "2027-06-09", "2027-09-15", "2027-11-17"}},
    "ECB": {"time": ("14:15", "Europe/Berlin"), "dates": [
        "2026-10-29", "2026-12-17", "2027-02-04", "2027-03-18", "2027-04-29", "2027-06-10", "2027-07-22",
        "2027-09-09", "2027-10-28", "2027-12-16"]},
    "BOE": {"time": ("12:00", "Europe/London"), "dates": [
        "2026-11-05", "2026-12-17", "2027-02-04", "2027-03-18", "2027-04-29", "2027-06-17", "2027-07-29",
        "2027-09-16", "2027-11-04", "2027-12-16"]},
    "SNB": {"time": ("09:30", "Europe/Zurich"), "dates": [
        "2026-09-24", "2026-12-10", "2027-03-18", "2027-06-24", "2027-09-23"]},
    "BOJ": {"time": ("12:00", "Asia/Tokyo"), "approx_time": True, "dates": [
        "2026-10-30", "2026-12-18", "2027-01-22", "2027-03-18", "2027-04-28", "2027-06-11", "2027-07-22",
        "2027-09-22", "2027-10-29", "2027-12-17"]},
}

BANKS = {
    "FED": {"name": "Federal Reserve", "short": "Fed", "country": "US", "ccy": "USD",
            "url": "https://www.federalreserve.gov/monetarypolicy.htm", "feed": "fed",
            "target": "2% PCE inflation, maximum employment"},
    "ECB": {"name": "European Central Bank", "short": "ECB", "country": "EU", "ccy": "EUR",
            "url": "https://www.ecb.europa.eu/mopo/html/index.en.html", "feed": "ecb",
            "target": "2% HICP inflation over the medium term"},
    "BOE": {"name": "Bank of England", "short": "BoE", "country": "GB", "ccy": "GBP",
            "url": "https://www.bankofengland.co.uk/monetary-policy", "feed": "boe",
            "target": "2% CPI inflation"},
    "SNB": {"name": "Swiss National Bank", "short": "SNB", "country": "CH", "ccy": "CHF",
            "url": "https://www.snb.ch/en/the-snb/mandates-goals/monetary-policy", "feed": "snb",
            "target": "CPI inflation 0–2%"},
    "BOJ": {"name": "Bank of Japan", "short": "BoJ", "country": "JP", "ccy": "JPY",
            "url": "https://www.boj.or.jp/en/mopo/index.htm", "feed": "boj",
            "target": "2% CPI inflation"},
    "PBOC": {"name": "People's Bank of China", "short": "PBoC", "country": "CN", "ccy": "CNY",
             "url": "http://www.pbc.gov.cn/en/3688006/index.html", "feed": None,
             "target": "Price stability, growth support"},
}

# Facts verified from official/primary reporting where no free machine-readable source exists.
REFERENCE = {
    "BOJ": {"rate": 1.25, "label": "Uncollateralized overnight call rate target (around)",
            "last_change": {"date": "2026-09-18", "from": 1.00, "to": 1.25, "bp": 25},
            "last_decision": {"date": "2026-10-30", "outcome": "Hold at 1.25% (8–1 vote)"},
            "verified": "2026-12-11",
            "source": "Bank of Japan statements of 18 Sep 2026 and 30 Oct 2026 (boj.or.jp)"},
    "PBOC": {"rate": 3.00, "label": "1-year Loan Prime Rate (LPR)", "rate_5y": 3.50,
             "last_change": {"date": "2025-05-20", "from": 3.10, "to": 3.00, "bp": -10},
             "last_decision": {"date": "2026-11-20", "outcome": "1Y LPR 3.00%, 5Y LPR 3.50% unchanged"},
             "verified": "2026-12-11",
             "source": "PBoC / National Interbank Funding Center LPR announcements (monthly fixing on the 20th)"},
}


def _lpr_dates(n: int = 6) -> list[str]:
    out = []
    d = date.today().replace(day=1)
    while len(out) < n:
        fix = d.replace(day=20)
        while fix.weekday() >= 5:
            fix += timedelta(days=1)
        if fix >= date.today():
            out.append(fix.isoformat())
        d = (d + timedelta(days=32)).replace(day=1)
    return out


def upcoming(days: int = 400) -> list[dict]:
    today = date.today()
    out = []
    for cb, cal in CALENDARS.items():
        t, tz = cal["time"]
        for ds in cal["dates"]:
            d = date.fromisoformat(ds)
            if today <= d <= today + timedelta(days=days):
                hh, mm = map(int, t.split(":"))
                dt = datetime(d.year, d.month, d.day, hh, mm, tzinfo=ZoneInfo(tz))
                out.append({"bank": cb, "name": BANKS[cb]["name"], "short": BANKS[cb]["short"],
                            "date": ds, "ts": int(dt.timestamp()), "approx_time": cal.get("approx_time", False),
                            "sep": ds in cal.get("sep", set()), "country": BANKS[cb]["country"],
                            "currency": BANKS[cb]["ccy"]})
    for ds in _lpr_dates(4):
        d = date.fromisoformat(ds)
        dt = datetime(d.year, d.month, d.day, 9, 0, tzinfo=ZoneInfo("Asia/Shanghai"))
        out.append({"bank": "PBOC", "name": "PBoC Loan Prime Rate fixing", "short": "PBoC", "date": ds,
                    "ts": int(dt.timestamp()), "approx_time": True, "country": "CN", "currency": "CNY",
                    "note": "Monthly LPR fixing (20th, next business day if a holiday)"})
    return sorted(out, key=lambda x: x["ts"])


async def overview() -> dict:
    pr = await rates.policy_rates()
    live = (pr.get("data") or {}).get("rates", {})
    errors = (pr.get("data") or {}).get("errors", {})
    meetings = upcoming()
    out = []
    for code, meta in BANKS.items():
        row = {"code": code, **meta}
        if code in live:
            row.update({k: v for k, v in live[code].items() if k != "series"})
            row["series"] = live[code].get("series", [])
            row["data_status"] = "Official data feed"
        if code in REFERENCE:
            ref = REFERENCE[code]
            if code not in live or code == "BOJ":
                # BoJ via FRED is monthly and lags; the verified reference is more current.
                if code in live:
                    row["market_rate"] = {"rate": live[code]["rate"], "date": live[code]["date"], "label": live[code]["label"]}
                row.update({k: v for k, v in ref.items()})
                row["data_status"] = f"Verified reference (as of {ref['verified']}) – no free real-time API"
        row["error"] = errors.get(code)
        row["next_meeting"] = next((m for m in meetings if m["bank"] == code), None)
        out.append(row)
    # cross-check every bank against its other official sources (in parallel, each source time-boxed)
    await asyncio.gather(*[cbsources.verify(r["code"], r) for r in out])
    return {"banks": out, "meetings": meetings, "fetched_at": pr.get("fetched_at"), "stale": pr.get("stale")}

