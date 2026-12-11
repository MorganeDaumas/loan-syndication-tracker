"""Fixed income: sovereign curves, spreads, credit, policy rates."""
from __future__ import annotations

from datetime import date, timedelta

from .. import core
from ..providers import fred, official as O
from .store import store

DAY = 86400


def _nearest_before(series: list[tuple[str, float]], target: str) -> tuple[str, float] | None:
    best = None
    for d, v in series:
        if d <= target:
            best = (d, v)
        else:
            break
    return best


def _curve_snapshots(by_tenor: dict[float, list[tuple[str, float]]]) -> dict:
    """Given tenor -> daily series (ascending), build current / prev day / 1M / 1Y curves."""
    all_dates = sorted({d for s in by_tenor.values() for d, _ in s})
    if not all_dates:
        return {}
    latest = all_dates[-1]
    prev = all_dates[-2] if len(all_dates) > 1 else None
    ld = date.fromisoformat(latest)
    targets = {"current": latest, "prev_day": prev,
               "prev_month": (ld - timedelta(days=30)).isoformat(),
               "prev_year": (ld - timedelta(days=365)).isoformat()}
    out = {}
    for label, tgt in targets.items():
        if not tgt:
            continue
        pts = []
        used = None
        for tenor, s in sorted(by_tenor.items()):
            nb = _nearest_before(s, tgt)
            if nb:
                pts.append({"tenor": tenor, "yield": nb[1]})
                used = max(used or nb[0], nb[0])
        if pts:
            out[label] = {"date": used, "points": pts}
    return out


# ------------------------------------------------------------------- United States

async def us_curve() -> dict:
    async def fetch():
        y = date.today().year
        rows = await O.treasury_par_curve(y)
        try:
            rows += await O.treasury_par_curve(y - 1)
        except core.ProviderError:
            pass
        by: dict[float, list] = {}
        for r in sorted(rows, key=lambda r: r["date"]):
            for t, v in r["tenors"].items():
                by.setdefault(round(t, 4), []).append((r["date"], v))
        return {"snapshots": _curve_snapshots(by),
                "series": {str(t): s[-300:] for t, s in by.items() if t in (2, 5, 10, 30, 0.25)}}
    e = await core.cached("curve:US", 900, fetch, persist=True)
    return core.envelope(e, country="US", name="US Treasury par yield curve",
                         source="U.S. Department of the Treasury – Daily Par Yield Curve Rates",
                         source_url="https://home.treasury.gov/policy-issues/financing-the-government/interest-rate-statistics",
                         frequency="Daily (end of day, ~6pm ET)", status="End-of-day")


# ------------------------------------------------------------------- Germany

async def de_curve() -> dict:
    async def fetch():
        start = (date.today() - timedelta(days=400)).isoformat()
        by = await O.bundesbank_curve(start)
        return {"snapshots": _curve_snapshots({float(k): v for k, v in by.items()}),
                "series": {str(k): v[-300:] for k, v in by.items() if k in (2, 5, 10, 30)}}
    e = await core.cached("curve:DE", 900, fetch, persist=True)
    return core.envelope(e, country="DE", name="German Federal securities (Bund) yield curve",
                         source="Deutsche Bundesbank – yields derived from the term structure (listed Federal securities)",
                         source_url="https://www.bundesbank.de/en/statistics/money-and-capital-markets/interest-rates-and-yields",
                         frequency="Daily (published around noon CET for the prior/same day)", status="End-of-day")


# ------------------------------------------------------------------- United Kingdom

BOE_CURVE = {"IUDSNPY": 5, "IUDMNPY": 10, "IUDLNPY": 20}


async def uk_curve() -> dict:
    async def fetch():
        res = await O.boe(list(BOE_CURVE) + ["IUDBEDR", "IUDSOIA"], date.today() - timedelta(days=400))
        by = {float(t): res.get(code, []) for code, t in BOE_CURVE.items()}
        return {"snapshots": _curve_snapshots(by),
                "series": {"5": by[5.0][-300:], "10": by[10.0][-300:], "20": by[20.0][-300:]},
                "bank_rate": res.get("IUDBEDR", [])[-400:], "sonia": res.get("IUDSOIA", [])[-60:]}
    e = await core.cached("curve:GB", 900, fetch, persist=True)
    return core.envelope(e, country="GB", name="UK gilt nominal par yields (5Y / 10Y / 20Y)",
                         source="Bank of England – Statistical Interactive Database (IUDSNPY, IUDMNPY, IUDLNPY)",
                         source_url="https://www.bankofengland.co.uk/statistics/yield-curves",
                         frequency="Daily (published next business day)", status="End-of-day",
                         note="The BoE database publishes daily par yields at 5, 10 and 20 years only; "
                              "a full gilt curve (incl. 2Y/30Y) requires the BoE yield-curve archive or a paid feed.")


# ------------------------------------------------------------------- Euro area (ECB curves)

ECB_TENORS = {"SR_3M": 0.25, "SR_1Y": 1, "SR_2Y": 2, "SR_3Y": 3, "SR_5Y": 5, "SR_7Y": 7, "SR_10Y": 10,
              "SR_15Y": 15, "SR_20Y": 20, "SR_30Y": 30}


async def ea_curve(kind: str = "A") -> dict:
    """kind A = AAA-rated euro area central government bonds, C = all euro area central government bonds."""
    async def fetch():
        key = f"B.U2.EUR.4F.G_N_{kind}.SV_C_YM." + "+".join(ECB_TENORS)
        res = await O.ecb("YC", key, start=(date.today() - timedelta(days=400)).isoformat())
        by = {}
        for k, s in res.items():
            code = k.split(".")[-1]
            if code in ECB_TENORS:
                by[float(ECB_TENORS[code])] = s
        return {"snapshots": _curve_snapshots(by),
                "series": {str(int(t) if t >= 1 else t): s[-300:] for t, s in by.items() if t in (2, 10)}}
    e = await core.cached(f"curve:EA{kind}", 1800, fetch, persist=True)
    nm = "Euro area AAA government yield curve" if kind == "A" else "Euro area all-issuer government yield curve"
    return core.envelope(e, country="EA", name=nm,
                         source="ECB Data Portal – YC dataset (Svensson spot rates)",
                         source_url="https://data.ecb.europa.eu/data/datasets/YC",
                         frequency="Daily (TARGET business days, published next day)", status="End-of-day")


# ------------------------------------------------------------------- 10Y benchmarks by country (monthly, ECB)

IRS_COUNTRIES = ["DE", "FR", "IT", "ES", "NL", "BE", "AT", "PT", "GR", "IE", "FI"]


async def euro_10y_monthly() -> dict:
    async def fetch():
        key = "M." + "+".join(IRS_COUNTRIES) + ".L.L40.CI.0000.EUR.N.Z"
        res = await O.ecb("IRS", key, start="2005-01")
        out = {}
        for k, s in res.items():
            cc = k.split(".")[2]
            out[cc] = [(f"{d}-01", v) for d, v in s]
        return out
    e = await core.cached("irs:10y", 6 * 3600, fetch, persist=True)
    return core.envelope(e, source="ECB – long-term interest rates for convergence purposes (10Y)",
                         source_url="https://data.ecb.europa.eu/data/datasets/IRS", frequency="Monthly average",
                         status="Monthly")


# ------------------------------------------------------------------- credit spreads (FRED / ICE BofA)

CREDIT = [("BAMLC0A0CM", "US Investment Grade OAS", "US IG"),
          ("BAMLH0A0HYM2", "US High Yield OAS", "US HY"),
          ("BAMLC0A4CBBB", "US BBB OAS", "US BBB"),
          ("BAMLHE00EHYIOAS", "Euro High Yield OAS", "EUR HY"),
          ("BAMLEMCBPIOAS", "EM Corporate OAS", "EM Corp")]


async def credit() -> dict:
    async def fetch():
        start = (date.today() - timedelta(days=760)).isoformat()
        res = await fred.observations([c[0] for c in CREDIT], start=start)
        out = []
        for sid, name, short in CREDIT:
            s = res.get(sid, [])
            if not s:
                continue
            last = s[-1]
            prev = s[-2] if len(s) > 1 else None
            m1 = _nearest_before(s, (date.fromisoformat(last[0]) - timedelta(days=30)).isoformat())
            out.append({"id": sid, "name": name, "short": short, "date": last[0], "value": last[1],
                        "chg_1d_bp": (last[1] - prev[1]) * 100 if prev else None,
                        "chg_1m_bp": (last[1] - m1[1]) * 100 if m1 else None,
                        "series": s[-520:]})
        return out
    e = await core.cached("credit", 1800, fetch, persist=True)
    return core.envelope(e, source="ICE BofA option-adjusted spreads via FRED", unit="%",
                         source_url="https://fred.stlouisfed.org/categories/32348", frequency="Daily (1-day lag)",
                         status="End-of-day")


# ------------------------------------------------------------------- policy rates

def _last_change(s: list[tuple[str, float]]) -> dict | None:
    if not s:
        return None
    cur = s[-1][1]
    for i in range(len(s) - 1, 0, -1):
        if abs(s[i - 1][1] - cur) > 1e-9:
            return {"date": s[i][0], "from": s[i - 1][1], "to": cur, "bp": round((cur - s[i - 1][1]) * 100)}
    return None


async def policy_rates() -> dict:
    async def fetch():
        out = {}
        errors = {}
        start = (date.today() - timedelta(days=3 * 365)).isoformat()
        # Fed
        try:
            r = await fred.observations(["DFEDTARU", "DFEDTARL", "DFF"], start=start)
            up, lo, eff = r.get("DFEDTARU", []), r.get("DFEDTARL", []), r.get("DFF", [])
            if up:
                out["FED"] = {"rate": up[-1][1], "lower": lo[-1][1] if lo else None, "date": up[-1][0],
                              "label": "Fed funds target range", "effective": eff[-1][1] if eff else None,
                              "last_change": _last_change(up), "series": up[-800:],
                              "source": "FRED (DFEDTARU/DFEDTARL, DFF)"}
        except core.ProviderError as e:
            errors["FED"] = str(e)
        # ECB
        try:
            r = await O.ecb("FM", "D.U2.EUR.4F.KR.DFR+MRR_FR+MLFR.LEV", start=start)
            dfr = next((v for k, v in r.items() if ".DFR." in k), [])
            mro = next((v for k, v in r.items() if ".MRR_FR." in k), [])
            mlf = next((v for k, v in r.items() if ".MLFR." in k), [])
            if dfr:
                out["ECB"] = {"rate": dfr[-1][1], "date": dfr[-1][0], "label": "Deposit facility rate",
                              "mro": mro[-1][1] if mro else None, "mlf": mlf[-1][1] if mlf else None,
                              "last_change": _last_change(dfr), "series": dfr[-800:],
                              "source": "ECB Data Portal (FM.D.U2.EUR.4F.KR.*)"}
            est = await O.ecb("EST", "B.EU000A2X2A25.WT", last_n=5)
            s = next(iter(est.values()), [])
            if s and "ECB" in out:
                out["ECB"]["estr"] = s[-1][1]
        except core.ProviderError as e:
            errors["ECB"] = str(e)
        # BoE
        try:
            r = await O.boe(["IUDBEDR", "IUDSOIA"], date.today() - timedelta(days=3 * 365))
            br = r.get("IUDBEDR", [])
            if br:
                out["BOE"] = {"rate": br[-1][1], "date": br[-1][0], "label": "Bank Rate",
                              "sonia": (r.get("IUDSOIA") or [(None, None)])[-1][1],
                              "last_change": _last_change(br), "series": br[-800:],
                              "source": "Bank of England IADB (IUDBEDR, IUDSOIA)"}
        except core.ProviderError as e:
            errors["BOE"] = str(e)
        # SNB
        try:
            s = await O.snb_policy_rate()
            if s:
                out["SNB"] = {"rate": s[-1][1], "date": s[-1][0], "label": "SNB policy rate",
                              "last_change": _last_change(s), "series": s[-800:],
                              "source": "SNB data portal (snbgwdzid)"}
        except core.ProviderError as e:
            errors["SNB"] = str(e)
        # BoJ: overnight call rate (BoJ operating target), monthly average – OECD KEI
        try:
            r = await O.oecd(O.OECD_KEI, "JPN.M.IRSTCI.PA._Z._Z._Z", "2015-01")
            s_ = next(iter(r.values()), [])
            if s_:
                out["BOJ"] = {"rate": s_[-1][1], "date": s_[-1][0], "label": "Overnight call rate (monthly avg, OECD)",
                              "series": s_, "source": "OECD Key Economic Indicators (JPN IRSTCI)"}
        except core.ProviderError as e:
            errors["BOJ"] = str(e)
        return {"rates": out, "errors": errors}
    e = await core.cached("policy_rates:v2", 600, fetch, persist=True)
    return core.envelope(e, frequency="Daily / on decision", status="Official")


# ------------------------------------------------------------------- spreads

async def spreads() -> dict:
    us = (await us_curve()).get("data") or {}
    de = (await de_curve()).get("data") or {}
    irs = (await euro_10y_monthly()).get("data") or {}
    out = []

    def mk_daily(name, a, b, source, freq="Daily"):
        da, db_ = dict(a), dict(b)
        common = sorted(set(da) & set(db_))
        s = [(d, (da[d] - db_[d]) * 100) for d in common]
        if not s:
            return
        last = s[-1]
        prev = s[-2] if len(s) > 1 else None
        m1 = _nearest_before(s, (date.fromisoformat(last[0]) - timedelta(days=30)).isoformat())
        out.append({"name": name, "date": last[0], "bp": last[1],
                    "chg_1d": last[1] - prev[1] if prev else None,
                    "chg_1m": last[1] - m1[1] if m1 else None, "series": s[-300:],
                    "source": source, "frequency": freq})

    usser = us.get("series", {})
    if usser.get("10") and usser.get("2"):
        mk_daily("US 10Y – 2Y", usser["10"], usser["2"], "US Treasury par curve")
    deser = de.get("series", {})
    if deser.get("10") and deser.get("2"):
        mk_daily("Germany 10Y – 2Y", deser["10"], deser["2"], "Bundesbank")
    if usser.get("10") and deser.get("10"):
        mk_daily("US 10Y – Bund 10Y", usser["10"], deser["10"], "US Treasury / Bundesbank")
    de_m = irs.get("DE", [])
    for cc, nm in (("FR", "France–Germany 10Y (OAT–Bund)"), ("IT", "Italy–Germany 10Y (BTP–Bund)"),
                   ("ES", "Spain–Germany 10Y (Bonos–Bund)"), ("PT", "Portugal–Germany 10Y"),
                   ("GR", "Greece–Germany 10Y")):
        if irs.get(cc) and de_m:
            mk_daily(nm, irs[cc], de_m, "ECB long-term interest rates (monthly averages)", freq="Monthly")
    # intraday indicative US 2s10s from Yahoo yield indices
    q = await store.ensure(["^TNX", "2YY=F"], max_age=60)
    intraday = None
    if q.get("^TNX") and q.get("2YY=F") and q["^TNX"].get("price") is not None and q["2YY=F"].get("price") is not None:
        tnx = q["^TNX"]["price"]
        two = q["2YY=F"]["price"]
        intraday = {"name": "US 10Y – 2Y (intraday, indicative)", "bp": (tnx - two) * 100,
                    "source": "Yahoo: ^TNX (Cboe 10Y yield index) minus 2YY=F (CME 2Y yield future)",
                    "ts": max(q["^TNX"].get("ts") or 0, q["2YY=F"].get("ts") or 0)}
    return {"data": out, "intraday": intraday}
