"""CoinGecko (crypto market data), Forex Factory weekly calendar feed, and RSS news feeds."""
from __future__ import annotations

import html
import re
import xml.etree.ElementTree as ET
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime

from .. import core
from ..config import COINGECKO_API_KEY

core.provider("coingecko", "CoinGecko API", "https://www.coingecko.com/en/api")
core.provider("forexfactory", "Forex Factory weekly calendar feed", "https://www.forexfactory.com/calendar")

# ------------------------------------------------------------------ CoinGecko


def _cg_headers():
    return {"x-cg-demo-api-key": COINGECKO_API_KEY} if COINGECKO_API_KEY else None


async def coingecko_markets(per_page: int = 25) -> list[dict]:
    return await core.http_get("https://api.coingecko.com/api/v3/coins/markets", provider_name="coingecko",
                               expect="json", headers=_cg_headers(), retries=1,
                               params={"vs_currency": "usd", "order": "market_cap_desc", "per_page": per_page,
                                       "page": 1, "sparkline": "true",
                                       "price_change_percentage": "1h,24h,7d,30d"})


async def coingecko_global() -> dict:
    j = await core.http_get("https://api.coingecko.com/api/v3/global", provider_name="coingecko",
                            expect="json", headers=_cg_headers(), retries=1)
    return j.get("data", {})


# ------------------------------------------------------------------ Forex Factory calendar

CCY_COUNTRY = {"USD": "US", "EUR": "EU", "GBP": "GB", "JPY": "JP", "CHF": "CH", "CAD": "CA",
               "AUD": "AU", "NZD": "NZ", "CNY": "CN", "All": "Global"}


async def ff_calendar(which: str = "thisweek") -> list[dict]:
    j = await core.http_get(f"https://nfs.faireconomy.media/ff_calendar_{which}.json",
                            provider_name="forexfactory", expect="json", retries=1)
    out = []
    for e in j or []:
        try:
            dt = datetime.fromisoformat(e["date"])
        except (KeyError, ValueError):
            continue
        impact = (e.get("impact") or "").lower()
        out.append({
            "id": f"ff:{e.get('country')}:{e.get('title')}:{e.get('date')}",
            "ts": int(dt.timestamp()),
            "datetime_utc": dt.astimezone(timezone.utc).isoformat(),
            "currency": e.get("country"),
            "country": CCY_COUNTRY.get(e.get("country", ""), e.get("country")),
            "title": e.get("title"),
            "impact": {"high": "high", "medium": "medium", "low": "low", "holiday": "holiday"}.get(impact, impact or "low"),
            "forecast": e.get("forecast") or None,
            "previous": e.get("previous") or None,
            "actual": e.get("actual") or None,
            "source": "Forex Factory feed",
        })
    return out


# ------------------------------------------------------------------ RSS news

FEEDS = [
    # (id, source, url, default asset class, base importance)
    ("cnbc_top", "CNBC", "https://www.cnbc.com/id/100003114/device/rss/rss.html", "markets", 2),
    ("cnbc_econ", "CNBC", "https://www.cnbc.com/id/20910258/device/rss/rss.html", "macro", 2),
    ("cnbc_finance", "CNBC", "https://www.cnbc.com/id/10000664/device/rss/rss.html", "banking", 2),
    ("cnbc_world", "CNBC", "https://www.cnbc.com/id/100727362/device/rss/rss.html", "geopolitics", 1),
    ("mw_top", "MarketWatch", "https://feeds.content.dowjones.io/public/rss/mw_topstories", "markets", 2),
    ("mw_pulse", "MarketWatch", "https://feeds.content.dowjones.io/public/rss/mw_marketpulse", "markets", 1),
    ("ft_markets", "Financial Times", "https://www.ft.com/markets?format=rss", "markets", 3),
    ("ft_economy", "Financial Times", "https://www.ft.com/global-economy?format=rss", "macro", 3),
    ("ft_companies", "Financial Times", "https://www.ft.com/companies?format=rss", "equities", 2),
    ("bbg_markets", "Bloomberg", "https://feeds.bloomberg.com/markets/news.rss", "markets", 3),
    ("bbg_econ", "Bloomberg", "https://feeds.bloomberg.com/economics/news.rss", "macro", 3),
    ("investing", "Investing.com", "https://www.investing.com/rss/news.rss", "markets", 1),
    ("investing_fx", "Investing.com", "https://www.investing.com/rss/news_1.rss", "fx", 1),
    ("investing_cmdty", "Investing.com", "https://www.investing.com/rss/news_11.rss", "commodities", 1),
    ("fed", "Federal Reserve", "https://www.federalreserve.gov/feeds/press_all.xml", "central_banks", 4),
    ("ecb", "ECB", "https://www.ecb.europa.eu/rss/press.html", "central_banks", 4),
    ("boe", "Bank of England", "https://www.bankofengland.co.uk/rss/news", "central_banks", 4),
    ("boj", "Bank of Japan", "https://www.boj.or.jp/en/rss/whatsnew.xml", "central_banks", 3),
    ("snb", "Swiss National Bank", "https://www.snb.ch/public/en/rss/pressrel", "central_banks", 3),
    ("fredblog", "FRED Blog (St. Louis Fed)", "https://fredblog.stlouisfed.org/feed/", "macro", 1),
    ("finma", "FINMA", "https://www.finma.ch/en/rss/news/", "regulation", 3),
    # Sources without a public RSS feed of their own: headlines + links from Google News public search feeds
    ("finews_en", "Finews", "https://news.google.com/rss/search?q=site:finews.com&hl=en-US&gl=US&ceid=US:en", "banking", 2),
    ("reuters_mkts", "Reuters", "https://news.google.com/rss/search?q=site:reuters.com+markets&hl=en-US&gl=US&ceid=US:en", "markets", 3),
    ("reuters_biz", "Reuters", "https://news.google.com/rss/search?q=site:reuters.com+business+economy&hl=en-US&gl=US&ceid=US:en", "macro", 3),
    ("swiss_banking", "Swiss finance (Google News)", "https://news.google.com/rss/search?q=Swiss+bank+OR+UBS+OR+%22Julius+Baer%22+OR+%22private+banking%22+OR+SNB+OR+FINMA&hl=en-US&gl=US&ceid=US:en", "banking", 1),
]

GOOGLE_NEWS_FEEDS = {"finews_en", "reuters_mkts", "reuters_biz", "swiss_banking"}
SOURCE_GROUP = {"Bloomberg": "Bloomberg", "Financial Times": "Financial Times", "Boursorama": "Boursorama", "Finews": "Finews",
                "Reuters": "Reuters", "CNBC": "CNBC", "MarketWatch": "MarketWatch", "Investing.com": "Investing.com",
                "Federal Reserve": "Official", "ECB": "Official", "Bank of England": "Official", "Bank of Japan": "Official",
                "Swiss National Bank": "Official", "FINMA": "Official", "FRED Blog (St. Louis Fed)": "Official",
                "Swiss finance (Google News)": "Other"}
REGION_OF = {"US": "Americas", "CA": "Americas", "BR": "Americas", "MX": "Americas", "EU": "Europe", "FR": "Europe", "DE": "Europe",
             "GB": "Europe", "IT": "Europe", "ES": "Europe", "CH": "Europe", "NL": "Europe", "JP": "Asia-Pacific", "CN": "Asia-Pacific",
             "HK": "Asia-Pacific", "KR": "Asia-Pacific", "IN": "Asia-Pacific", "AU": "Asia-Pacific", "SG": "Asia-Pacific",
             "ME": "Middle East & Africa"}

CB_SOURCES = {"Federal Reserve", "ECB", "Bank of England", "Bank of Japan", "Swiss National Bank"}

# keyword -> asset class tags (checked in order; an item can have several tags)
TAG_RULES = [
    ("central_banks", r"\b(fed|fomc|powell|warsh|ecb|lagarde|boe|bank of england|bailey|boj|bank of japan|ueda|snb|pboc|central bank|rate (cut|hike|decision)|monetary policy|policy rate)\b"),
    ("inflation", r"\b(inflation|cpi|pce|ppi|prices rise|deflation|hicp)\b"),
    ("fixed_income", r"\b(treasur(y|ies)|bond|bonds|yield|yields|gilt|bund|oat|btp|credit spread|debt sale|auction)\b"),
    ("fx", r"\b(dollar|euro|yen|sterling|pound|franc|yuan|renminbi|currency|currencies|forex|fx|dxy)\b"),
    ("commodities", r"\b(oil|crude|brent|wti|opec|gas|lng|gold|silver|copper|metal|metals|wheat|corn|soybean|coffee|cocoa|sugar|commodit)"),
    ("crypto", r"\b(bitcoin|crypto|ethereum|stablecoin|blockchain|solana|xrp|binance|coinbase)\b"),
    ("ma", r"\b(merger|acquisition|acquire[sd]?|takeover|buyout|deal to buy|bid for|m&a)\b"),
    ("private_equity", r"\b(private equity|blackstone|kkr|apollo|carlyle|buyout|private credit|lbo)\b"),
    ("banking", r"\b(bank|banks|banking|banque|lender|lenders|jpmorgan|goldman|morgan stanley|citi|hsbc|bnp|ubs|deutsche bank|capital requirements)\b"),
    ("wealth_management", r"\b(private bank|private banking|wealth manag|wealth manager|family office|julius b[aä]r|pictet|lombard odier|vontobel|efg|edmond de rothschild|vermögensverwalt|privatbank)"),
    ("asset_management", r"\b(asset manag|fund manager|funds? flows?|etf|hedge fund|pension fund|vermögensverwalter|fondsgesellschaft)"),
    ("regulation", r"\b(finma|regulator|regulation|regulatory|basel|capital rules|sec charges|fca|supervis|compliance|aufsicht|too big to fail)"),
    ("geopolitics", r"\b(war|tariff|tariffs|sanction|sanctions|election|ukraine|russia|china|israel|iran|geopolit|trade war|nato|military)\b"),
    ("equities", r"\b(stock|stocks|shares|equit|s&p|nasdaq|dow|earnings|ipo|cac|dax|ftse|nikkei|stoxx)\b"),
    ("macro", r"\b(gdp|jobs|payrolls|unemployment|recession|growth|pmi|retail sales|economy|economic)\b"),
]
COUNTRY_RULES = [
    ("US", r"\b(u\.s\.|us|america|american|fed|wall street|treasur|washington|nasdaq|s&p|dow)\b"),
    ("EU", r"\b(euro zone|eurozone|euro area|ecb|europe|european|eu|brussels)\b"),
    ("FR", r"\b(france|french|paris|cac)\b"), ("DE", r"\b(germany|german|berlin|bund|dax)\b"),
    ("GB", r"\b(uk|britain|british|london|bank of england|gilt|ftse|sterling)\b"),
    ("IT", r"\b(italy|italian|btp|rome)\b"), ("ES", r"\b(spain|spanish|madrid)\b"),
    ("CH", r"\b(switzerland|swiss|snb|finma|zurich|zürich|geneva|genf|gen[eè]ve|ubs|julius b[aä]r|vontobel|pictet|lombard odier|schweiz|suisse|franc suisse|smi)\b"), ("JP", r"\b(japan|japanese|tokyo|boj|yen|nikkei)\b"),
    ("CN", r"\b(china|chinese|beijing|pboc|yuan|shanghai|hong kong)\b"),
    ("ME", r"\b(saudi|opec|gulf|iran|israel|dubai|uae|qatar|africa)\b"),
]
HIGH_IMPACT = r"\b(rate decision|raises rates|cuts rates|hikes|emergency|default|crash|plunge|surge|record high|record low|recession|bankrupt|downgrade|war|sanctions|payrolls|cpi)\b"
_TAG_RE = [(t, re.compile(p, re.I)) for t, p in TAG_RULES]
_CTRY_RE = [(c, re.compile(p, re.I)) for c, p in COUNTRY_RULES]
_HIGH_RE = re.compile(HIGH_IMPACT, re.I)
_TAG_STRIP = re.compile(r"<[^>]+>")


def _text(el, *names):
    for n in names:
        x = el.find(n)
        if x is not None and (x.text or "").strip():
            return x.text.strip()
    return ""


def _parse_date(s: str) -> float | None:
    if not s:
        return None
    try:
        return parsedate_to_datetime(s).timestamp()
    except (TypeError, ValueError):
        pass
    try:
        return datetime.fromisoformat(s.replace("Z", "+00:00")).timestamp()
    except ValueError:
        return None


IMPACT_TEXT = {"high": "High — likely to move {a}", "medium": "Moderate — relevant for {a}", "low": "Low — background for {a}"}
TAG_LABEL = {"central_banks": "rates & FX", "inflation": "rates & FX", "fixed_income": "bonds", "fx": "currencies", "commodities": "commodities",
             "crypto": "crypto", "equities": "equities", "banking": "bank stocks", "geopolitics": "risk assets", "macro": "rates & equities",
             "markets": "equities", "ma": "single stocks", "private_equity": "private markets", "wealth_management": "Swiss banks",
             "asset_management": "asset managers", "regulation": "financials"}


_EN = set("the a an and of to in on for with at by from is are was were has have will as after over its it this that new says amid".split())
_FOREIGN = set("der die das und mit für ist nicht auf den dem des ein eine zu im von bei wird sich auch le la les des du et une un pour sur dans est avec au aux par que qui il elle pas plus nach über".split())


def looks_english(text: str) -> bool:
    """Keep the terminal in English: drop headlines that are clearly German/French."""
    words = re.findall(r"[a-zà-ÿäöüß]+", text.lower())
    if not words:
        return True
    foreign = sum(w in _FOREIGN for w in words)
    english = sum(w in _EN for w in words)
    accented = sum(1 for ch in text if ch in "äöüßéèêàçùâîôû")
    return not (foreign >= 2 and foreign > english) and not (accented >= 3 and english == 0)


def classify(title: str, summary: str, default: str, source: str, base_imp: int) -> dict:
    txt = f"{title} {summary}"
    tags = [t for t, rx in _TAG_RE if rx.search(txt)]
    if source in CB_SOURCES and "central_banks" not in tags:
        tags.insert(0, "central_banks")
    if not tags:
        tags = [default]
    countries = [c for c, rx in _CTRY_RE if rx.search(txt)]
    imp = base_imp + (2 if _HIGH_RE.search(title) else 0) + (1 if "central_banks" in tags else 0)
    importance = "high" if imp >= 5 else "medium" if imp >= 3 else "low"
    if source in ("Finews", "FINMA", "Swiss National Bank") and "CH" not in countries:
        countries.insert(0, "CH")
    regions = list(dict.fromkeys(REGION_OF[c] for c in countries if c in REGION_OF))
    assets = ", ".join(dict.fromkeys(TAG_LABEL.get(t, t) for t in tags[:3]))
    return {"tags": tags, "countries": countries, "regions": regions, "importance": importance,
            "impact": IMPACT_TEXT[importance].format(a=assets), "group": SOURCE_GROUP.get(source, "Other")}


def parse_feed(xml_text: str, feed_id: str, source: str, default: str, base_imp: int) -> list[dict]:
    try:
        root = ET.fromstring(xml_text.encode("utf-8") if isinstance(xml_text, str) else xml_text)
    except ET.ParseError:
        # some feeds contain stray entities; try a light cleanup
        cleaned = re.sub(r"&(?!amp;|lt;|gt;|quot;|apos;|#)", "&amp;", xml_text)
        root = ET.fromstring(cleaned.encode("utf-8"))
    items = root.findall(".//item")
    atom = False
    if not items:
        items = root.findall(".//{http://www.w3.org/2005/Atom}entry")
        atom = True
    out = []
    for it in items[:40]:
        if atom:
            title = _text(it, "{http://www.w3.org/2005/Atom}title")
            link_el = it.find("{http://www.w3.org/2005/Atom}link")
            link = link_el.get("href") if link_el is not None else ""
            ts = _parse_date(_text(it, "{http://www.w3.org/2005/Atom}updated", "{http://www.w3.org/2005/Atom}published"))
            summary = _text(it, "{http://www.w3.org/2005/Atom}summary")
        else:
            title = _text(it, "title")
            link = _text(it, "link", "guid")
            ts = _parse_date(_text(it, "pubDate", "{http://purl.org/dc/elements/1.1/}date"))
            summary = _text(it, "description")
        title = html.unescape(_TAG_STRIP.sub("", title)).strip()
        summary = html.unescape(_TAG_STRIP.sub("", summary)).strip()
        if feed_id in GOOGLE_NEWS_FEEDS:
            publisher = _text(it, "source")
            if " - " in title:
                title, _, pub2 = title.rpartition(" - ")
                publisher = publisher or pub2
            summary = ""
            if source == "Swiss finance (Google News)" and publisher:
                source_label = publisher
            else:
                source_label = source
        else:
            source_label = source
        if not title or not link or not looks_english(f"{title} {summary}"):
            continue
        c = classify(title, summary, default, source, base_imp)
        if feed_id in GOOGLE_NEWS_FEEDS:
            c["via"] = "Google News"
        out.append({"id": f"{feed_id}:{link}", "title": title, "link": link, "source": source_label,
                    "feed": feed_id, "ts": ts, "summary": summary[:280], **c})
    return out


async def fetch_feed(feed) -> list[dict]:
    fid, source, url, default, imp = feed
    text = await core.http_get(url, provider_name="news", retries=0, timeout=15)
    return parse_feed(text, fid, source, default, imp)
