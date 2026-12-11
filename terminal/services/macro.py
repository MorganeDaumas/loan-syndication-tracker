"""Macroeconomic indicators catalogue + fetch/transform logic.

Every indicator declares its official source. Where a widely-followed indicator is proprietary
(ISM, S&P Global/HCOB PMIs, Conference Board confidence) and has no free licensed feed, the
catalogue says so explicitly and – when useful – shows a clearly labelled free proxy instead."""
from __future__ import annotations

import asyncio
import logging
from datetime import date

from .. import core
from ..providers import fred, official as O

log = logging.getLogger("mt.macro")

# transform: level | yoy (12 periods for monthly, 4 for quarterly) | mom (pct) | qoq (pct) | diff (abs change)
# scale: multiply final values (e.g. 0.001 to show thousands)
M = []


def ind(id, country, name, source, series, *, freq, unit, transform="level", scale=1.0, decimals=1,
        category="", note="", proxy_for=None, ff=None, alfred=False, src_url="", higher_is=None):
    M.append(dict(id=id, country=country, name=name, source=source, series=series, freq=freq, unit=unit,
                  transform=transform, scale=scale, decimals=decimals, category=category, note=note,
                  proxy_for=proxy_for, ff=ff, alfred=alfred, src_url=src_url, higher_is=higher_is))


# ----------------------------------------------------------------------------- United States (FRED)
F = "https://fred.stlouisfed.org/series/"
ind("US_GDP", "US", "Real GDP growth (q/q, SAAR)", "fred", "A191RL1Q225SBEA", freq="Quarterly", unit="%",
    category="Growth", ff=["Advance GDP q/q", "Prelim GDP q/q", "Final GDP q/q"], alfred=True, src_url=F + "A191RL1Q225SBEA")
ind("US_CPI", "US", "CPI inflation (y/y)", "fred", "CPIAUCSL", freq="Monthly", unit="%", transform="yoy",
    category="Inflation", ff=["CPI y/y"], alfred=True, src_url=F + "CPIAUCSL")
ind("US_CPI_MOM", "US", "CPI (m/m, SA)", "fred", "CPIAUCSL", freq="Monthly", unit="%", transform="mom",
    decimals=2, category="Inflation", ff=["CPI m/m"], alfred=True, src_url=F + "CPIAUCSL")
ind("US_CORE_CPI", "US", "Core CPI (y/y)", "fred", "CPILFESL", freq="Monthly", unit="%", transform="yoy",
    category="Inflation", ff=["Core CPI y/y"], alfred=True, src_url=F + "CPILFESL")
ind("US_CORE_CPI_MOM", "US", "Core CPI (m/m, SA)", "fred", "CPILFESL", freq="Monthly", unit="%", transform="mom",
    decimals=2, category="Inflation", ff=["Core CPI m/m"], alfred=True, src_url=F + "CPILFESL")
ind("US_PCE", "US", "PCE price index (y/y)", "fred", "PCEPI", freq="Monthly", unit="%", transform="yoy",
    category="Inflation", ff=["PCE Price Index y/y"], alfred=True, src_url=F + "PCEPI")
ind("US_CORE_PCE", "US", "Core PCE price index (y/y)", "fred", "PCEPILFE", freq="Monthly", unit="%", transform="yoy",
    category="Inflation", ff=["Core PCE Price Index y/y"], alfred=True, src_url=F + "PCEPILFE")
ind("US_UNRATE", "US", "Unemployment rate", "fred", "UNRATE", freq="Monthly", unit="%", category="Labour",
    ff=["Unemployment Rate"], alfred=True, src_url=F + "UNRATE", higher_is="bad")
ind("US_NFP", "US", "Nonfarm payrolls (m/m change)", "fred", "PAYEMS", freq="Monthly", unit="k", transform="diff",
    decimals=0, category="Labour", ff=["Non-Farm Employment Change"], alfred=True, src_url=F + "PAYEMS")
ind("US_CLAIMS", "US", "Initial jobless claims", "fred", "ICSA", freq="Weekly", unit="k", scale=0.001, decimals=0,
    category="Labour", ff=["Unemployment Claims"], alfred=True, src_url=F + "ICSA", higher_is="bad")
ind("US_RETAIL", "US", "Retail sales (m/m)", "fred", "RSAFS", freq="Monthly", unit="%", transform="mom",
    category="Activity", ff=["Retail Sales m/m"], alfred=True, src_url=F + "RSAFS")
ind("US_INDPRO", "US", "Industrial production (y/y)", "fred", "INDPRO", freq="Monthly", unit="%", transform="yoy",
    category="Activity", alfred=True, src_url=F + "INDPRO")
ind("US_HOUST", "US", "Housing starts (SAAR)", "fred", "HOUST", freq="Monthly", unit="k", decimals=0,
    category="Housing", ff=["Housing Starts"], alfred=True, src_url=F + "HOUST")
ind("US_UMICH", "US", "Consumer sentiment (University of Michigan)", "fred", "UMCSENT", freq="Monthly",
    unit="index", category="Sentiment", ff=["Prelim UoM Consumer Sentiment", "Revised UoM Consumer Sentiment"],
    note="The Conference Board Consumer Confidence index is proprietary (not on free feeds); the University "
         "of Michigan index is shown instead.", src_url=F + "UMCSENT")
ind("US_ISM_MFG_PROXY", "US", "Philadelphia Fed manufacturing activity (ISM proxy)", "fred", "GACDFSA066MSFRBPHI",
    freq="Monthly", unit="diffusion", category="Surveys", proxy_for="ISM Manufacturing PMI",
    ff=["ISM Manufacturing PMI"],
    note="ISM PMIs are proprietary (ISM Report On Business). The Philadelphia Fed survey is a free, "
         "official regional proxy. ISM headline/consensus is shown from the calendar feed when available.",
    src_url=F + "GACDFSA066MSFRBPHI")
ind("US_ISM_SVC", "US", "ISM Services PMI", "unavailable", None, freq="Monthly", unit="index", category="Surveys",
    ff=["ISM Services PMI"],
    note="ISM PMIs are proprietary (ISM Report On Business) and not available from a free licensed feed. "
         "Previous value and consensus are shown from the economic calendar in the week of the release.")
ind("US_FEDFUNDS", "US", "Effective federal funds rate", "fred", "DFF", freq="Daily", unit="%", decimals=2,
    category="Policy", ff=["Federal Funds Rate"], src_url=F + "DFF")

# ----------------------------------------------------------------------------- Euro area
ES = "https://ec.europa.eu/eurostat/databrowser/view/"
ind("EZ_GDP", "EU", "Real GDP growth (q/q, SA)", "eurostat",
    ("namq_10_gdp", {"geo": "EA21", "unit": "CLV_PCH_PRE", "s_adj": "SCA", "na_item": "B1GQ"}),
    freq="Quarterly", unit="%", category="Growth", ff=["Prelim Flash GDP q/q", "Flash GDP q/q", "Revised GDP q/q"],
    src_url=ES + "namq_10_gdp")
ind("EZ_HICP", "EU", "HICP inflation (y/y)", "eurostat",
    ("prc_hicp_minr", {"geo": "EA", "coicop18": "TOTAL", "unit": "RCH_A"}), freq="Monthly", unit="%",
    category="Inflation", ff=["CPI Flash Estimate y/y", "Final CPI y/y"], src_url=ES + "prc_hicp_minr",
    note="Eurostat HICP (ECOICOP ver.2 methodology since February 2026). Flash estimates appear first.")
ind("EZ_CORE_HICP", "EU", "Core HICP (ex energy & food, y/y)", "eurostat",
    ("prc_hicp_minr", {"geo": "EA", "coicop18": "TOT_X_NRG_FOOD", "unit": "RCH_A"}), freq="Monthly", unit="%",
    category="Inflation", ff=["Core CPI Flash Estimate y/y", "Final Core CPI y/y"], src_url=ES + "prc_hicp_minr")
ind("EZ_UNEMP", "EU", "Unemployment rate", "eurostat",
    ("une_rt_m", {"geo": "EA21", "s_adj": "SA", "age": "TOTAL", "sex": "T", "unit": "PC_ACT"}),
    freq="Monthly", unit="%", category="Labour", ff=["Unemployment Rate"], src_url=ES + "une_rt_m", higher_is="bad")
ind("EZ_ESI", "EU", "Economic Sentiment Indicator (PMI proxy)", "eurostat",
    ("ei_bssi_m_r2", {"geo": "EA21", "indic": "BS-ESI-I", "s_adj": "SA"}), freq="Monthly", unit="index",
    category="Surveys", proxy_for="HCOB/S&P Global Eurozone PMIs",
    ff=["Flash Manufacturing PMI", "Final Manufacturing PMI", "Flash Services PMI", "Final Services PMI"],
    note="HCOB / S&P Global PMIs are proprietary. The European Commission's Economic Sentiment Indicator "
         "(official, free) is the closest survey-based proxy.", src_url=ES + "ei_bssi_m_r2")
ind("EZ_INDCONF", "EU", "Industrial confidence (EC survey, PMI Manufacturing proxy)", "eurostat",
    ("ei_bssi_m_r2", {"geo": "EA21", "indic": "BS-ICI-BAL", "s_adj": "SA"}), freq="Monthly", unit="balance",
    category="Surveys", proxy_for="Eurozone Manufacturing PMI", src_url=ES + "ei_bssi_m_r2")
ind("EZ_SVCCONF", "EU", "Services confidence (EC survey, PMI Services proxy)", "eurostat",
    ("ei_bssi_m_r2", {"geo": "EA21", "indic": "BS-SCI-BAL", "s_adj": "SA"}), freq="Monthly", unit="balance",
    category="Surveys", proxy_for="Eurozone Services PMI", src_url=ES + "ei_bssi_m_r2")
ind("EZ_CONS", "EU", "Consumer confidence (EC survey)", "eurostat",
    ("ei_bssi_m_r2", {"geo": "EA21", "indic": "BS-CSMCI-BAL", "s_adj": "SA"}), freq="Monthly", unit="balance",
    category="Sentiment", ff=["Consumer Confidence"], src_url=ES + "ei_bssi_m_r2")
ind("EZ_DFR", "EU", "ECB deposit facility rate", "ecb", ("FM", "D.U2.EUR.4F.KR.DFR.LEV"), freq="Daily",
    unit="%", decimals=2, category="Policy", ff=["Main Refinancing Rate", "Monetary Policy Statement"],
    src_url="https://data.ecb.europa.eu/data/datasets/FM")

# ----------------------------------------------------------------------------- United Kingdom
ONS = "https://www.ons.gov.uk/"
ind("UK_GDP", "GB", "GDP growth (q/q)", "ons", "IHYQ", freq="Quarterly", unit="%", category="Growth",
    ff=["Prelim GDP q/q", "Final GDP q/q", "GDP q/q"], src_url=ONS + O.ONS_PATHS["IHYQ"])
ind("UK_CPI", "GB", "CPI inflation (y/y)", "ons", "D7G7", freq="Monthly", unit="%", category="Inflation",
    ff=["CPI y/y"], src_url=ONS + O.ONS_PATHS["D7G7"])
ind("UK_CORE_CPI", "GB", "Core CPI (ex energy, food, alcohol & tobacco, y/y)", "ons", "DKO8", freq="Monthly",
    unit="%", category="Inflation", ff=["Core CPI y/y"], src_url=ONS + O.ONS_PATHS["DKO8"])
ind("UK_UNEMP", "GB", "Unemployment rate (ILO, 3m)", "ons", "MGSX", freq="Monthly", unit="%", category="Labour",
    ff=["Unemployment Rate"], src_url=ONS + O.ONS_PATHS["MGSX"], higher_is="bad")
ind("UK_BANKRATE", "GB", "Bank of England Bank Rate", "boe", "IUDBEDR", freq="Daily", unit="%", decimals=2,
    category="Policy", ff=["Official Bank Rate"], src_url="https://www.bankofengland.co.uk/boeapps/database/")
ind("UK_PMI", "GB", "UK PMI (S&P Global)", "unavailable", None, freq="Monthly", unit="index", category="Surveys",
    ff=["Flash Manufacturing PMI", "Flash Services PMI", "Final Manufacturing PMI", "Final Services PMI"],
    note="S&P Global UK PMIs are proprietary and not available from a free licensed feed. "
         "Latest consensus/previous are shown from the economic calendar when the release is due.")

# ----------------------------------------------------------------------------- Switzerland
OE = "https://data-explorer.oecd.org/"
ind("CH_GDP", "CH", "Real GDP growth (q/q, SA)", "oecd", (O.OECD_QNA, "Q.Y.CHE.S1.S1.B1GQ._Z._Z._Z.PC.L.G1.T0102"),
    freq="Quarterly", unit="%", category="Growth", ff=["GDP q/q"], src_url=OE,
    note="OECD Quarterly National Accounts (source: SECO).")
ind("CH_CPI", "CH", "CPI inflation (y/y)", "snb_cpi", None, freq="Monthly", unit="%", category="Inflation",
    ff=["CPI y/y"], src_url="https://data.snb.ch/en/topics/uvo/cube/plkopr", note="Computed from the FSO national CPI index published on the SNB data portal.")
ind("CH_IP", "CH", "Industrial production (y/y)", "oecd", (O.OECD_KEI, "CHE.M.PRVM.GR.BTE.Y.GY"), freq="Monthly",
    unit="%", category="Activity", src_url=OE, note="OECD Key Economic Indicators.")
ind("CH_RETAIL", "CH", "Retail trade volume (y/y)", "oecd", (O.OECD_KEI, "CHE.M.TOVM.GR.G47.Y.GY"), freq="Monthly",
    unit="%", category="Activity", ff=["Retail Sales y/y"], src_url=OE)
ind("CH_UNEMP", "CH", "Unemployment rate", "unavailable", None, freq="Monthly", unit="%", category="Labour",
    ff=["Unemployment Rate"], higher_is="bad",
    note="SECO's monthly registered unemployment rate has no free machine-readable API; latest previous/consensus "
         "are shown from the economic calendar in the week of the release.")
ind("CH_SNB", "CH", "SNB policy rate", "snb_rate", None, freq="On decision", unit="%", decimals=2,
    category="Policy", ff=["SNB Policy Rate"], src_url="https://data.snb.ch")

# ----------------------------------------------------------------------------- China
ind("CN_GDP", "CN", "Real GDP growth (y/y)", "oecd", (O.OECD_QNA, "Q.Y.CHN.S1.S1.B1GQ._Z._Z._Z.PC.L.GY.T0102"),
    freq="Quarterly", unit="%", category="Growth", ff=["GDP q/y"], src_url=OE, note="OECD (source: NBS China).")
ind("CN_GDP_QOQ", "CN", "Real GDP growth (q/q, SA)", "oecd", (O.OECD_QNA, "Q.Y.CHN.S1.S1.B1GQ._Z._Z._Z.PC.L.G1.T0102"),
    freq="Quarterly", unit="%", category="Growth", ff=["GDP q/q"], src_url=OE)
ind("CN_CPI", "CN", "CPI inflation (y/y)", "oecd", (O.OECD_KEI, "CHN.M.CP.GR._Z._Z.GY"), freq="Monthly", unit="%",
    category="Inflation", ff=["CPI y/y"], src_url=OE, note="OECD Key Economic Indicators (source: NBS China).")
ind("CN_BCI", "CN", "Business confidence – manufacturing (OECD, PMI proxy)", "oecd", (O.OECD_KEI, "CHN.M.BCICP.PB.C.Y._Z"),
    freq="Monthly", unit="balance", category="Surveys", proxy_for="NBS / RatingDog manufacturing PMI",
    ff=["Manufacturing PMI", "RatingDog Manufacturing PMI"], src_url=OE,
    note="OECD business confidence indicator for Chinese manufacturing (amplitude-adjusted balance). The official "
         "NBS and RatingDog PMIs have no stable free API; their consensus/previous appear from the calendar when due.")
ind("CN_EXPORTS", "CN", "Exports (y/y, USD)", "oecd", (O.OECD_KEI, "CHN.M.EX.GR._T.Y.GY"), freq="Monthly", unit="%",
    category="Trade", ff=["Trade Balance"], src_url=OE)
ind("CN_PPI", "CN", "PPI (y/y)", "unavailable", None, freq="Monthly", unit="%", category="Inflation", ff=["PPI y/y"],
    note="China's PPI is published by NBS without a stable free API; the latest consensus appears from the calendar when due.")
ind("CN_IP", "CN", "Industrial production (y/y)", "unavailable", None, freq="Monthly", unit="%", category="Activity",
    ff=["Industrial Production y/y"],
    note="NBS activity data (industrial production, retail sales) have no stable free API; consensus shown when due.")
ind("CN_RETAIL", "CN", "Retail sales (y/y)", "unavailable", None, freq="Monthly", unit="%", category="Activity",
    ff=["Retail Sales y/y"], note="See industrial production.")

# ----------------------------------------------------------------------------- Japan
ind("JP_GDP", "JP", "Real GDP growth (q/q, SA)", "oecd", (O.OECD_QNA, "Q.Y.JPN.S1.S1.B1GQ._Z._Z._Z.PC.L.G1.T0102"),
    freq="Quarterly", unit="%", category="Growth", ff=["Prelim GDP q/q", "Final GDP q/q"], src_url=OE,
    note="OECD (source: Cabinet Office).")
ind("JP_IP", "JP", "Industrial production (y/y)", "oecd", (O.OECD_KEI, "JPN.M.PRVM.GR.BTE.Y.GY"), freq="Monthly",
    unit="%", category="Activity", ff=["Prelim Industrial Production m/m"], src_url=OE)
ind("JP_UNEMP", "JP", "Unemployment rate", "oecd", (O.OECD_KEI, "JPN.M.UNEMP.PT_LF._T.Y._Z"), freq="Monthly",
    unit="%", category="Labour", ff=["Unemployment Rate"], src_url=OE, higher_is="bad")
ind("JP_WAGES", "JP", "Hourly earnings – manufacturing (y/y)", "oecd", (O.OECD_KEI, "JPN.M.H_EARN.GR.C.Y.GY"),
    freq="Monthly", unit="%", category="Labour", ff=["Average Cash Earnings y/y"], src_url=OE)
ind("JP_CALL", "JP", "Overnight call rate (BoJ operating target, monthly avg)", "oecd",
    (O.OECD_KEI, "JPN.M.IRSTCI.PA._Z._Z._Z"), freq="Monthly", unit="%", decimals=3, category="Policy",
    ff=["BOJ Policy Rate"], src_url=OE)
ind("JP_CPI", "JP", "CPI inflation (y/y)", "unavailable", None, freq="Monthly", unit="%", category="Inflation",
    ff=["National Core CPI y/y", "Tokyo Core CPI y/y"],
    note="Japan's CPI is published by the Statistics Bureau via e-Stat, which requires a registered application ID "
         "(free). Consensus/previous for national and Tokyo core CPI appear from the calendar when due.")

CATALOG = {m["id"]: m for m in M}
COUNTRY_NAMES = {"US": "United States", "EU": "Euro area", "GB": "United Kingdom", "CH": "Switzerland",
                 "CN": "China", "JP": "Japan"}
FREQ_PERIODS = {"Monthly": 12, "Quarterly": 4, "Weekly": 52}


def _transform(pts: list[tuple[str, float]], m: dict) -> list[tuple[str, float]]:
    t = m["transform"]
    out = []
    if t == "level":
        out = pts
    elif t in ("yoy",):
        n = FREQ_PERIODS.get(m["freq"], 12)
        for i in range(n, len(pts)):
            if pts[i - n][1]:
                out.append((pts[i][0], (pts[i][1] / pts[i - n][1] - 1) * 100))
    elif t in ("mom", "qoq"):
        for i in range(1, len(pts)):
            if pts[i - 1][1]:
                out.append((pts[i][0], (pts[i][1] / pts[i - 1][1] - 1) * 100))
    elif t == "diff":
        for i in range(1, len(pts)):
            out.append((pts[i][0], pts[i][1] - pts[i - 1][1]))
    sc = m.get("scale", 1.0)
    if sc != 1.0:
        out = [(d, v * sc) for d, v in out]
    return out


async def _raw(m: dict) -> list[tuple[str, float]]:
    src = m["source"]
    if src == "fred":
        r = await fred.observations([m["series"]], start="1960-01-01")
        return r.get(m["series"], [])
    if src == "eurostat":
        ds, params = m["series"]
        return await O.eurostat(ds, params, since="1995")
    if src == "ecb":
        flow, key = m["series"]
        r = await O.ecb(flow, key, start="1999-01-01")
        return next(iter(r.values()), [])
    if src == "ons":
        pts, _ = await O.ons(m["series"])
        return pts
    if src == "boe":
        r = await O.boe([m["series"]], date(1975, 1, 1))
        return r.get(m["series"], [])
    if src == "oecd":
        flow, key = m["series"]
        r = await core.cached(f"oecdraw:{flow}:{key}", 6 * 3600, lambda: O.oecd(flow, key, "2000-01"), persist=True)
        if r.value is None:
            raise core.ProviderError(r.error or "OECD unavailable")
        return next(iter(r.value.values()), [])
    if src == "snb_cpi":
        return await O.snb_cpi_yoy()
    if src == "snb_rate":
        return await O.snb_policy_rate()
    raise core.ProviderError("No free licensed source for this indicator")


async def series(ind_id: str) -> core.Entry:
    m = CATALOG[ind_id]

    async def fetch():
        pts = await _raw(m)
        return _transform(pts, m)
    ttl = 3600 if m["freq"] in ("Daily", "Weekly") else 6 * 3600
    return await core.cached(f"macro:v2:{ind_id}", ttl, fetch, persist=True)


def summarize(m: dict, e: core.Entry) -> dict:
    pts = e.value or []
    last = pts[-1] if pts else None
    prev = pts[-2] if len(pts) > 1 else None
    yago = None
    if last and m["freq"] in FREQ_PERIODS:
        n = FREQ_PERIODS[m["freq"]]
        if len(pts) > n:
            yago = pts[-1 - n]
    return {
        "id": m["id"], "country": m["country"], "name": m["name"], "category": m["category"],
        "unit": m["unit"], "freq": m["freq"], "decimals": m["decimals"], "source": m["source"],
        "source_label": SOURCE_LABELS.get(m["source"], m["source"]), "series_id": m["series"] if isinstance(m["series"], str) else None,
        "src_url": m["src_url"], "note": m["note"], "proxy_for": m["proxy_for"], "alfred": m["alfred"] and fred.has_key() or (m["alfred"] and True),
        "higher_is": m["higher_is"],
        "last": {"date": last[0], "value": last[1]} if last else None,
        "prev": {"date": prev[0], "value": prev[1]} if prev else None,
        "year_ago": {"date": yago[0], "value": yago[1]} if yago else None,
        "fetched_at": e.fetched_at or None, "error": e.error, "stale": bool(e.error and pts),
        "available": m["source"] != "unavailable",
    }


SOURCE_LABELS = {"oecd": "OECD", "fred": "FRED (St. Louis Fed)", "eurostat": "Eurostat", "ecb": "ECB Data Portal",
                 "ons": "UK ONS", "boe": "Bank of England", "snb_cpi": "Swiss National Bank / FSO",
                 "snb_rate": "Swiss National Bank", "unavailable": "No free API"}


async def dashboard() -> list[dict]:
    sem = asyncio.Semaphore(6)

    async def one(m):
        if m["source"] == "unavailable":
            return summarize(m, core.Entry([], 0, error=None))
        async with sem:
            e = await series(m["id"])
        return summarize(m, e)
    return await asyncio.gather(*(one(m) for m in M))
