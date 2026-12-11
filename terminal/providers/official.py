"""Official / institutional public data sources (no API key required):
ECB Data Portal, Deutsche Bundesbank, Bank of England IADB, US Treasury, Eurostat, ONS,
Swiss National Bank, Cboe, STOXX. All are end-of-day or release-based."""
from __future__ import annotations

import csv
import io
import json
from datetime import date, datetime, timedelta

from .. import core

core.provider("ecb", "ECB Data Portal", "https://data.ecb.europa.eu")
core.provider("bundesbank", "Deutsche Bundesbank statistics API", "https://www.bundesbank.de/en/statistics")
core.provider("boe", "Bank of England Statistical Database (IADB)", "https://www.bankofengland.co.uk/boeapps/database/")
core.provider("treasury", "U.S. Department of the Treasury", "https://home.treasury.gov/policy-issues/financing-the-government/interest-rate-statistics")
core.provider("eurostat", "Eurostat dissemination API", "https://ec.europa.eu/eurostat")
core.provider("ons", "UK Office for National Statistics", "https://www.ons.gov.uk")
core.provider("snb", "Swiss National Bank data portal", "https://data.snb.ch")
core.provider("cboe", "Cboe Global Markets (public statistics)", "https://www.cboe.com/us/options/market_statistics/daily/")
core.provider("stoxx", "STOXX Ltd. (index history files)", "https://www.stoxx.com")

Series = list[tuple[str, float]]


# ------------------------------------------------------------------------ ECB

async def ecb(flow: str, key: str, start: str | None = None, last_n: int | None = None) -> dict[str, Series]:
    """ECB SDMX REST → {series_key: [(period, value)]}. key may contain '+' for multiple series."""
    params = {"format": "csvdata"}
    if start:
        params["startPeriod"] = start
    if last_n:
        params["lastNObservations"] = str(last_n)
    text = await core.http_get(f"https://data-api.ecb.europa.eu/service/data/{flow}/{key}",
                               provider_name="ecb", params=params, timeout=40)
    out: dict[str, Series] = {}
    rdr = csv.DictReader(io.StringIO(text))
    for row in rdr:
        v = row.get("OBS_VALUE")
        if v in (None, "", "NaN"):
            continue
        try:
            out.setdefault(row["KEY"], []).append((row["TIME_PERIOD"], float(v)))
        except (ValueError, KeyError):
            continue
    for k in out:
        out[k].sort()
    return out


# ------------------------------------------------------------------------ Bundesbank

BBK_KEY = "D.I.ZAR.ZI.EUR.S1311.B.A604.R{m}XX.R.A.A._Z._Z.A"
BBK_MATURITIES = [1, 2, 3, 5, 7, 10, 15, 20, 30]


async def bundesbank_curve(start: str | None = None, maturities: list[int] | None = None) -> dict[int, Series]:
    """German federal securities yields (term-structure, annual coupon), daily, by maturity (years)."""
    mats = maturities or BBK_MATURITIES
    key = "D.I.ZAR.ZI.EUR.S1311.B.A604." + "+".join(f"R{m:02d}XX" for m in mats) + ".R.A.A._Z._Z.A"
    params = {"format": "csv", "lang": "en"}
    if start:
        params["startPeriod"] = start
    text = await core.http_get(f"https://api.statistiken.bundesbank.de/rest/data/BBSIS/{key}",
                               provider_name="bundesbank", params=params, timeout=40)
    text = text.lstrip("﻿")
    rows = list(csv.reader(io.StringIO(text)))
    if not rows:
        return {}
    header = rows[0]
    col_mat: dict[int, int] = {}
    for i, h in enumerate(header):
        if h.endswith("_FLAGS") or "BBSIS" not in h:
            continue
        for m in mats:
            if f".R{m:02d}XX." in h:
                col_mat[i] = m
    out: dict[int, Series] = {m: [] for m in col_mat.values()}
    for r in rows[1:]:
        if not r or len(r[0]) != 10 or r[0][4] != "-":
            continue
        for i, m in col_mat.items():
            if i < len(r) and r[i] not in ("", "."):
                try:
                    out[m].append((r[0], float(r[i])))
                except ValueError:
                    pass
    return out


# ------------------------------------------------------------------------ Bank of England

async def boe(series: list[str], start: date) -> dict[str, Series]:
    params = {"csv.x": "yes", "Datefrom": start.strftime("%d/%b/%Y"), "Dateto": "now",
              "SeriesCodes": ",".join(series), "CSVF": "TN", "UsingCodes": "Y", "VPD": "Y", "VFD": "N"}
    text = await core.http_get("https://www.bankofengland.co.uk/boeapps/database/_iadb-fromshowcolumns.asp",
                               provider_name="boe", params=params, timeout=40)
    if text.lstrip().startswith("<"):
        raise core.ProviderError("Bank of England returned HTML instead of CSV")
    rdr = csv.reader(io.StringIO(text))
    header = next(rdr, [])
    out: dict[str, Series] = {h: [] for h in header[1:]}
    for r in rdr:
        if not r:
            continue
        try:
            d = datetime.strptime(r[0].strip(), "%d %b %Y").date().isoformat()
        except ValueError:
            continue
        for i, sid in enumerate(header[1:], start=1):
            if i < len(r) and r[i].strip():
                try:
                    out[sid].append((d, float(r[i])))
                except ValueError:
                    pass
    return out


# ------------------------------------------------------------------------ US Treasury

UST_COLS = [("1 Mo", 1 / 12), ("1.5 Month", 1.5 / 12), ("2 Mo", 2 / 12), ("3 Mo", 0.25), ("4 Mo", 4 / 12),
            ("6 Mo", 0.5), ("1 Yr", 1), ("2 Yr", 2), ("3 Yr", 3), ("5 Yr", 5), ("7 Yr", 7), ("10 Yr", 10),
            ("20 Yr", 20), ("30 Yr", 30)]


async def treasury_par_curve(year: int) -> list[dict]:
    """Daily Treasury par yield curve rates for a year → [{date, tenors:{years: yield}}] (newest first)."""
    url = (f"https://home.treasury.gov/resource-center/data-chart-center/interest-rates/"
           f"daily-treasury-rates.csv/{year}/all")
    text = await core.http_get(url, provider_name="treasury", timeout=40,
                               params={"type": "daily_treasury_yield_curve",
                                       "field_tdr_date_value": str(year), "page": "", "_format": "csv"})
    rdr = csv.DictReader(io.StringIO(text))
    out = []
    for row in rdr:
        try:
            d = datetime.strptime(row["Date"], "%m/%d/%Y").date().isoformat()
        except (KeyError, ValueError):
            continue
        ten = {}
        for col, yrs in UST_COLS:
            v = (row.get(col) or "").strip()
            if v:
                try:
                    ten[yrs] = float(v)
                except ValueError:
                    pass
        out.append({"date": d, "tenors": ten})
    out.sort(key=lambda x: x["date"], reverse=True)
    return out


# ------------------------------------------------------------------------ Eurostat

async def eurostat(dataset: str, params: dict, since: str | None = None) -> Series:
    """Eurostat JSON-stat 2.0 for a single series (all non-time dims fixed by params)."""
    p = dict(params)
    if since:
        p["sinceTimePeriod"] = since
    j = await core.http_get(f"https://ec.europa.eu/eurostat/api/dissemination/statistics/1.0/data/{dataset}",
                            provider_name="eurostat", params=p, expect="json", timeout=40)
    tdim = j["dimension"]["time"]["category"]
    idx = tdim["index"]            # period -> position
    values = j.get("value", {})
    # with all other dims size 1, the flat index equals the time index
    sizes = j.get("size", [])
    if sizes and any(s != 1 for s in sizes[:-1]):
        raise core.ProviderError(f"Eurostat {dataset}: query not narrowed to one series")
    out = []
    for period, pos in idx.items():
        v = values.get(str(pos))
        if v is not None:
            out.append((_norm_period(period), float(v)))
    out.sort()
    return out


def _norm_period(p: str) -> str:
    # 2026-Q3 -> 2026-07-01 ; 2026-10 -> 2026-10-01 ; 2026M10 -> 2026-10-01
    p = p.strip()
    if "-Q" in p or "Q" in p[4:6]:
        y, q = p.replace("-", "").split("Q")
        return f"{y}-{(int(q) - 1) * 3 + 1:02d}-01"
    if len(p) == 7 and p[4] in "-M":
        return f"{p[:4]}-{p[5:7]}-01"
    if len(p) == 4:
        return f"{p}-01-01"
    return p


# ------------------------------------------------------------------------ ONS

ONS_PATHS = {
    "D7G7": "economy/inflationandpriceindices/timeseries/d7g7/mm23",      # CPI annual rate
    "DKO8": "economy/inflationandpriceindices/timeseries/dko8/mm23",      # CPI ex energy, food, alcohol & tobacco
    "MGSX": "employmentandlabourmarket/peoplenotinwork/unemployment/timeseries/mgsx/lms",  # unemployment rate
    "IHYQ": "economy/grossdomesticproductgdp/timeseries/ihyq/qna",        # GDP q/q
    "IHYR": "economy/grossdomesticproductgdp/timeseries/ihyr/qna",        # GDP y/y
}
# Some ONS series live in several datasets (e.g. GDP first estimate = PN2, quarterly accounts = QNA).
# We query all candidates and keep the most recently released one.
ONS_ALT = {
    "IHYQ": ["economy/grossdomesticproductgdp/timeseries/ihyq/pn2", "economy/grossdomesticproductgdp/timeseries/ihyq/qna"],
    "IHYR": ["economy/grossdomesticproductgdp/timeseries/ihyr/pn2", "economy/grossdomesticproductgdp/timeseries/ihyr/qna"],
}
_MONTHS = {m: i for i, m in enumerate(["JAN", "FEB", "MAR", "APR", "MAY", "JUN", "JUL", "AUG", "SEP", "OCT", "NOV", "DEC"], 1)}


async def ons(code: str) -> tuple[Series, str | None]:
    paths = ONS_ALT.get(code, [ONS_PATHS[code]])
    best = None
    for p in paths:
        try:
            j = await core.http_get(f"https://www.ons.gov.uk/{p}/data", provider_name="ons", expect="json", timeout=40)
        except core.ProviderError:
            continue
        rd = (j.get("description") or {}).get("releaseDate") or ""
        if best is None or rd > best[0]:
            best = (rd, j)
    if best is None:
        raise core.ProviderError(f"ONS series {code} unavailable")
    j = best[1]
    pts: Series = []
    if j.get("months"):
        for m in j["months"]:
            try:
                mo = _MONTHS[m["month"].strip().upper()[:3]]
                pts.append((f"{int(m['year'])}-{mo:02d}-01", float(m["value"])))
            except (KeyError, ValueError):
                pass
    elif j.get("quarters"):
        for q in j["quarters"]:
            try:
                qn = int(q["quarter"].strip().upper().replace("Q", ""))
                pts.append((f"{int(q['year'])}-{(qn - 1) * 3 + 1:02d}-01", float(q["value"])))
            except (KeyError, ValueError):
                pass
    pts.sort()
    release = (j.get("description") or {}).get("releaseDate")
    return pts, release


# ------------------------------------------------------------------------ SNB

async def snb_cube(cube: str) -> list[dict]:
    j = await core.http_get(f"https://data.snb.ch/api/cube/{cube}/data/json/en", provider_name="snb",
                            expect="json", timeout=40)
    return j.get("timeseries", [])


async def snb_policy_rate() -> Series:
    ts = await snb_cube("snbgwdzid")
    for t in ts:
        hdr = " ".join(h.get("dimItem", "") for h in t.get("header", []))
        if "policy rate" in hdr.lower():
            return [(v["date"], float(v["value"])) for v in t.get("values", []) if v.get("value") is not None]
    raise core.ProviderError("SNB policy rate series not found")


async def snb_cpi_yoy() -> Series:
    ts = await snb_cube("plkopr")
    if not ts:
        raise core.ProviderError("SNB CPI cube empty")
    vals = [(v["date"], float(v["value"])) for v in ts[0].get("values", []) if v.get("value") is not None]
    by = dict(vals)
    out = []
    for d, v in vals:
        y, m = d.split("-")
        prev = by.get(f"{int(y) - 1}-{m}")
        if prev:
            out.append((f"{d}-01", (v / prev - 1) * 100))
    return out


# ------------------------------------------------------------------------ Cboe put/call

async def cboe_put_call(days_back: int = 6) -> dict:
    """Latest Cboe daily put/call ratios (end of day)."""
    d = date.today()
    for _ in range(days_back):
        if d.weekday() < 5:
            try:
                text = await core.http_get(
                    f"https://cdn.cboe.com/data/us/options/market_statistics/daily/{d.isoformat()}_daily_options",
                    provider_name="cboe", retries=0, not_found_codes=(403, 404))
                j = json.loads(text)
                ratios = {r["name"]: float(r["value"]) for r in j.get("ratios", []) if r.get("value") not in (None, "")}
                if ratios:
                    return {"date": d.isoformat(), "ratios": ratios}
            except (core.ProviderError, ValueError):
                pass
        d -= timedelta(days=1)
    raise core.ProviderError("No Cboe daily statistics found for recent days")


async def cboe_index_history(name: str) -> Series:
    """Cboe index daily history CSV (e.g. VIX, VIX9D, VIX3M, VVIX, SKEW)."""
    text = await core.http_get(f"https://cdn.cboe.com/api/global/us_indices/daily_prices/{name}_History.csv",
                               provider_name="cboe", timeout=40)
    rdr = csv.reader(io.StringIO(text))
    header = next(rdr, [])
    ci = len(header) - 1
    for i, h in enumerate(header):
        if h.strip().upper() in ("CLOSE", name.upper()):
            ci = i
    out = []
    for r in rdr:
        try:
            d = datetime.strptime(r[0], "%m/%d/%Y").date().isoformat()
            out.append((d, float(r[ci])))
        except (ValueError, IndexError):
            pass
    return out


# ------------------------------------------------------------------------ STOXX (VSTOXX)

async def stoxx_history(symbol: str = "v2tx") -> Series:
    text = await core.http_get(f"https://www.stoxx.com/document/Indices/Current/HistoricalData/h_{symbol}.txt",
                               provider_name="stoxx", timeout=40)
    out = []
    for line in text.splitlines()[1:]:
        parts = line.strip().split(";")
        if len(parts) >= 3:
            try:
                d = datetime.strptime(parts[0], "%d.%m.%Y").date().isoformat()
                out.append((d, float(parts[2])))
            except ValueError:
                pass
    return out


# ------------------------------------------------------------------------ OECD (SDMX REST)
core.provider("oecd", "OECD Data Explorer API (SDMX)", "https://data-explorer.oecd.org")

OECD_KEI = "OECD.SDD.STES,DSD_KEI@DF_KEI,4.0"
OECD_QNA = "OECD.SDD.NAD,DSD_NAMAIN1@DF_QNA_EXPENDITURE_GROWTH_OECD,1.1"


async def oecd(flow: str, key: str, start: str) -> dict[str, Series]:
    """OECD SDMX csvfile → {dimension-key (without dataflow): [(date, value)]}."""
    text = await core.http_get(f"https://sdmx.oecd.org/public/rest/data/{flow}/{key}", provider_name="oecd",
                               params={"startPeriod": start, "format": "csvfile"}, timeout=45, retries=1)
    rdr = csv.reader(io.StringIO(text))
    header = next(rdr, [])
    if "TIME_PERIOD" not in header:
        raise core.ProviderError("OECD: unexpected response")
    ti, vi = header.index("TIME_PERIOD"), header.index("OBS_VALUE")
    dims = header[1:ti]
    out: dict[str, Series] = {}
    for r in rdr:
        if len(r) <= vi or not r[vi]:
            continue
        k = ".".join(r[1:1 + len(dims)])
        try:
            out.setdefault(k, []).append((_norm_period(r[ti]), float(r[vi])))
        except ValueError:
            pass
    for k in out:
        out[k].sort()
    return out


# ------------------------------------------------------------------------ Federal Reserve FOMC statements
# FRED's DFEDTARU/DFEDTARL are only updated the next business day(s) after a decision, so the
# official FOMC statement (published 2:00 pm ET on decision day) is read directly to show a
# decision the same day. Nothing is inferred: the range is parsed verbatim from the statement.

core.provider("fomc", "Federal Reserve Board – FOMC statements", "https://www.federalreserve.gov/monetarypolicy.htm")

FOMC_FEED = "https://www.federalreserve.gov/feeds/press_monetary.xml"


def _frac(tok: str) -> float:
    """'4' → 4, '4-1/4' → 4.25, '3-3/4' → 3.75, '1/4' → 0.25, '4.25' → 4.25."""
    tok = tok.strip().replace("‑", "-").replace("–", "-")
    whole, frac = tok, None
    if "/" in tok:
        if "-" in tok:
            whole, frac = tok.split("-", 1)
        elif " " in tok:
            whole, frac = tok.split(" ", 1)
        else:
            whole, frac = "0", tok
    val = float(whole)
    if frac:
        n, d = frac.split("/")
        val += float(n) / float(d)
    return round(val, 4)


_FOMC_RE = None


def parse_fomc_statement(text: str) -> dict | None:
    """Extract the decision from an FOMC statement's text."""
    import re
    global _FOMC_RE
    if _FOMC_RE is None:
        num = r"(\d+(?:\.\d+)?(?:[-‑ ]\d/\d)?|\d/\d)"
        _FOMC_RE = re.compile(
            r"decided to (raise|lower|reduce|maintain|keep)\s+the target range for the federal funds rate"
            r"(?:\s+by\s+[\d/\-\s]+percentage points?)?\s+(?:to|at)\s+" + num + r"\s+to\s+" + num + r"\s+percent",
            re.I)
    clean = re.sub(r"<[^>]+>", " ", text)
    clean = re.sub(r"&nbsp;|&#160;", " ", clean)
    clean = re.sub(r"\s+", " ", clean)
    m = _FOMC_RE.search(clean)
    if not m:
        return None
    verb = m.group(1).lower()
    action = {"raise": "raise", "lower": "cut", "reduce": "cut"}.get(verb, "hold")
    lo, up = _frac(m.group(2)), _frac(m.group(3))
    if not (0 <= lo < up <= 25):
        return None
    return {"action": action, "lower": lo, "upper": up}


async def fomc_latest() -> dict | None:
    """Latest FOMC statement: {date (decision day, ET), effective, action, lower, upper, url}."""
    import re
    from email.utils import parsedate_to_datetime
    from zoneinfo import ZoneInfo
    xml = await core.http_get(FOMC_FEED, provider_name="fomc", timeout=20)
    for item in re.findall(r"<item>(.*?)</item>", xml, re.S):
        title = re.search(r"<title>(.*?)</title>", item, re.S)
        if not title or "FOMC statement" not in title.group(1):
            continue
        link = re.search(r"<link>\s*(?:<!\[CDATA\[)?\s*(\S+?)\s*(?:\]\]>)?\s*</link>", item, re.S)
        pub = re.search(r"<pubDate>\s*(?:<!\[CDATA\[)?(.*?)(?:\]\]>)?\s*</pubDate>", item, re.S)
        if not link or not pub:
            continue
        url = link.group(1)
        if not url.startswith("https://www.federalreserve.gov/"):
            continue
        d = parsedate_to_datetime(pub.group(1).strip()).astimezone(ZoneInfo("America/New_York")).date()
        html = await core.http_get(url, provider_name="fomc", timeout=20)
        dec = parse_fomc_statement(html)
        if not dec:
            raise core.ProviderError("FOMC statement found but the target range could not be read")
        # FOMC rate changes take effect the day after the decision (Implementation Note).
        eff = d + timedelta(days=1) if dec["action"] != "hold" else d
        return {"date": d.isoformat(), "effective": eff.isoformat(), "url": url, **dec}
    return None
