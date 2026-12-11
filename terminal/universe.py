"""Instrument universe: every market instrument the terminal monitors, with metadata.
Symbols are Yahoo Finance tickers unless stated otherwise."""
from __future__ import annotations

# ----------------------------------------------------------------------------- indices
# region, symbol, display name, short name, country code
INDICES = [
    # United States
    ("US", "^GSPC", "S&P 500", "SPX", "US"),
    ("US", "^NDX", "Nasdaq 100", "NDX", "US"),
    ("US", "^IXIC", "Nasdaq Composite", "CCMP", "US"),
    ("US", "^DJI", "Dow Jones Industrial Average", "INDU", "US"),
    ("US", "^RUT", "Russell 2000", "RTY", "US"),
    ("US", "^VIX", "CBOE Volatility Index (VIX)", "VIX", "US"),
    # Europe
    ("EU", "^STOXX", "STOXX Europe 600", "SXXP", "EU"),
    ("EU", "^STOXX50E", "EURO STOXX 50", "SX5E", "EU"),
    ("EU", "^FCHI", "CAC 40", "CAC", "FR"),
    ("EU", "^GDAXI", "DAX 40", "DAX", "DE"),
    ("EU", "^FTSE", "FTSE 100", "UKX", "GB"),
    ("EU", "^IBEX", "IBEX 35", "IBEX", "ES"),
    ("EU", "FTSEMIB.MI", "FTSE MIB", "FTSEMIB", "IT"),
    ("EU", "^SSMI", "SMI", "SMI", "CH"),
    ("EU", "^AEX", "AEX", "AEX", "NL"),
    # Asia-Pacific
    ("ASIA", "^N225", "Nikkei 225", "NKY", "JP"),
    ("ASIA", "1306.T", "TOPIX (NEXT FUNDS TOPIX ETF proxy, JPY)", "TPX*", "JP"),
    ("ASIA", "^HSI", "Hang Seng", "HSI", "HK"),
    ("ASIA", "000300.SS", "CSI 300", "CSI300", "CN"),
    ("ASIA", "000001.SS", "Shanghai Composite", "SHCOMP", "CN"),
    ("ASIA", "^KS11", "KOSPI", "KOSPI", "KR"),
    ("ASIA", "^NSEI", "Nifty 50", "NIFTY", "IN"),
    ("ASIA", "^AXJO", "S&P/ASX 200", "AS51", "AU"),
    ("ASIA", "^TWII", "Taiwan Weighted", "TWSE", "TW"),
    # Emerging & other
    ("EM", "^BVSP", "Bovespa", "IBOV", "BR"),
    ("EM", "^MXX", "S&P/BMV IPC", "MEXBOL", "MX"),
    ("EM", "XU100.IS", "BIST 100", "XU100", "TR"),
    ("EM", "^BSESN", "BSE Sensex", "SENSEX", "IN"),
    ("EM", "^JKSE", "Jakarta Composite", "JCI", "ID"),
    ("EM", "^MERV", "Merval", "MERVAL", "AR"),
    ("EM", "^TASI.SR", "Tadawul All Share", "TASI", "SA"),
    # Global benchmarks (MSCI)
    ("GLOBAL", "^990100-USD-STRD", "MSCI World", "MXWO", "WORLD"),
    ("GLOBAL", "^891800-USD-STRD", "MSCI Emerging Markets", "MXEF", "EM"),
    ("GLOBAL", "^892400-USD-STRD", "MSCI ACWI", "MXWD", "WORLD"),
]

# Fallbacks if an index symbol is not served by Yahoo (clearly labelled as proxies).
# Yahoo does not serve the TOPIX index itself; the TOPIX ETF (1306.T) tracks it and is labelled as a proxy.
INDEX_PROXIES = {
    "^990100-USD-STRD": ("URTH", "MSCI World (iShares URTH ETF proxy)"),
}
PROXY_NOTES = {"1306.T": "Yahoo Finance does not distribute the TOPIX index; the NEXT FUNDS TOPIX ETF (1306.T) "
                         "is shown as a proxy. Its level is the ETF price (JPY), not the index level."}

OVERVIEW_SNAPSHOT = [
    "^GSPC", "^IXIC", "^NDX", "^DJI", "^RUT", "^STOXX", "^STOXX50E", "^FCHI", "^GDAXI",
    "^FTSE", "^IBEX", "^SSMI", "^N225", "1306.T", "^HSI", "000300.SS", "^990100-USD-STRD", "^891800-USD-STRD",
]

# Equity index futures (for "how are markets opening")
FUTURES = [
    ("ES=F", "S&P 500 E-mini", "US"),
    ("NQ=F", "Nasdaq 100 E-mini", "US"),
    ("YM=F", "Dow E-mini", "US"),
    ("RTY=F", "Russell 2000 E-mini", "US"),
    ("NIY=F", "Nikkei 225 (CME, JPY)", "JP"),
]

# ----------------------------------------------------------------------------- FX
FX_MAJORS = ["EURUSD", "GBPUSD", "USDJPY", "USDCHF", "USDCAD", "AUDUSD", "NZDUSD"]
FX_CROSSES = ["EURGBP", "EURJPY", "EURCHF", "EURCAD", "EURAUD", "EURNOK", "EURSEK",
              "GBPJPY", "GBPCHF", "GBPAUD", "CHFJPY", "AUDJPY", "CADJPY", "AUDNZD", "EURNZD"]
FX_EM = ["USDCNY", "USDCNH", "USDINR", "USDBRL", "USDMXN", "USDZAR", "USDTRY",
         "EURPLN", "EURHUF", "EURCZK", "USDPLN", "USDHUF", "USDKRW", "USDSGD", "USDHKD", "EURTRY"]
STRENGTH_CCYS = ["EUR", "USD", "GBP", "JPY", "CHF", "AUD", "CAD", "NZD"]
DXY = "DX-Y.NYB"


def fx_symbol(pair: str) -> str:
    return f"{pair}=X"


def fx_pip(pair: str) -> float:
    quote = pair[3:]
    if quote in ("JPY", "HUF", "KRW", "INR"):
        return 0.01
    return 0.0001


def strength_pairs() -> list[str]:
    """All 28 pairs among the 8 strength currencies, in market convention order."""
    order = ["EUR", "GBP", "AUD", "NZD", "USD", "CAD", "CHF", "JPY"]  # market priority
    out = []
    for i, a in enumerate(order):
        for b in order[i + 1:]:
            out.append(a + b)
    return out


# ----------------------------------------------------------------------------- commodities
# symbol, name, group, unit, currency, note
COMMODITIES = [
    ("BZ=F", "Brent Crude", "Energy", "USD/bbl", "USD", "ICE Brent front-month future"),
    ("CL=F", "WTI Crude", "Energy", "USD/bbl", "USD", "NYMEX WTI front-month future"),
    ("NG=F", "Natural Gas (Henry Hub)", "Energy", "USD/MMBtu", "USD", "NYMEX front-month future"),
    ("TTF=F", "European Gas (Dutch TTF)", "Energy", "EUR/MWh", "EUR", "ICE Endex TTF front-month future"),
    ("RB=F", "Gasoline (RBOB)", "Energy", "USD/gal", "USD", "NYMEX RBOB front-month future"),
    ("HO=F", "Heating Oil (ULSD)", "Energy", "USD/gal", "USD", "NYMEX NY Harbor ULSD future"),
    ("GC=F", "Gold", "Precious Metals", "USD/oz t", "USD", "COMEX front-month future"),
    ("SI=F", "Silver", "Precious Metals", "USD/oz t", "USD", "COMEX front-month future"),
    ("PL=F", "Platinum", "Precious Metals", "USD/oz t", "USD", "NYMEX front-month future"),
    ("PA=F", "Palladium", "Precious Metals", "USD/oz t", "USD", "NYMEX front-month future"),
    ("HG=F", "Copper", "Industrial Metals", "USD/lb", "USD", "COMEX front-month future"),
    ("ALI=F", "Aluminium", "Industrial Metals", "USD/t", "USD", "COMEX aluminium future"),
    ("ZW=F", "Wheat (CBOT SRW)", "Agriculture", "USc/bu", "USD", "CBOT front-month future"),
    ("ZC=F", "Corn", "Agriculture", "USc/bu", "USD", "CBOT front-month future"),
    ("ZS=F", "Soybeans", "Agriculture", "USc/bu", "USD", "CBOT front-month future"),
    ("KC=F", "Coffee (Arabica)", "Agriculture", "USc/lb", "USD", "ICE US front-month future"),
    ("CC=F", "Cocoa", "Agriculture", "USD/t", "USD", "ICE US front-month future"),
    ("SB=F", "Sugar No. 11", "Agriculture", "USc/lb", "USD", "ICE US front-month future"),
    ("CT=F", "Cotton", "Agriculture", "USc/lb", "USD", "ICE US front-month future"),
]

# Monthly benchmark prices (IMF Primary Commodity Prices via FRED) for metals without a free
# daily futures feed.
MONTHLY_COMMODITIES = [
    ("PNICKUSDM", "Nickel", "Industrial Metals", "USD/t", "IMF primary commodity price (LME-based), monthly average"),
    ("PZINCUSDM", "Zinc", "Industrial Metals", "USD/t", "IMF primary commodity price (LME-based), monthly average"),
    ("PALUMUSDM", "Aluminium (LME, monthly)", "Industrial Metals", "USD/t", "IMF primary commodity price, monthly average"),
    ("PCOPPUSDM", "Copper (LME, monthly)", "Industrial Metals", "USD/t", "IMF primary commodity price, monthly average"),
]

# ----------------------------------------------------------------------------- crypto
CRYPTO = [
    ("BTC-USD", "bitcoin", "Bitcoin"), ("ETH-USD", "ethereum", "Ethereum"),
    ("SOL-USD", "solana", "Solana"), ("XRP-USD", "ripple", "XRP"),
    ("BNB-USD", "binancecoin", "BNB"), ("DOGE-USD", "dogecoin", "Dogecoin"),
    ("ADA-USD", "cardano", "Cardano"), ("TRX-USD", "tron", "TRON"),
    ("AVAX-USD", "avalanche-2", "Avalanche"), ("LINK-USD", "chainlink", "Chainlink"),
    ("DOT-USD", "polkadot", "Polkadot"), ("LTC-USD", "litecoin", "Litecoin"),
]

# ----------------------------------------------------------------------------- volatility
VOL = [
    ("^VIX", "VIX (S&P 500 30d implied vol)", "Equity", "Cboe"),
    ("^VIX9D", "VIX 9-day", "Equity term structure", "Cboe"),
    ("^VIX3M", "VIX 3-month", "Equity term structure", "Cboe"),
    ("^VIX6M", "VIX 6-month", "Equity term structure", "Cboe"),
    ("^VIX1Y", "VIX 1-year", "Equity term structure", "Cboe"),
    ("^VVIX", "VVIX (vol of VIX)", "Equity", "Cboe"),
    ("^VXN", "Nasdaq 100 Volatility (VXN)", "Equity", "Cboe"),
    ("^SKEW", "Cboe SKEW Index", "Skew", "Cboe"),
    ("^MOVE", "ICE BofA MOVE (UST implied vol)", "Rates", "ICE"),
    ("^OVX", "Crude Oil Volatility (OVX)", "Commodities", "Cboe"),
    ("^GVZ", "Gold Volatility (GVZ)", "Commodities", "Cboe"),
]
VIX_TERM = [("^VIX9D", 9), ("^VIX", 30), ("^VIX3M", 91), ("^VIX6M", 182), ("^VIX1Y", 365)]

# ----------------------------------------------------------------------------- rates (Yahoo intraday)
RATES_INTRADAY = [
    ("^IRX", "US 13-week T-bill", "US", 0.25),
    ("2YY=F", "US 2Y yield (CME micro yield future)", "US", 2),
    ("^FVX", "US 5Y Treasury yield", "US", 5),
    ("^TNX", "US 10Y Treasury yield", "US", 10),
    ("^TYX", "US 30Y Treasury yield", "US", 30),
]

# ----------------------------------------------------------------------------- stocks
# symbol, name, sector, region
STOCKS = [
    # US – Technology
    ("AAPL", "Apple", "Technology", "US"), ("MSFT", "Microsoft", "Technology", "US"),
    ("NVDA", "NVIDIA", "Technology", "US"), ("AVGO", "Broadcom", "Technology", "US"),
    ("ORCL", "Oracle", "Technology", "US"), ("CRM", "Salesforce", "Technology", "US"),
    ("AMD", "Advanced Micro Devices", "Technology", "US"), ("ADBE", "Adobe", "Technology", "US"),
    ("INTC", "Intel", "Technology", "US"), ("CSCO", "Cisco", "Technology", "US"),
    ("IBM", "IBM", "Technology", "US"), ("QCOM", "Qualcomm", "Technology", "US"),
    ("PLTR", "Palantir", "Technology", "US"), ("MU", "Micron", "Technology", "US"),
    # US – Communication / Consumer
    ("GOOGL", "Alphabet A", "Communication Services", "US"), ("META", "Meta Platforms", "Communication Services", "US"),
    ("NFLX", "Netflix", "Communication Services", "US"), ("DIS", "Walt Disney", "Communication Services", "US"),
    ("TMUS", "T-Mobile US", "Communication Services", "US"), ("VZ", "Verizon", "Communication Services", "US"),
    ("AMZN", "Amazon", "Consumer Discretionary", "US"), ("TSLA", "Tesla", "Consumer Discretionary", "US"),
    ("HD", "Home Depot", "Consumer Discretionary", "US"), ("MCD", "McDonald's", "Consumer Discretionary", "US"),
    ("NKE", "Nike", "Consumer Discretionary", "US"), ("SBUX", "Starbucks", "Consumer Discretionary", "US"),
    ("WMT", "Walmart", "Consumer Staples", "US"), ("PG", "Procter & Gamble", "Consumer Staples", "US"),
    ("KO", "Coca-Cola", "Consumer Staples", "US"), ("PEP", "PepsiCo", "Consumer Staples", "US"),
    ("COST", "Costco", "Consumer Staples", "US"),
    # US – Financials
    ("JPM", "JPMorgan Chase", "Financials", "US"), ("BAC", "Bank of America", "Financials", "US"),
    ("GS", "Goldman Sachs", "Financials", "US"), ("MS", "Morgan Stanley", "Financials", "US"),
    ("C", "Citigroup", "Financials", "US"), ("WFC", "Wells Fargo", "Financials", "US"),
    ("BRK-B", "Berkshire Hathaway B", "Financials", "US"), ("V", "Visa", "Financials", "US"),
    ("MA", "Mastercard", "Financials", "US"), ("BLK", "BlackRock", "Financials", "US"),
    ("BX", "Blackstone", "Financials", "US"), ("KKR", "KKR & Co", "Financials", "US"),
    ("SCHW", "Charles Schwab", "Financials", "US"),
    # US – Healthcare
    ("LLY", "Eli Lilly", "Healthcare", "US"), ("UNH", "UnitedHealth", "Healthcare", "US"),
    ("JNJ", "Johnson & Johnson", "Healthcare", "US"), ("MRK", "Merck & Co", "Healthcare", "US"),
    ("ABBV", "AbbVie", "Healthcare", "US"), ("PFE", "Pfizer", "Healthcare", "US"),
    ("TMO", "Thermo Fisher", "Healthcare", "US"),
    # US – Industrials / Energy / Utilities / Materials / Real Estate
    ("GE", "GE Aerospace", "Industrials", "US"), ("CAT", "Caterpillar", "Industrials", "US"),
    ("BA", "Boeing", "Industrials", "US"), ("RTX", "RTX", "Industrials", "US"),
    ("HON", "Honeywell", "Industrials", "US"), ("UPS", "UPS", "Industrials", "US"),
    ("XOM", "Exxon Mobil", "Energy", "US"), ("CVX", "Chevron", "Energy", "US"),
    ("COP", "ConocoPhillips", "Energy", "US"),
    ("NEE", "NextEra Energy", "Utilities", "US"), ("DUK", "Duke Energy", "Utilities", "US"),
    ("SO", "Southern Co", "Utilities", "US"),
    ("LIN", "Linde", "Materials", "US"), ("FCX", "Freeport-McMoRan", "Materials", "US"),
    ("NEM", "Newmont", "Materials", "US"),
    ("PLD", "Prologis", "Real Estate", "US"), ("AMT", "American Tower", "Real Estate", "US"),
    ("EQIX", "Equinix", "Real Estate", "US"),
    # Europe
    ("ASML.AS", "ASML", "Technology", "EU"), ("SAP.DE", "SAP", "Technology", "EU"),
    ("IFX.DE", "Infineon", "Technology", "EU"), ("CAP.PA", "Capgemini", "Technology", "EU"),
    ("MC.PA", "LVMH", "Consumer Discretionary", "EU"), ("RMS.PA", "Hermès", "Consumer Discretionary", "EU"),
    ("KER.PA", "Kering", "Consumer Discretionary", "EU"), ("OR.PA", "L'Oréal", "Consumer Staples", "EU"),
    ("RACE.MI", "Ferrari", "Consumer Discretionary", "EU"), ("MBG.DE", "Mercedes-Benz", "Consumer Discretionary", "EU"),
    ("VOW3.DE", "Volkswagen", "Consumer Discretionary", "EU"), ("STLAM.MI", "Stellantis", "Consumer Discretionary", "EU"),
    ("NESN.SW", "Nestlé", "Consumer Staples", "EU"), ("ULVR.L", "Unilever", "Consumer Staples", "EU"),
    ("BN.PA", "Danone", "Consumer Staples", "EU"), ("ABI.BR", "AB InBev", "Consumer Staples", "EU"),
    ("NOVN.SW", "Novartis", "Healthcare", "EU"), ("ROG.SW", "Roche", "Healthcare", "EU"),
    ("NOVO-B.CO", "Novo Nordisk", "Healthcare", "EU"), ("AZN.L", "AstraZeneca", "Healthcare", "EU"),
    ("SAN.PA", "Sanofi", "Healthcare", "EU"),
    ("BNP.PA", "BNP Paribas", "Financials", "EU"), ("GLE.PA", "Société Générale", "Financials", "EU"),
    ("ACA.PA", "Crédit Agricole", "Financials", "EU"), ("SAN.MC", "Banco Santander", "Financials", "EU"),
    ("BBVA.MC", "BBVA", "Financials", "EU"), ("ISP.MI", "Intesa Sanpaolo", "Financials", "EU"),
    ("UCG.MI", "UniCredit", "Financials", "EU"), ("DBK.DE", "Deutsche Bank", "Financials", "EU"),
    ("HSBA.L", "HSBC", "Financials", "EU"), ("BARC.L", "Barclays", "Financials", "EU"),
    ("UBSG.SW", "UBS", "Financials", "EU"), ("ALV.DE", "Allianz", "Financials", "EU"),
    ("CS.PA", "AXA", "Financials", "EU"),
    ("AIR.PA", "Airbus", "Industrials", "EU"), ("SIE.DE", "Siemens", "Industrials", "EU"),
    ("SU.PA", "Schneider Electric", "Industrials", "EU"), ("SAF.PA", "Safran", "Industrials", "EU"),
    ("RHM.DE", "Rheinmetall", "Industrials", "EU"),
    ("TTE.PA", "TotalEnergies", "Energy", "EU"), ("SHEL.L", "Shell", "Energy", "EU"),
    ("BP.L", "BP", "Energy", "EU"), ("ENI.MI", "Eni", "Energy", "EU"),
    ("IBE.MC", "Iberdrola", "Utilities", "EU"), ("ENEL.MI", "Enel", "Utilities", "EU"),
    ("ENGI.PA", "Engie", "Utilities", "EU"),
    ("AI.PA", "Air Liquide", "Materials", "EU"), ("BAS.DE", "BASF", "Materials", "EU"),
    ("RIO.L", "Rio Tinto", "Materials", "EU"),
    ("DTE.DE", "Deutsche Telekom", "Communication Services", "EU"), ("ORA.PA", "Orange", "Communication Services", "EU"),
    ("VNA.DE", "Vonovia", "Real Estate", "EU"), ("URW.PA", "Unibail-Rodamco-Westfield", "Real Estate", "EU"),
    # Asia
    ("7203.T", "Toyota Motor", "Consumer Discretionary", "ASIA"), ("6758.T", "Sony Group", "Technology", "ASIA"),
    ("8306.T", "Mitsubishi UFJ", "Financials", "ASIA"), ("9984.T", "SoftBank Group", "Communication Services", "ASIA"),
    ("6861.T", "Keyence", "Technology", "ASIA"), ("8035.T", "Tokyo Electron", "Technology", "ASIA"),
    ("2330.TW", "TSMC", "Technology", "ASIA"), ("005930.KS", "Samsung Electronics", "Technology", "ASIA"),
    ("000660.KS", "SK Hynix", "Technology", "ASIA"),
    ("0700.HK", "Tencent", "Communication Services", "ASIA"), ("9988.HK", "Alibaba", "Consumer Discretionary", "ASIA"),
    ("1299.HK", "AIA Group", "Financials", "ASIA"), ("0005.HK", "HSBC (HK)", "Financials", "ASIA"),
    ("1398.HK", "ICBC", "Financials", "ASIA"), ("3690.HK", "Meituan", "Consumer Discretionary", "ASIA"),
    ("1211.HK", "BYD", "Consumer Discretionary", "ASIA"),
    ("600519.SS", "Kweichow Moutai", "Consumer Staples", "ASIA"), ("300750.SZ", "CATL", "Industrials", "ASIA"),
    ("BHP.AX", "BHP Group", "Materials", "ASIA"), ("CBA.AX", "Commonwealth Bank", "Financials", "ASIA"),
    ("D05.SI", "DBS Group", "Financials", "ASIA"),
    # Emerging markets
    ("RELIANCE.NS", "Reliance Industries", "Energy", "EM"), ("HDFCBANK.NS", "HDFC Bank", "Financials", "EM"),
    ("INFY.NS", "Infosys", "Technology", "EM"), ("TCS.NS", "Tata Consultancy", "Technology", "EM"),
    ("VALE3.SA", "Vale", "Materials", "EM"), ("PETR4.SA", "Petrobras", "Energy", "EM"),
    ("ITUB4.SA", "Itaú Unibanco", "Financials", "EM"), ("2222.SR", "Saudi Aramco", "Energy", "EM"),
    ("NPN.JO", "Naspers", "Communication Services", "EM"), ("WALMEX.MX", "Walmart de México", "Consumer Staples", "EM"),
    ("AMXB.MX", "América Movil", "Communication Services", "EM"), ("MELI", "MercadoLibre", "Consumer Discretionary", "EM"),
]

SECTORS = ["Technology", "Financials", "Healthcare", "Industrials", "Consumer Discretionary",
           "Consumer Staples", "Energy", "Utilities", "Materials", "Real Estate",
           "Communication Services"]

# US sector ETFs (SPDR) for sector performance
SECTOR_ETFS = [
    ("XLK", "Technology"), ("XLF", "Financials"), ("XLV", "Healthcare"), ("XLI", "Industrials"),
    ("XLY", "Consumer Discretionary"), ("XLP", "Consumer Staples"), ("XLE", "Energy"),
    ("XLU", "Utilities"), ("XLB", "Materials"), ("XLRE", "Real Estate"), ("XLC", "Communication Services"),
]

# FX used to convert market capitalisations to USD: currency -> (Yahoo symbol, multiply?)
# multiply=True  : value_ccy * rate  (rate quoted as CCYUSD)
# multiply=False : value_ccy / rate  (rate quoted as USDCCY)
FX_TO_USD = {
    "EUR": ("EURUSD=X", True), "GBP": ("GBPUSD=X", True), "GBp": ("GBPUSD=X", True), "AUD": ("AUDUSD=X", True),
    "CHF": ("USDCHF=X", False), "JPY": ("USDJPY=X", False), "KRW": ("USDKRW=X", False), "TWD": ("USDTWD=X", False),
    "HKD": ("USDHKD=X", False), "CNY": ("USDCNY=X", False), "INR": ("USDINR=X", False), "BRL": ("USDBRL=X", False),
    "SAR": ("USDSAR=X", False), "ZAR": ("USDZAR=X", False), "ZAc": ("USDZAR=X", False), "MXN": ("USDMXN=X", False),
    "DKK": ("USDDKK=X", False), "SGD": ("USDSGD=X", False), "SEK": ("USDSEK=X", False), "NOK": ("USDNOK=X", False),
}

# Default watchlists created on first launch
DEFAULT_WATCHLISTS = {
    "Morning Core": ["^GSPC", "^STOXX50E", "^FCHI", "^N225", "EURUSD=X", "USDJPY=X", "^TNX",
                     "GC=F", "BZ=F", "BTC-USD", "^VIX"],
    "French Equities": ["MC.PA", "TTE.PA", "AIR.PA", "BNP.PA", "SAN.PA", "OR.PA", "SU.PA", "AI.PA"],
}


def all_names() -> dict[str, dict]:
    """symbol -> metadata used by search and quote enrichment."""
    out: dict[str, dict] = {}
    for region, sym, name, short, cc in INDICES:
        out[sym] = {"symbol": sym, "name": name, "short": short, "asset_class": "index",
                    "region": region, "country": cc}
    for sym, name, cc in FUTURES:
        out[sym] = {"symbol": sym, "name": name, "asset_class": "future", "country": cc}
    for p in FX_MAJORS + FX_CROSSES + FX_EM + strength_pairs():
        s = fx_symbol(p)
        out.setdefault(s, {"symbol": s, "name": f"{p[:3]}/{p[3:]}", "asset_class": "fx",
                           "pair": p, "pip": fx_pip(p)})
    out[DXY] = {"symbol": DXY, "name": "US Dollar Index (DXY)", "asset_class": "fx"}
    for sym, name, group, unit, ccy, note in COMMODITIES:
        out[sym] = {"symbol": sym, "name": name, "asset_class": "commodity", "group": group,
                    "unit": unit, "currency": ccy, "note": note}
    for sym, cg, name in CRYPTO:
        out[sym] = {"symbol": sym, "name": name, "asset_class": "crypto", "coingecko_id": cg}
    for sym, name, group, src in VOL:
        out.setdefault(sym, {"symbol": sym, "name": name, "asset_class": "volatility", "group": group})
    for sym, name, cc, tenor in RATES_INTRADAY:
        out[sym] = {"symbol": sym, "name": name, "asset_class": "rate", "country": cc, "tenor": tenor}
    for sym, name, sector, region in STOCKS:
        out[sym] = {"symbol": sym, "name": name, "asset_class": "equity", "sector": sector,
                    "region": region}
    for sym, sector in SECTOR_ETFS:
        out[sym] = {"symbol": sym, "name": f"{sector} Select Sector SPDR", "asset_class": "etf",
                    "sector": sector}
    return out


NAMES = all_names()
