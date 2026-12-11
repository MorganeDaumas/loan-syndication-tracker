"""Research layer: asset-specific valuation, technical levels, futures curves, long history catalog,
historical event annotations and cross-asset analytics.

Every number is either taken from a provider (labelled "market"/"official") or computed here from
provider data (labelled "calc"). Nothing is estimated or filled in.
"""
from __future__ import annotations

import asyncio
import math
import statistics
import time
from datetime import date, datetime, timezone

from .. import core
from .. import universe as U
from ..providers import fred, misc, yahoo
from . import centralbanks, macro, rates
from .store import store

# ------------------------------------------------------------------ historical events

EVENTS = [
    ("1971-08-15", None, "Nixon shock", "End of dollar convertibility into gold (Bretton Woods collapse).", "monetary"),
    ("1973-10-17", "1974-03-18", "OPEC oil embargo", "Oil prices quadruple; start of the 1970s stagflation.", "commodities"),
    ("1973-01-11", "1974-12-06", "1973–74 bear market", "S&P 500 falls ~48% amid stagflation and Watergate.", "equities"),
    ("1979-01-16", "1980-04-07", "Second oil shock", "Iranian revolution; oil prices more than double.", "commodities"),
    ("1979-08-06", None, "Volcker appointed Fed Chair", "Paul Volcker takes office; inflation-fighting era begins.", "monetary"),
    ("1979-10-06", "1982-08-01", "Volcker tightening", "Fed targets money supply; fed funds peaks near 20% in 1981.", "monetary"),
    ("1985-09-22", None, "Plaza Accord", "G5 agree to weaken the US dollar.", "fx"),
    ("1987-10-19", None, "Black Monday", "Dow Jones falls 22.6% in a single day.", "equities"),
    ("1990-08-02", "1991-02-28", "Gulf War", "Iraq invades Kuwait; oil price spike.", "geopolitics"),
    ("1992-09-16", None, "Black Wednesday", "Sterling forced out of the ERM.", "fx"),
    ("1994-02-04", "1995-02-01", "1994 bond massacre", "Unexpected Fed tightening triggers a global bond sell-off.", "rates"),
    ("1997-07-02", "1998-01-31", "Asian financial crisis", "Thai baht devaluation spreads across Asia.", "fx"),
    ("1998-08-17", "1998-10-15", "Russia default & LTCM", "Russian default; LTCM rescue organised by the Fed.", "credit"),
    ("1999-01-01", None, "Euro launch", "Introduction of the euro as an accounting currency.", "fx"),
    ("2000-03-10", "2002-10-09", "Dot-com bust", "Nasdaq peaks on 10 Mar 2000, then falls ~78%.", "equities"),
    ("2001-09-11", None, "9/11 attacks", "US markets closed for four trading days.", "geopolitics"),
    ("2007-08-09", None, "BNP Paribas freezes funds", "Start of the subprime liquidity crisis.", "credit"),
    ("2008-09-15", None, "Lehman Brothers bankruptcy", "Peak of the Global Financial Crisis.", "credit"),
    ("2007-10-09", "2009-03-09", "Global Financial Crisis", "S&P 500 falls ~57% from peak to trough.", "equities"),
    ("2010-05-02", "2012-09-06", "European sovereign debt crisis", "Greek bailout to the ECB's OMT announcement.", "rates"),
    ("2012-07-26", None, "“Whatever it takes”", "Draghi pledges to preserve the euro.", "monetary"),
    ("2011-09-06", None, "SNB EUR/CHF floor", "SNB caps the franc at 1.20 per euro.", "fx"),
    ("2015-01-15", None, "SNB removes the floor", "EUR/CHF drops ~30% intraday.", "fx"),
    ("2015-08-11", None, "Yuan devaluation", "PBoC devalues the renminbi; global sell-off.", "fx"),
    ("2016-06-23", None, "Brexit referendum", "UK votes to leave the EU; sterling plunges.", "geopolitics"),
    ("2018-02-05", None, "Volmageddon", "VIX doubles in a day; short-vol products collapse.", "volatility"),
    ("2020-02-19", "2020-03-23", "COVID-19 crash", "S&P 500 falls ~34% in five weeks.", "equities"),
    ("2020-04-20", None, "Negative WTI", "WTI front-month settles below zero.", "commodities"),
    ("2022-02-24", None, "Russia invades Ukraine", "Energy and commodity price shock.", "geopolitics"),
    ("2022-03-16", "2023-07-26", "2022–23 tightening cycle", "Fed raises rates from near zero to 5.25–5.50%.", "monetary"),
    ("2022-09-23", None, "UK mini-budget", "Gilt crisis; BoE intervenes in long-dated gilts.", "rates"),
    ("2023-03-10", None, "SVB collapse", "US regional banking stress; Credit Suisse rescue follows.", "credit"),
    ("2023-03-19", None, "UBS takes over Credit Suisse", "Swiss authorities broker the rescue.", "credit"),
]


def events(category: str | None = None) -> list[dict]:
    out = [{"start": s, "end": e, "label": l, "desc": d, "category": c} for s, e, l, d, c in EVENTS]
    out.sort(key=lambda x: x["start"])
    return [x for x in out if not category or x["category"] == category]


# ------------------------------------------------------------------ long-history catalog

# id, name, history symbol, frequency, category, source, revised?, note
CATALOG = [
    ("SPX", "S&P 500 index", "^GSPC", "Daily", "Equities", "Yahoo Finance (S&P Dow Jones Indices)", False, "Price index, no dividends."),
    ("NASDAQ", "Nasdaq Composite", "^IXIC", "Daily", "Equities", "Yahoo Finance (Nasdaq)", False, "Index launched Feb 1971."),
    ("NIKKEI", "Nikkei 225", "^N225", "Daily", "Equities", "Yahoo Finance (Nikkei)", False, "Yahoo history from 1965."),
    ("FTSE", "FTSE 100", "^FTSE", "Daily", "Equities", "Yahoo Finance (FTSE Russell)", False, "Index launched Jan 1984."),
    ("DAX", "DAX", "^GDAXI", "Daily", "Equities", "Yahoo Finance (Deutsche Börse)", False, "Yahoo history from 1987."),
    ("CAC", "CAC 40", "^FCHI", "Daily", "Equities", "Yahoo Finance (Euronext)", False, "Yahoo history from 1990."),
    ("UST10", "US Treasury 10Y yield", "FRED:DGS10", "Daily", "Rates", "FRED (Federal Reserve H.15)", False, "Constant maturity, from 1962."),
    ("UST2", "US Treasury 2Y yield", "FRED:DGS2", "Daily", "Rates", "FRED (Federal Reserve H.15)", False, "From 1976."),
    ("TB3M", "US 3-month T-bill rate", "FRED:TB3MS", "Monthly", "Rates", "FRED (Federal Reserve H.15)", False, "Secondary market, from 1934."),
    ("DE10", "Germany 10Y yield", "FRED:IRLTLT01DEM156N", "Monthly", "Rates", "FRED (OECD MEI)", False, "Monthly average."),
    ("FR10", "France 10Y yield", "FRED:IRLTLT01FRM156N", "Monthly", "Rates", "FRED (OECD MEI)", False, "Monthly average."),
    ("IT10", "Italy 10Y yield", "FRED:IRLTLT01ITM156N", "Monthly", "Rates", "FRED (OECD MEI)", False, "Monthly average."),
    ("UK10", "UK 10Y yield", "FRED:IRLTLT01GBM156N", "Monthly", "Rates", "FRED (OECD MEI)", False, "Monthly average."),
    ("JP10", "Japan 10Y yield", "FRED:IRLTLT01JPM156N", "Monthly", "Rates", "FRED (OECD MEI)", False, "Monthly average."),
    ("FEDFUNDS", "Effective fed funds rate", "FRED:FEDFUNDS", "Monthly", "Policy rates", "FRED (Federal Reserve)", False, "From 1954."),
    ("BOERATE", "Bank of England Bank Rate", "BOE:IUDBEDR", "Daily", "Policy rates", "Bank of England IADB", False, "Official Bank Rate."),
    ("US_CPI", "US CPI inflation (y/y)", "MACRO:US_CPI", "Monthly", "Inflation", "FRED / ALFRED (BLS)", True, "Seasonally adjusted index, y/y computed."),
    ("US_CORE_CPI", "US core CPI inflation (y/y)", "MACRO:US_CORE_CPI", "Monthly", "Inflation", "FRED / ALFRED (BLS)", True, "y/y computed."),
    ("US_GDP", "US real GDP growth (q/q saar)", "MACRO:US_GDP", "Quarterly", "Growth", "FRED / ALFRED (BEA)", True, "Revised in successive estimates."),
    ("US_UNEMP", "US unemployment rate", "MACRO:US_UNRATE", "Monthly", "Employment", "FRED / ALFRED (BLS)", True, "From 1948."),
    ("US_NFP", "US nonfarm payrolls (m/m, k)", "MACRO:US_NFP", "Monthly", "Employment", "FRED / ALFRED (BLS)", True, "Revised twice after release."),
    ("WTI_M", "WTI crude oil (monthly)", "FRED:WTISPLC", "Monthly", "Commodities", "FRED (spot price)", False, "From 1946."),
    ("BRENT", "Brent crude oil (daily)", "FRED:DCOILBRENTEU", "Daily", "Commodities", "FRED (EIA)", False, "From 1987."),
    ("COPPER_M", "Copper (monthly, USD/t)", "FRED:PCOPPUSDM", "Monthly", "Commodities", "FRED (IMF)", False, "From 1990."),
    ("GOLD", "Gold futures (front month)", "GC=F", "Daily", "Commodities", "Yahoo Finance (COMEX)", False, "Yahoo history from 2000 only."),
    ("EURUSD", "EUR/USD", "FRED:DEXUSEU", "Daily", "FX", "FRED (Federal Reserve H.10)", False, "Euro exists since 1999."),
    ("USDJPY", "USD/JPY", "FRED:DEXJPUS", "Daily", "FX", "FRED (Federal Reserve H.10)", False, "From 1971."),
    ("GBPUSD", "GBP/USD", "FRED:DEXUSUK", "Daily", "FX", "FRED (Federal Reserve H.10)", False, "From 1971."),
    ("USDCHF", "USD/CHF", "FRED:DEXSZUS", "Daily", "FX", "FRED (Federal Reserve H.10)", False, "From 1971."),
    ("DXY_BROAD", "US dollar broad index", "FRED:DTWEXBGS", "Daily", "FX", "FRED (Federal Reserve)", False, "From 2006."),
    ("VIX", "VIX", "FRED:VIXCLS", "Daily", "Volatility", "FRED (Cboe)", False, "From 1990."),
    ("VXO", "VXO (old VIX methodology)", "FRED:VXOCLS", "Daily", "Volatility", "FRED (Cboe)", False, "1986–2021, discontinued."),
    ("T10Y2Y", "US 10Y – 2Y spread", "FRED:T10Y2Y", "Daily", "Spreads", "FRED", False, "From 1976."),
    ("T10Y3M", "US 10Y – 3M spread", "FRED:T10Y3M", "Daily", "Spreads", "FRED", False, "From 1982."),
    ("BAA10Y", "Moody's Baa – 10Y Treasury spread", "FRED:BAA10YM", "Monthly", "Spreads", "FRED (Moody's)", False, "Corporate credit spread."),
    ("HY_OAS", "US high-yield OAS", "FRED:BAMLH0A0HYM2", "Daily", "Spreads", "FRED (ICE BofA)", False, "From 1996."),
    ("REAL10", "US 10Y real yield (TIPS)", "FRED:DFII10", "Daily", "Rates", "FRED", False, "From 2003."),
    ("BE10", "US 10Y breakeven inflation", "FRED:T10YIE", "Daily", "Inflation", "FRED", False, "From 2003."),
    ("NFCI", "Chicago Fed financial conditions", "FRED:NFCI", "Weekly", "Financial conditions", "FRED (Chicago Fed)", True, "Positive = tighter than average."),
]


def catalog() -> list[dict]:
    return [{"id": i, "name": n, "symbol": s, "freq": f, "category": c, "source": src, "revised": r, "note": note,
             "reconstructed": False, "alfred": s.startswith("MACRO:US_")} for i, n, s, f, c, src, r, note in CATALOG]


# ------------------------------------------------------------------ helpers

async def daily_closes(symbol: str, rng: str = "10y") -> list[tuple[float, float]]:
    """(timestamp, close) for a Yahoo symbol, cached."""
    async def fetch():
        d = await yahoo.chart(symbol, rng, "1d")
        return [(c["t"], c["c"]) for c in d["candles"] if c["c"]]
    e = await core.cached(f"rs:closes:{symbol}:{rng}", 1800, fetch, persist=True)
    if e.value is None:
        raise core.ProviderError(e.error or f"No history for {symbol}")
    return e.value


async def daily_candles(symbol: str, rng: str = "2y") -> list[dict]:
    async def fetch():
        return (await yahoo.chart(symbol, rng, "1d"))["candles"]
    e = await core.cached(f"rs:candles:{symbol}:{rng}", 900, fetch)
    if e.value is None:
        raise core.ProviderError(e.error or f"No history for {symbol}")
    return e.value


async def fred_series(sid: str, start: str = "1950-01-01") -> list[tuple[str, float]]:
    e = await core.cached(f"fredser:{sid}", 3600, lambda: fred.observations([sid], start=start), persist=True)
    if e.value is None:
        raise core.ProviderError(e.error or f"FRED {sid} unavailable")
    return e.value.get(sid, [])


def percentile_of(values: list[float], v: float) -> float | None:
    vals = [x for x in values if x is not None]
    if not vals or v is None:
        return None
    return round(sum(1 for x in vals if x < v) / len(vals) * 100, 1)


def hv(closes: list[float], window: int) -> float | None:
    if len(closes) < window + 1:
        return None
    r = [math.log(closes[i] / closes[i - 1]) for i in range(len(closes) - window, len(closes)) if closes[i - 1] > 0 and closes[i] > 0]
    return statistics.stdev(r) * math.sqrt(252) * 100 if len(r) > 2 else None


def row(label, value, unit="", note="", kind="market", source=""):
    return {"label": label, "value": value, "unit": unit, "note": note, "kind": kind, "source": source}


def _num(v):
    try:
        f = float(v)
        return f if math.isfinite(f) else None
    except (TypeError, ValueError):
        return None


def price_stats(series: list[tuple[float, float]]) -> list[dict]:
    closes = [c for _, c in series]
    if len(closes) < 30:
        return []
    last = closes[-1]
    out = []
    for label, n in (("1Y", 252), ("5Y", 1260), ("10Y", 2520)):
        if len(closes) >= n * 0.9:
            w = closes[-n:]
            out.append(row(f"Price percentile ({label})", percentile_of(w, last), "%", f"range {min(w):,.4g} – {max(w):,.4g}", "calc"))
    ath = max(closes)
    out.append(row("Distance from period high", (last / ath - 1) * 100, "%", f"high {ath:,.4g}", "calc"))
    out.append(row("Historical volatility 20d / 60d / 1y",
                   " / ".join(f"{x:.1f}%" if x is not None else "—" for x in (hv(closes, 20), hv(closes, 60), hv(closes, 252))), "", "annualised, close-to-close", "calc"))
    return out


async def yf_info(symbol: str) -> dict:
    async def fetch():
        import yfinance as yf
        return await asyncio.to_thread(lambda: dict(yf.Ticker(symbol).info or {}))
    e = await core.cached(f"rs:info:{symbol}", 6 * 3600, fetch, persist=True)
    return e.value or {}


async def quote(symbol: str) -> dict:
    await store.ensure([symbol], max_age=120)
    return store.public(symbol) or {}


# ------------------------------------------------------------------ valuation

INDEX_ETF = {"^GSPC": "SPY", "^NDX": "QQQ", "^IXIC": "QQQ", "^DJI": "DIA", "^RUT": "IWM", "^STOXX50E": "FEZ", "^STOXX": "VGK",
             "^FCHI": "EWQ", "^GDAXI": "EWG", "^FTSE": "EWU", "^SSMI": "EWL", "^N225": "EWJ", "1306.T": "EWJ", "^HSI": "EWH",
             "000300.SS": "MCHI", "000001.SS": "MCHI", "^KS11": "EWY", "^NSEI": "INDA", "^AXJO": "EWA", "^BVSP": "EWZ",
             "^IBEX": "EWP", "FTSEMIB.MI": "EWI", "^AEX": "EWN", "^990100-USD-STRD": "URTH", "^891800-USD-STRD": "EEM", "^MXX": "EWW",
             "^GSPTSE": "EWC", "^TWII": "EWT"}
CCY_BANK = {"USD": "FED", "EUR": "ECB", "GBP": "BOE", "CHF": "SNB", "JPY": "BOJ", "CNY": "PBOC", "CNH": "PBOC"}
REER = {"USD": "RBUSBIS", "EUR": "RBXMBIS", "GBP": "RBGBBIS", "CHF": "RBCHBIS", "JPY": "RBJPBIS", "CNY": "RBCNBIS",
        "AUD": "RBAUBIS", "CAD": "RBCABIS", "NZD": "RBNZBIS"}
YIELD_SYMBOLS = {"^TNX": "DGS10", "^FVX": "DGS5", "^TYX": "DGS30", "^IRX": "DTB3", "2YY=F": "DGS2"}
VOL_REGIMES = [(12, "Very low"), (16, "Low"), (22, "Normal"), (30, "Elevated"), (45, "High stress"), (1e9, "Crisis")]
MONTH_CODES = "FGHJKMNQUVXZ"
CURVES = {"CL=F": ("CL", "NYM", "WTI crude"), "BZ=F": ("BZ", "NYM", "Brent crude"), "NG=F": ("NG", "NYM", "Natural gas"),
          "GC=F": ("GC", "CMX", "Gold"), "SI=F": ("SI", "CMX", "Silver"), "HG=F": ("HG", "CMX", "Copper"),
          "ZC=F": ("ZC", "CBT", "Corn"), "ZW=F": ("ZW", "CBT", "Wheat"), "ZS=F": ("ZS", "CBT", "Soybeans")}


def asset_class(symbol: str, q: dict) -> str:
    if symbol in YIELD_SYMBOLS or symbol.startswith(("UST:", "BBK:")):
        return "rate"
    if symbol.startswith(("FRED:", "MACRO:", "BOE:", "IRS:", "STOXX:")):
        return "series"
    ac = q.get("asset_class") or ""
    if symbol in ("^VIX", "^VVIX", "^VXN", "^MOVE", "^OVX", "^GVZ", "^VIX9D", "^VIX3M", "^VIX6M", "^VIX1Y", "^SKEW") or ac == "volatility":
        return "volatility"
    if symbol.endswith("=X") or ac == "fx":
        return "fx"
    if symbol.endswith("=F") or ac in ("commodity", "future"):
        return "commodity"
    if symbol.endswith("-USD") or ac == "crypto":
        return "crypto"
    if symbol.startswith("^") or ac == "index":
        return "index"
    return "equity"


async def futures_curve(symbol: str) -> dict:
    root, exch, name = CURVES[symbol]
    today = date.today()
    syms = []
    for k in range(0, 14):
        m = (today.month - 1 + k) % 12
        y = today.year + (today.month - 1 + k) // 12
        syms.append((f"{root}{MONTH_CODES[m]}{str(y)[2:]}.{exch}", f"{date(y, m + 1, 1):%b %Y}"))
    got = await yahoo.quotes([s for s, _ in syms])
    pts = [{"contract": s, "month": lab, "price": got[s]["price"]} for s, lab in syms if s in got and got[s].get("price")]
    out = {"name": name, "points": pts, "source": "Yahoo Finance (individual futures contracts, delayed)"}
    if len(pts) >= 2:
        f, b = pts[0]["price"], pts[-1]["price"]
        months = max(1, len(pts) - 1)
        slope = (b / f - 1) * 100
        out.update({"slope_pct": slope, "annualised_pct": slope * 12 / months,
                    "shape": "Contango (deferred above front)" if b > f else "Backwardation (front above deferred)"})
    return out


async def valuation(symbol: str) -> dict:
    q = {} if ":" in symbol else await quote(symbol)
    ac = asset_class(symbol, q)
    sections, charts, notes = [], [], []

    async def safe(coro, default=None):
        try:
            return await coro
        except Exception as e:  # noqa: BLE001 - each block degrades independently
            notes.append(str(e)[:160])
            return default

    series = []
    if ac not in ("series", "rate"):
        series = await safe(daily_closes(symbol, "max" if ac in ("index", "volatility") else "10y"), [])
    if ac == "equity":
        info = await safe(yf_info(symbol), {})
        sections.append({"title": "Valuation multiples", "rows": [
            row("P/E (trailing 12m)", _num(info.get("trailingPE")), "x", source="Yahoo Finance"),
            row("P/E (forward)", _num(info.get("forwardPE")), "x", "analyst consensus EPS", source="Yahoo Finance"),
            row("PEG ratio", _num(info.get("trailingPegRatio") or info.get("pegRatio")), "x", source="Yahoo Finance"),
            row("Price / book", _num(info.get("priceToBook")), "x", source="Yahoo Finance"),
            row("EV / EBITDA", _num(info.get("enterpriseToEbitda")), "x", source="Yahoo Finance"),
            row("EV / revenue", _num(info.get("enterpriseToRevenue")), "x", source="Yahoo Finance"),
            row("Dividend yield", _num(info.get("dividendYield")), "%", source="Yahoo Finance"),
            row("Earnings yield", (100 / info["trailingPE"]) if _num(info.get("trailingPE")) else None, "%", "1 / trailing P/E", "calc"),
        ]})
        sections.append({"title": "Growth & quality", "rows": [
            row("Earnings growth (y/y, latest quarter)", _num(info.get("earningsGrowth")) and info["earningsGrowth"] * 100, "%", source="Yahoo Finance"),
            row("Revenue growth (y/y, latest quarter)", _num(info.get("revenueGrowth")) and info["revenueGrowth"] * 100, "%", source="Yahoo Finance"),
            row("Profit margin", _num(info.get("profitMargins")) and info["profitMargins"] * 100, "%", source="Yahoo Finance"),
            row("Operating margin", _num(info.get("operatingMargins")) and info["operatingMargins"] * 100, "%", source="Yahoo Finance"),
            row("Return on equity", _num(info.get("returnOnEquity")) and info["returnOnEquity"] * 100, "%", source="Yahoo Finance"),
            row("Debt / equity", _num(info.get("debtToEquity")), "%", source="Yahoo Finance"),
            row("Beta (5y monthly)", _num(info.get("beta")), "", source="Yahoo Finance"),
        ]})
        notes.append("Historical P/E percentiles need a full EPS history, which no free source provides reliably; price percentiles are shown instead.")
    elif ac == "index":
        etf = INDEX_ETF.get(symbol)
        if etf:
            info = await safe(yf_info(etf), {})
            pe = _num(info.get("trailingPE"))
            sections.append({"title": f"Valuation (ETF proxy: {etf})", "rows": [
                row("P/E (trailing)", pe, "x", f"holdings-weighted, via {etf}", source="Yahoo Finance"),
                row("Earnings yield", 100 / pe if pe else None, "%", "1 / P/E", "calc"),
                row("Dividend yield", _num(info.get("yield")) and info["yield"] * 100 if (_num(info.get("yield")) or 0) < 1 else _num(info.get("yield")), "%",
                    f"trailing 12m distributions of {etf}", source="Yahoo Finance"),
                row("Price / book", _num(info.get("priceToBook")), "x", source="Yahoo Finance"),
            ]})
            notes.append(f"Index-level P/E and dividend yield are taken from the {etf} ETF that tracks this index (proxy, labelled as such). "
                         "Shiller CAPE is not available from a free API with a reliable licence.")
        else:
            notes.append("No liquid ETF proxy configured for this index: valuation multiples unavailable.")
        if symbol == "^GSPC":
            tnx = await safe(fred_series("DGS10", "2015-01-01"), [])
            info = await safe(yf_info("SPY"), {})
            pe = _num(info.get("trailingPE"))
            if tnx and pe:
                sections.append({"title": "Equity vs bonds", "rows": [
                    row("Earnings yield − US 10Y yield", 100 / pe - tnx[-1][1], "pp", f"10Y {tnx[-1][1]:.2f}% ({tnx[-1][0]})", "calc")]})
    elif ac == "fx":
        pair = symbol.replace("=X", "")
        base, quote_ccy = pair[:3], pair[3:6]
        cb = await safe(centralbanks.overview(), {"banks": []})
        rates_by = {b["code"]: b.get("rate") for b in cb.get("banks", [])}
        rb, rq = rates_by.get(CCY_BANK.get(base)), rates_by.get(CCY_BANK.get(quote_ccy))
        closes = [c for _, c in series]
        vol1y = hv(closes, 252) if closes else None
        diff = rb - rq if rb is not None and rq is not None else None
        sections.append({"title": "Carry & interest-rate differential", "rows": [
            row(f"{base} policy rate", rb, "%", CCY_BANK.get(base, "not covered"), "official"),
            row(f"{quote_ccy} policy rate", rq, "%", CCY_BANK.get(quote_ccy, "not covered"), "official"),
            row(f"Differential ({base} − {quote_ccy})", diff, "pp", "positive = holding the base currency earns carry", "calc"),
            row("Realised volatility (1y)", vol1y, "%", "annualised", "calc"),
            row("Carry-to-volatility", diff / vol1y if diff is not None and vol1y else None, "", "differential ÷ 1y vol", "calc"),
        ]})
        reer_rows = []
        ccys = [c for c in (base, quote_ccy) if REER.get(c)]
        reer_data = await asyncio.gather(*(safe(fred_series(REER[c], "1994-01-01"), []) for c in ccys))
        for ccy, s in zip(ccys, reer_data):
            if s:
                vals = [v for _, v in s]
                avg = statistics.mean(vals)
                reer_rows.append(row(f"{ccy} real effective exchange rate", s[-1][1], "index",
                                     f"{s[-1][0][:7]} · {(s[-1][1] / avg - 1) * 100:+.1f}% vs average since {s[0][0][:4]} · percentile {percentile_of(vals, s[-1][1])}",
                                     "official", "FRED (BIS broad REER)"))
                charts.append({"name": f"{ccy} REER (BIS, monthly)", "points": s[-360:]})
        if reer_rows:
            sections.append({"title": "Real effective exchange rate (valuation gauge)", "rows": reer_rows})
        if closes:
            sections.append({"title": "Historical distribution (10y daily closes)", "rows": [
                row("Mean", statistics.mean(closes), "", kind="calc"), row("Std. deviation", statistics.pstdev(closes), "", kind="calc"),
                row("Z-score of last price", (closes[-1] - statistics.mean(closes)) / (statistics.pstdev(closes) or 1), "σ", kind="calc"),
                row("Min / max", f"{min(closes):.4f} / {max(closes):.4f}", "", kind="calc")]})
        notes.append("Purchasing-power-parity exchange rates are published annually by the OECD; they are not integrated, so the BIS real effective "
                     "exchange rate is used as the official valuation gauge.")
    elif ac == "rate":
        sid = YIELD_SYMBOLS.get(symbol, "DGS10")
        s = await safe(fred_series(sid, "1962-01-01"), [])
        rr = []
        if s:
            vals = [v for _, v in s]
            rr += [row(f"{sid} latest (official)", s[-1][1], "%", s[-1][0], "official", "FRED"),
                   row(f"Percentile since {s[0][0][:4]}", percentile_of(vals, s[-1][1]), "%", f"min {min(vals):.2f}% · max {max(vals):.2f}%", "calc"),
                   row("Percentile (10y)", percentile_of(vals[-2520:], s[-1][1]), "%", kind="calc")]
            charts.append({"name": f"{sid} since {s[0][0][:4]}", "points": s, "events": True})
        extra = (("DFII10", "10Y real yield (TIPS)"), ("T10YIE", "10Y breakeven inflation"), ("T5YIFR", "5y5y forward inflation"),
                 ("THREEFYTP10", "10Y term premium (Kim-Wright)"), ("T10Y2Y", "10Y – 2Y spread"), ("T10Y3M", "10Y – 3M spread"))
        got = await asyncio.gather(*(safe(fred_series(fid, "2003-01-01"), []) for fid, _ in extra))
        for (fid, lab), x in zip(extra, got):
            if x:
                rr.append(row(lab, x[-1][1], "%", f"{x[-1][0]} · 10y percentile {percentile_of([v for _, v in x][-2520:], x[-1][1])}", "official", "FRED"))
        sections.append({"title": "Yields, real yields & inflation expectations", "rows": rr})
        sp = await safe(rates.spreads(), {})
        sov = [row(s["name"], s["bp"], "bp", f"{s.get('frequency', '')} · {s.get('date', '')}", "calc", s.get("source", ""))
               for s in (sp.get("data") or []) if "–" in s["name"] and ("Bund" in s["name"] or "DE" in s["name"] or "Germany" in s["name"])]
        if sov:
            sections.append({"title": "Sovereign spreads", "rows": sov})
    elif ac == "commodity":
        closes = [c for _, c in series]
        if symbol in CURVES:
            fc = await safe(futures_curve(symbol), None)
            if fc and fc.get("points"):
                sections.append({"title": f"Futures curve — {fc['name']}", "rows": [
                    row("Front contract", fc["points"][0]["price"], "", fc["points"][0]["contract"], "market", fc["source"]),
                    row("Furthest contract", fc["points"][-1]["price"], "", fc["points"][-1]["contract"], "market", fc["source"]),
                    row("Curve slope (front → back)", fc.get("slope_pct"), "%", fc.get("shape", ""), "calc"),
                    row("Annualised roll yield (approx.)", -fc["annualised_pct"] if fc.get("annualised_pct") is not None else None, "%",
                        "positive = backwardation benefits long holders", "calc")],
                    "curve": fc["points"]})
        cpi = await safe(fred_series("CPIAUCSL", "1990-01-01"), [])
        if cpi and series:
            cmap = {d[:7]: v for d, v in cpi}
            last_cpi = cpi[-1][1]
            monthly = {}
            for t, c in series:
                monthly[datetime.fromtimestamp(t, timezone.utc).strftime("%Y-%m")] = c
            real = [(m + "-01", c * last_cpi / cmap[m]) for m, c in sorted(monthly.items()) if m in cmap]
            if real:
                rv = [v for _, v in real]
                sections.append({"title": "Real vs nominal price", "rows": [
                    row("Nominal (latest)", closes[-1], "", kind="market"),
                    row(f"Real price percentile since {real[0][0][:4]}", percentile_of(rv, rv[-1]), "%", f"deflated by US CPI to {cpi[-1][0][:7]} dollars", "calc"),
                    row("Real all-time high in sample", max(rv), "", f"{real[rv.index(max(rv))][0][:7]}", "calc")]})
                charts.append({"name": "Real price (today's dollars, US CPI)", "points": real})
        notes.append("Inventory and supply/demand statistics (EIA, USDA) require separate API keys and are not integrated.")
    elif ac == "crypto":
        closes = [c for _, c in series]
        mk = await safe(misc.coingecko_markets(50), [])
        cg = next((c for c in mk if f"{c['symbol'].upper()}-USD" == symbol), None)
        rr = []
        if cg:
            rr += [row("Market capitalisation", cg.get("market_cap"), "USD", f"rank #{cg.get('market_cap_rank')}", "market", "CoinGecko"),
                   row("Fully diluted valuation", cg.get("fully_diluted_valuation"), "USD", source="CoinGecko"),
                   row("Circulating / max supply", f"{(cg.get('circulating_supply') or 0):,.0f} / {cg['max_supply']:,.0f}" if cg.get("max_supply") else f"{(cg.get('circulating_supply') or 0):,.0f} / uncapped", "", source="CoinGecko"),
                   row("Distance from all-time high", cg.get("ath_change_percentage"), "%", f"ATH {cg.get('ath')} on {(cg.get('ath_date') or '')[:10]}", "market", "CoinGecko")]
        if len(closes) > 200:
            ma200 = statistics.mean(closes[-200:])
            rr.append(row("Mayer multiple (price ÷ 200d MA)", closes[-1] / ma200, "x", ">2.4 historically stretched, <1 depressed", "calc"))
        sections.append({"title": "Crypto valuation", "rows": rr})
    elif ac == "volatility":
        closes = [c for _, c in series]
        if closes:
            last = closes[-1]
            regime = next(lab for lim, lab in VOL_REGIMES if last < lim)
            rr = [row("Level", last, "", kind="market"), row(f"Percentile since {datetime.fromtimestamp(series[0][0]).year}", percentile_of(closes, last), "%", kind="calc"),
                  row("Percentile (1y)", percentile_of(closes[-252:], last), "%", kind="calc"),
                  row("Long-run median", statistics.median(closes), "", kind="calc"),
                  row("Regime", regime, "", "thresholds 12 / 16 / 22 / 30 / 45", "calc")]
            if symbol == "^VIX":
                spx = await safe(daily_closes("^GSPC", "2y"), [])
                rv = hv([c for _, c in spx], 21) if spx else None
                rr += [row("S&P 500 realised vol (21d)", rv, "%", kind="calc"),
                       row("Implied − realised (VRP proxy)", last - rv if rv else None, "pts", kind="calc")]
                v = await safe(rates_vol_term(), [])
                if v:
                    rr.append(row("Term structure", " · ".join(f"{t['label']} {t['value']:.2f}" for t in v), "", "VIX9D / VIX / VIX3M / VIX6M", "market"))
            sections.append({"title": "Volatility valuation", "rows": rr})
    if series and ac not in ("rate", "series"):
        sections.insert(0, {"title": "Historical price positioning", "rows": price_stats(series)})
        if ac in ("index", "volatility"):
            charts.append({"name": f"{q.get('name') or symbol} — full history", "points": [(datetime.fromtimestamp(t, timezone.utc).strftime("%Y-%m-%d"), c) for t, c in series[::5]], "events": True})
    return {"symbol": symbol, "asset_class": ac, "sections": sections, "charts": charts, "notes": notes, "ts": time.time()}


async def rates_vol_term() -> list[dict]:
    got = await yahoo.quotes(["^VIX9D", "^VIX", "^VIX3M", "^VIX6M"])
    return [{"label": l, "value": got[s]["price"]} for s, l in (("^VIX9D", "9D"), ("^VIX", "30D"), ("^VIX3M", "3M"), ("^VIX6M", "6M")) if s in got and got[s].get("price")]


# ------------------------------------------------------------------ technicals

def _sma(x, n):
    return sum(x[-n:]) / n if len(x) >= n else None


def _ema_series(x, n):
    k, out, e = 2 / (n + 1), [], None
    for v in x:
        e = v if e is None else v * k + e * (1 - k)
        out.append(e)
    return out


def _rsi(x, n=14):
    if len(x) < n + 1:
        return None
    gains = losses = 0.0
    for i in range(1, n + 1):
        d = x[i] - x[i - 1]
        gains += max(d, 0)
        losses += max(-d, 0)
    ag, al = gains / n, losses / n
    for i in range(n + 1, len(x)):
        d = x[i] - x[i - 1]
        ag = (ag * (n - 1) + max(d, 0)) / n
        al = (al * (n - 1) + max(-d, 0)) / n
    return 100 - 100 / (1 + ag / al) if al else 100.0


def swing_levels(candles: list[dict], last: float, lookback: int = 250, k: int = 5) -> tuple[list[float], list[float]]:
    """Support/resistance from confirmed swing lows/highs (fractals of 2k+1 bars), clustered within 0.75 ATR."""
    cs = candles[-lookback:]
    highs, lows = [], []
    for i in range(k, len(cs) - k):
        h, l_ = cs[i]["h"], cs[i]["l"]
        if all(h >= cs[j]["h"] for j in range(i - k, i + k + 1)):
            highs.append(h)
        if all(l_ <= cs[j]["l"] for j in range(i - k, i + k + 1)):
            lows.append(l_)
    tr = [max(c["h"] - c["l"], abs(c["h"] - p["c"]), abs(c["l"] - p["c"])) for p, c in zip(cs[:-1], cs[1:])]
    atr = sum(tr[-14:]) / 14 if len(tr) >= 14 else (last * 0.01)

    def cluster(levels):
        out = []
        for v in sorted(levels):
            if out and abs(v - out[-1][-1]) < 0.75 * atr:
                out[-1].append(v)
            else:
                out.append([v])
        return [sum(g) / len(g) for g in out]
    sup = sorted([v for v in cluster(lows + highs) if v < last], reverse=True)[:3]
    res = sorted([v for v in cluster(highs + lows) if v > last])[:3]
    return sup, res


async def technicals(symbol: str) -> dict:
    cs = await daily_candles(symbol, "2y")
    closes = [c["c"] for c in cs]
    if len(closes) < 60:
        raise core.ProviderError("Not enough history for technical analysis")
    last = closes[-1]
    tr = [max(c["h"] - c["l"], abs(c["h"] - p["c"]), abs(c["l"] - p["c"])) for p, c in zip(cs[:-1], cs[1:])]
    atr = sum(tr[-14:]) / 14
    ema12, ema26 = _ema_series(closes, 12), _ema_series(closes, 26)
    macd = [a - b for a, b in zip(ema12, ema26)]
    sig = _ema_series(macd, 9)
    sma = {n: _sma(closes, n) for n in (20, 50, 100, 200)}
    sd20 = statistics.pstdev(closes[-20:])
    bb_up, bb_lo = sma[20] + 2 * sd20, sma[20] - 2 * sd20
    rsi = _rsi(closes)
    sup, res = swing_levels(cs, last)
    w52 = cs[-252:]
    hi52, lo52 = max(c["h"] for c in w52), min(c["l"] for c in w52)
    signals = []
    if sma[200]:
        signals.append(("Price vs 200-day MA", "above" if last > sma[200] else "below", 1 if last > sma[200] else -1))
    if sma[50] and sma[200]:
        signals.append(("50-day vs 200-day MA", "golden cross regime" if sma[50] > sma[200] else "death cross regime", 1 if sma[50] > sma[200] else -1))
    signals.append(("MACD vs signal", "bullish" if macd[-1] > sig[-1] else "bearish", 1 if macd[-1] > sig[-1] else -1))
    if rsi is not None:
        signals.append(("RSI 14", "overbought" if rsi > 70 else "oversold" if rsi < 30 else "neutral", -1 if rsi > 70 else 1 if rsi < 30 else 0))
    signals.append(("Bollinger position", "above upper band" if last > bb_up else "below lower band" if last < bb_lo else "inside bands", 0))
    score = sum(s[2] for s in signals)
    trend = "Uptrend" if score >= 2 else "Downtrend" if score <= -2 else "Range / mixed"
    return {"symbol": symbol, "last": last, "date": datetime.fromtimestamp(cs[-1]["t"], timezone.utc).strftime("%Y-%m-%d"),
            "sma": sma, "ema20": _ema_series(closes, 20)[-1], "rsi14": rsi, "macd": macd[-1], "macd_signal": sig[-1],
            "bollinger": {"upper": bb_up, "middle": sma[20], "lower": bb_lo}, "atr14": atr,
            "hv20": hv(closes, 20), "hv60": hv(closes, 60), "high_52w": hi52, "low_52w": lo52,
            "high_1m": max(c["h"] for c in cs[-21:]), "low_1m": min(c["l"] for c in cs[-21:]),
            "supports": sup, "resistances": res, "signals": [{"name": a, "value": b, "vote": c} for a, b, c in signals],
            "score": score, "trend": trend,
            "method": "Daily candles (2y, Yahoo Finance). Supports/resistances = clustered swing highs/lows (5-bar fractals, last 250 sessions, "
                      "merged within 0.75 × ATR14). RSI Wilder 14, MACD 12/26/9, Bollinger 20/2, HV close-to-close annualised."}


# ------------------------------------------------------------------ related markets

RELATED = {
    "index": ["^GSPC", "^NDX", "^STOXX50E", "^FCHI", "^GDAXI", "^N225", "^VIX", "ES=F", "^TNX", "DX-Y.NYB"],
    "equity": ["^GSPC", "^NDX", "^STOXX50E", "^VIX", "^TNX"],
    "fx": ["DX-Y.NYB", "EURUSD=X", "USDJPY=X", "GBPUSD=X", "USDCHF=X", "^TNX", "GC=F"],
    "rate": ["^IRX", "^FVX", "^TNX", "^TYX", "2YY=F", "^MOVE", "DX-Y.NYB", "TLT"],
    "commodity": ["BZ=F", "CL=F", "NG=F", "GC=F", "SI=F", "HG=F", "DX-Y.NYB"],
    "crypto": ["BTC-USD", "ETH-USD", "SOL-USD", "^IXIC", "GC=F"],
    "volatility": ["^VIX", "^VIX3M", "^VVIX", "^VXN", "^MOVE", "^GSPC"],
}


async def related(symbol: str) -> dict:
    q = await quote(symbol) if ":" not in symbol else {}
    ac = asset_class(symbol, q)
    syms = [s for s in RELATED.get(ac, RELATED["index"]) if s != symbol]
    if ac == "equity":
        sec = next((sector for s, name, sector, region in U.STOCKS if s == symbol), None)
        peers = [s for s, name, sector, region in U.STOCKS if sector == sec and s != symbol][:8]
        syms = peers + syms
    await store.ensure(syms, max_age=120)
    out = []
    try:
        corr_base = await daily_closes(symbol, "1y") if ":" not in symbol else []
    except core.ProviderError:
        corr_base = []
    base_map = {datetime.fromtimestamp(t, timezone.utc).date(): c for t, c in corr_base}
    for s in syms:
        pq = store.public(s)
        if not pq:
            continue
        corr = None
        try:
            other = await daily_closes(s, "1y")
            om = {datetime.fromtimestamp(t, timezone.utc).date(): c for t, c in other}
            days = sorted(set(base_map) & set(om))
            a = [base_map[d] for d in days]
            b = [om[d] for d in days]
            ra = [a[i] / a[i - 1] - 1 for i in range(1, len(a))]
            rb = [b[i] / b[i - 1] - 1 for i in range(1, len(b))]
            if len(ra) > 30:
                corr = statistics.correlation(ra, rb)
        except Exception:  # noqa: BLE001
            pass
        out.append({**pq, "corr_1y": corr})
    return {"symbol": symbol, "asset_class": ac, "related": out,
            "note": "Correlation of daily returns over the last year (calculated, dates aligned)."}


# ------------------------------------------------------------------ cross-asset analytics

XASSET = {"^GSPC": "S&P 500", "^STOXX50E": "Euro Stoxx 50", "^N225": "Nikkei 225", "^HSI": "Hang Seng", "TLT": "US Treasuries 20Y+ (TLT)",
          "EURUSD=X": "EUR/USD", "USDJPY=X": "USD/JPY", "DX-Y.NYB": "Dollar index", "GC=F": "Gold", "CL=F": "WTI crude",
          "HG=F": "Copper", "BTC-USD": "Bitcoin", "^VIX": "VIX"}
SECTOR_ETFS = {"XLK": "Technology", "XLF": "Financials", "XLV": "Health care", "XLE": "Energy", "XLI": "Industrials",
               "XLY": "Consumer discretionary", "XLP": "Consumer staples", "XLU": "Utilities", "XLB": "Materials",
               "XLRE": "Real estate", "XLC": "Communication"}
REGIONS = {"SPY": "United States", "VGK": "Europe", "EWJ": "Japan", "MCHI": "China", "EEM": "Emerging markets", "EWL": "Switzerland",
           "EWQ": "France", "EWG": "Germany", "EWU": "United Kingdom", "INDA": "India"}
CARRY = [("AUDJPY=X", "AUD", "JPY"), ("USDJPY=X", "USD", "JPY"), ("EURJPY=X", "EUR", "JPY"), ("GBPJPY=X", "GBP", "JPY"),
         ("USDCHF=X", "USD", "CHF"), ("EURCHF=X", "EUR", "CHF"), ("GBPUSD=X", "GBP", "USD"), ("EURUSD=X", "EUR", "USD"),
         ("USDCNY=X", "USD", "CNY"), ("GBPCHF=X", "GBP", "CHF")]


def _aligned_returns(data: dict[str, list[tuple[float, float]]], n: int) -> dict[str, list[float]]:
    maps = {s: {datetime.fromtimestamp(t, timezone.utc).date(): c for t, c in v} for s, v in data.items() if v}
    days = sorted(set.intersection(*[set(m) for m in maps.values()])) if maps else []
    days = days[-(n + 1):]
    return {s: [m[days[i]] / m[days[i - 1]] - 1 for i in range(1, len(days))] for s, m in maps.items()}


async def _closes_many(syms, rng="2y"):
    res = await asyncio.gather(*(daily_closes(s, rng) for s in syms), return_exceptions=True)
    return {s: (r if not isinstance(r, Exception) else []) for s, r in zip(syms, res)}


def _ret(c, n):
    return (c[-1] / c[-1 - n] - 1) * 100 if len(c) > n else None


async def analytics() -> dict:
    async def build():
        data = await _closes_many(list(XASSET) + list(SECTOR_ETFS) + list(REGIONS) + ["SPY"])
        out: dict = {"ts": time.time()}
        corr = {}
        for n in (60, 250):
            r = _aligned_returns({s: data[s] for s in XASSET}, n)
            keys = [s for s in XASSET if s in r and len(r[s]) > 20]
            corr[str(n)] = {"symbols": keys, "names": [XASSET[s] for s in keys],
                            "matrix": [[round(statistics.correlation(r[a], r[b]), 2) if a != b else 1.0 for b in keys] for a in keys]}
        out["correlation"] = corr
        hv_rows = []
        for s, nm in XASSET.items():
            c = [x for _, x in data.get(s) or []]
            if len(c) > 260:
                series_hv = [hv(c[:i], 20) for i in range(260, len(c) + 1, 5)]
                h20 = hv(c, 20)
                hv_rows.append({"symbol": s, "name": nm, "hv20": h20, "hv60": hv(c, 60), "hv250": hv(c, 250),
                                "pct_2y": percentile_of([x for x in series_hv if x], h20)})
        out["hv"] = hv_rows
        spy = [x for _, x in data.get("SPY") or []]
        sec = []
        for s, nm in SECTOR_ETFS.items():
            c = [x for _, x in data.get(s) or []]
            if len(c) > 70 and len(spy) > 70:
                r1, r3 = _ret(c, 21) - _ret(spy, 21), _ret(c, 63) - _ret(spy, 63)
                quad = "Leading" if r3 > 0 and r1 > 0 else "Weakening" if r3 > 0 else "Improving" if r1 > 0 else "Lagging"
                sec.append({"symbol": s, "name": nm, "rel_1m": r1, "rel_3m": r3, "abs_1m": _ret(c, 21), "abs_3m": _ret(c, 63),
                            "abs_ytd": None, "quadrant": quad})
        out["sectors"] = sec
        reg = []
        for s, nm in REGIONS.items():
            c = [x for _, x in data.get(s) or []]
            if len(c) > 260:
                reg.append({"symbol": s, "name": nm, "r1m": _ret(c, 21), "r3m": _ret(c, 63), "r6m": _ret(c, 126), "r1y": _ret(c, 252)})
        out["regions"] = reg
        cb = await centralbanks.overview()
        rates_by = {b["code"]: b.get("rate") for b in cb.get("banks", [])}
        await store.ensure([p for p, *_ in CARRY], max_age=120)
        carry = []
        fxdata = await _closes_many([p for p, *_ in CARRY], "2y")
        for p, b, qc in CARRY:
            rb, rq = rates_by.get(CCY_BANK.get(b)), rates_by.get(CCY_BANK.get(qc))
            c = [x for _, x in fxdata.get(p) or []]
            vol = hv(c, 252) if c else None
            diff = rb - rq if rb is not None and rq is not None else None
            carry.append({"pair": p, "base": b, "quote": qc, "rate_base": rb, "rate_quote": rq, "differential": diff, "vol_1y": vol,
                          "carry_to_vol": diff / vol if diff is not None and vol else None, "ret_3m": _ret(c, 63) if c else None})
        out["carry"] = sorted(carry, key=lambda x: -(x["carry_to_vol"] if x["carry_to_vol"] is not None else -99))
        rr = {}
        for fid in ("DFII5", "DFII10", "DFII30", "T5YIE", "T10YIE", "T5YIFR", "DGS10", "NFCI", "STLFSI4"):
            try:
                s = await fred_series(fid, "2003-01-01")
                vals = [v for _, v in s]
                rr[fid] = {"last": s[-1][1], "date": s[-1][0], "pct_10y": percentile_of(vals[-2520:], s[-1][1]), "series": s[-520:]}
            except Exception:  # noqa: BLE001
                pass
        out["real_rates"] = rr
        cpi = await fred_series("CPIAUCSL", "1960-01-01")
        cmap = {d[:7]: v for d, v in cpi}
        real = {}
        for s, nm in (("^GSPC", "S&P 500"), ("GC=F", "Gold"), ("CL=F", "WTI crude")):
            try:
                c = await daily_closes(s, "max")
                monthly = {}
                for t, v in c:
                    monthly[datetime.fromtimestamp(t, timezone.utc).strftime("%Y-%m")] = v
                pts = [(m + "-01", v * cpi[-1][1] / cmap[m]) for m, v in sorted(monthly.items()) if m in cmap and m >= "1960-01"]
                real[s] = {"name": nm, "points": pts, "nominal": [(m + "-01", v) for m, v in sorted(monthly.items()) if m in cmap and m >= "1960-01"]}
            except Exception:  # noqa: BLE001
                pass
        out["real_prices"] = {"base": cpi[-1][0][:7], "series": real}
        out["regime"] = await regime()
        return out
    e = await core.cached("rs:analytics", 300, build, persist=True)
    return core.envelope(e)


async def regime() -> dict:
    out = {}
    try:
        cpi = (await macro.series("US_CPI")).value or []
        gdp = (await macro.series("US_GDP")).value or []
        if len(cpi) > 7 and len(gdp) > 3:
            infl_up = cpi[-1][1] > statistics.mean(v for _, v in cpi[-7:-1])
            growth_up = gdp[-1][1] > statistics.mean(v for _, v in gdp[-4:-1])
            quad = {(True, False): "Reflation (growth ↑, inflation ↓)", (True, True): "Overheating (growth ↑, inflation ↑)",
                    (False, True): "Stagflation risk (growth ↓, inflation ↑)", (False, False): "Disinflationary slowdown (growth ↓, inflation ↓)"}
            out["macro"] = {"label": quad[(growth_up, infl_up)], "cpi": cpi[-1], "gdp": gdp[-1],
                            "method": "Latest US CPI y/y vs its 6-month average; latest real GDP growth vs the previous 3 quarters (calculated)."}
    except Exception as e:  # noqa: BLE001
        out["macro_error"] = str(e)[:120]
    try:
        spx = [c for _, c in await daily_closes("^GSPC", "2y")]
        vix = [c for _, c in await daily_closes("^VIX", "2y")]
        out["trend"] = {"label": "Bull trend (S&P above 200d MA)" if spx[-1] > _sma(spx, 200) else "Bear trend (S&P below 200d MA)",
                        "spx": spx[-1], "ma200": _sma(spx, 200)}
        out["volatility"] = {"label": next(lab for lim, lab in VOL_REGIMES if vix[-1] < lim), "vix": vix[-1]}
    except Exception as e:  # noqa: BLE001
        out["market_error"] = str(e)[:120]
    return out


def surprise_index(events: list[dict]) -> dict:
    """Simple in-house surprise tally from this week's released events (actual vs consensus)."""
    import re

    def num(s):
        if not s:
            return None
        m = re.search(r"-?\d+(\.\d+)?", s.replace(",", ""))
        return float(m.group(0)) if m else None
    by = {}
    for e in events:
        a, f = num(e.get("actual")), num(e.get("forecast"))
        if a is None or f is None or e.get("impact") not in ("high", "medium"):
            continue
        d = by.setdefault(e.get("currency") or "?", {"beats": 0, "misses": 0, "inline": 0, "items": []})
        k = "beats" if a > f else "misses" if a < f else "inline"
        d[k] += 1
        d["items"].append({"title": e["title"], "actual": e.get("actual"), "forecast": e.get("forecast"), "result": k})
    for d in by.values():
        n = d["beats"] + d["misses"] + d["inline"]
        d["score"] = round((d["beats"] - d["misses"]) / n * 100) if n else None
    return {"by_currency": by, "method": "Share of beats minus misses among this week's medium/high-impact releases with a consensus (calculated). "
                                         "Note: for some indicators (e.g. unemployment) a beat is not necessarily positive."}
