"""Daily Market Intelligence report: collects the terminal's live data and builds a multi-page PDF.

Facts come from the data providers; every interpretation is rule-based and labelled as such.
Run standalone (used by the scheduled GitHub Action):  python -m terminal.report --out reports
"""
from __future__ import annotations

import argparse
import asyncio
import io
import json
import logging
import math
import os
import time
from datetime import datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

from . import config, core

log = logging.getLogger("mt")
PARIS = ZoneInfo("Europe/Paris")
REPORT_DIR = config.DATA_DIR / "reports"
REPO_REPORTS = config.ROOT / "reports"
STATUS = {"running": False, "last_error": None, "last_error_at": None, "last_success": None, "last_auto_day": None}

NAVY, ACCENT, GREEN, RED, GREY, LIGHT = "#0b1f3a", "#2563eb", "#15803d", "#b91c1c", "#6b7280", "#eef2f7"


# ------------------------------------------------------------------ small helpers

def fnum(v, d=2):
    return "—" if v is None or (isinstance(v, float) and not math.isfinite(v)) else f"{v:,.{d}f}"


def fsign(v, d=2, suffix=""):
    if v is None or (isinstance(v, float) and not math.isfinite(v)):
        return "—"
    return f"{'+' if v > 0 else ''}{v:,.{d}f}{suffix}"


def dec(q):
    p = abs(q.get("price") or 0)
    s = q.get("symbol") or ""
    if s.endswith("=X"):
        return 3 if p >= 20 else 4
    return 2 if p >= 10 else 3 if p >= 1 else 4


def w52pos(q):
    hi, lo, p = q.get("w52_high"), q.get("w52_low"), q.get("price")
    if not (hi and lo and p) or hi <= lo:
        return None
    return (p - lo) / (hi - lo) * 100


# ------------------------------------------------------------------ data collection

async def collect() -> dict:
    from . import main as api
    from .services import research
    from .services.store import store

    async def safe(name, coro):
        try:
            return await coro
        except Exception as e:  # noqa: BLE001
            log.warning("report: %s failed: %s", name, e)
            return {"_error": str(e)[:200]}

    jobs = {"overview": api.overview(), "indices": api.indices(), "fx": api.fx(), "curves": api.curves(),
            "spreads": api.spreads(), "credit": api.credit(), "commodities": api.commodities(), "crypto": api.crypto(),
            "vol": api.vol(), "macro": api.macro_dashboard(), "banks": api.central_banks(), "calendar": api.calendar(),
            "news": api.news()}
    res = await asyncio.gather(*(safe(k, v) for k, v in jobs.items()))
    d = dict(zip(jobs, res))
    tech_syms = ["^GSPC", "^NDX", "^STOXX50E", "^FCHI", "^GDAXI", "^N225", "EURUSD=X", "USDJPY=X", "GBPUSD=X", "USDCHF=X",
                 "^TNX", "TLT", "GC=F", "BZ=F", "CL=F", "HG=F", "BTC-USD", "^VIX", "AAPL", "NVDA", "MSFT", "MC.PA", "ASML.AS", "NESN.SW"]
    await store.ensure(tech_syms, max_age=180)
    tres = await asyncio.gather(*(safe(f"tech {s}", research.technicals(s)) for s in tech_syms))
    d["tech"] = {s: t for s, t in zip(tech_syms, tres) if t and "_error" not in t}
    d["quotes"] = {s: store.public(s) for s in tech_syms if store.public(s)}
    d["regime"] = await safe("regime", research.regime())
    d["etf_pe"] = {}
    for s in ("SPY", "FEZ", "EWJ"):
        info = await safe(f"info {s}", research.yf_info(s))
        if info and info.get("trailingPE"):
            d["etf_pe"][s] = info["trailingPE"]
    d["spx_1y"] = await safe("spx history", research.daily_closes("^GSPC", "1y"))
    d["earnings"] = await safe("earnings", earnings_calendar())
    d["auctions"] = await safe("auctions", treasury_auctions())
    d["ws"] = await collect_workstation(safe)
    d["generated_at"] = time.time()
    return d


async def collect_workstation(safe) -> dict:
    """Same shared calculations as the website (FX strength, rates, cycle, quant) — one source of truth."""
    from .services import cycle, fxlab, macro, quant, ratelab, research

    def data(env):
        return (env or {}).get("data") if isinstance(env, dict) and "_error" not in env else None
    jobs = {"fx_strength": fxlab.strength("1m"), "fx_overview": fxlab.overview("1m"), "rates": ratelab.global_rates(),
            "us_detail": ratelab.us_curve_detail(), "fred_table": ratelab.fred_table(), "creditvol": ratelab.credit_vol(),
            "cycle": cycle.cycle(), "ideas": quant.trade_ideas(), "calendar": quant.calendar(2016), "analytics": research.analytics()}
    res = await asyncio.gather(*(safe(k, v) for k, v in jobs.items()))
    ws = {k: data(v) for k, v in zip(jobs, res)}
    fs = {}
    for sid in ("DFII10", "T10YIE"):
        try:
            s = await research.fred_series(sid, "2015-01-01")
            fs[sid] = s
        except Exception:  # noqa: BLE001
            pass
    ws["fred_series"] = fs
    mh = {}
    for k in ("US_CPI", "EZ_HICP", "UK_CPI", "CN_CPI", "US_UNRATE", "EZ_UNEMP", "UK_UNEMP", "JP_UNEMP", "US_GDP", "EZ_GDP", "UK_GDP", "JP_GDP", "CN_GDP"):
        try:
            e = await macro.series(k)
            if e.value:
                mh[k] = e.value
        except Exception:  # noqa: BLE001
            pass
    ws["macro_hist"] = mh
    ch = {}
    for s in ("GC=F", "SI=F", "BZ=F", "CL=F", "NG=F", "HG=F", "ZW=F", "ZC=F"):
        try:
            c = await research.daily_closes(s, "2y")
            pts = sorted({datetime.utcfromtimestamp(t).strftime("%Y-%m-%d"): v for t, v in c}.items())
            ch[s] = pts[-260:] if s in ("GC=F", "SI=F", "BZ=F", "CL=F") else pts
        except Exception:  # noqa: BLE001
            pass
    ws["commo_hist"] = ch
    return ws


async def earnings_calendar() -> list[dict]:
    from .services import research
    syms = ["AAPL", "MSFT", "NVDA", "AMZN", "GOOGL", "META", "TSLA", "JPM", "ASML.AS", "MC.PA", "SAP.DE", "NESN.SW", "NOVN.SW", "UBSG.SW", "TSM"]
    out = []
    infos = await asyncio.gather(*(research.yf_info(s) for s in syms), return_exceptions=True)
    now = time.time()
    for s, info in zip(syms, infos):
        if isinstance(info, Exception) or not info:
            continue
        ts = info.get("earningsTimestampStart") or info.get("earningsTimestamp")
        if ts and now - 86400 < ts < now + 21 * 86400:
            out.append({"symbol": s, "name": info.get("shortName") or s, "ts": ts})
    return sorted(out, key=lambda x: x["ts"])


async def treasury_auctions() -> list[dict]:
    j = await core.http_get("https://www.treasurydirect.gov/TA_WS/securities/upcoming", provider_name="treasury",
                            params={"format": "json"}, expect="json", retries=1, timeout=15)
    out = []
    for a in j or []:
        out.append({"date": (a.get("auctionDate") or "")[:10], "term": a.get("securityTerm"), "type": a.get("securityType"),
                    "amount": a.get("offeringAmount")})
    return sorted(out, key=lambda x: x["date"])[:12]


# ------------------------------------------------------------------ analysis (rule-based)

def flatten_quotes(d) -> dict:
    qs = {}
    ov = d.get("overview") or {}
    for k in ("snapshot", "futures", "fx", "rates", "commodities", "vol", "crypto", "sectors", "best_indices", "worst_indices"):
        for q in ov.get(k) or []:
            qs.setdefault(q["symbol"], q)
    for g in ((d.get("indices") or {}).get("groups") or {}).values():
        for r in g:
            if r.get("quote"):
                qs.setdefault(r["meta"]["symbol"], {**r["quote"], "name": r["meta"]["name"], "country": r["meta"].get("country")})
    for k in ("majors", "crosses", "em"):
        for q in (d.get("fx") or {}).get(k) or []:
            qs.setdefault(q["symbol"], q)
    for q in (d.get("commodities") or {}).get("futures") or []:
        qs.setdefault(q["symbol"], q)
    for q in (d.get("crypto") or {}).get("yahoo") or []:
        qs.setdefault(q["symbol"], q)
    for q in (d.get("vol") or {}).get("quotes") or []:
        qs.setdefault(q["symbol"], q)
    for s, q in (d.get("quotes") or {}).items():
        qs.setdefault(s, q)
    return qs


def pct(qs, s):
    return (qs.get(s) or {}).get("change_pct")


def themes(d, qs) -> dict:
    risk = (d.get("overview") or {}).get("risk") or {}
    regime = risk.get("regime") or "n/a"
    score = risk.get("score") or 0
    movers = sorted([(abs(pct(qs, s) or 0), s) for s in ("^GSPC", "^NDX", "^STOXX50E", "^N225", "^HSI", "EURUSD=X", "USDJPY=X", "GC=F", "BZ=F", "BTC-USD", "^VIX", "^TNX")
                     if pct(qs, s) is not None], reverse=True)
    big = [s for _, s in movers[:3]]
    asia = [pct(qs, s) for s in ("^N225", "^HSI", "000300.SS", "^KS11") if pct(qs, s) is not None]
    asia_avg = sum(asia) / len(asia) if asia else None
    vix = qs.get("^VIX") or {}
    tnx = qs.get("^TNX") or {}
    if (pct(qs, "BZ=F") or 0) > 2 or (pct(qs, "BZ=F") or 0) < -2:
        theme = f"Energy in focus: Brent {fsign(pct(qs, 'BZ=F'), 1, '%')}"
    elif abs((tnx.get("change") or 0) * 100) >= 6:
        theme = f"Rates repricing: US 10Y {fsign((tnx.get('change') or 0) * 100, 1, ' bp')}"
    elif (pct(qs, "^VIX") or 0) > 8:
        theme = f"Volatility spike: VIX {fsign(pct(qs, '^VIX'), 1, '%')} to {fnum(vix.get('price'))}"
    elif score > 15:
        theme = "Risk appetite: equities bid, volatility lower"
    elif score < -15:
        theme = "Risk aversion: defensive assets outperform"
    else:
        theme = "Mixed cross-asset signals: no dominant theme"
    return {"regime": regime, "score": score, "theme": theme, "big": big, "asia_avg": asia_avg}


WHY = {
    "central_banks": "Central-bank communication drives rate expectations, the dollar and equity valuations.",
    "inflation": "Inflation data shifts the expected path of policy rates and real yields.",
    "fixed_income": "Moves in government yields reprice discount rates across all asset classes.",
    "fx": "Currency moves change earnings translation, inflation imports and carry positioning.",
    "commodities": "Commodity prices feed headline inflation and the terms of trade of producers.",
    "geopolitics": "Geopolitical risk can trigger risk-off flows into the dollar, gold and Treasuries.",
    "banking": "Bank news matters for credit conditions and financial-sector equities.",
    "wealth_management": "Swiss private banks' flows and margins are a barometer for the Swiss financial centre.",
    "regulation": "Regulatory change affects capital requirements and the profitability of financial firms.",
    "macro": "Growth data alters recession odds and the earnings outlook.",
    "equities": "Company news can move sector indices and market breadth.",
    "crypto": "Crypto moves are a high-beta gauge of speculative risk appetite.",
    "ma": "M&A activity signals corporate confidence and financing conditions.",
    "markets": "Market-wide developments affect cross-asset positioning.",
}


def why_it_matters(item) -> str:
    for t in item.get("tags", []):
        if t in WHY:
            return WHY[t]
    return WHY["markets"]


def trade_ideas(d, qs) -> list[dict]:
    """Systematic setups: only when trend, momentum and levels agree. Hypothetical, not advice."""
    tech = d.get("tech") or {}
    regime = (d.get("regime") or {})
    events = ((d.get("calendar") or {}).get("data") or {}).get("events") or []
    now = time.time()
    upcoming = [e for e in events if now < e["ts"] < now + 7 * 86400 and e.get("impact") == "high"]
    names = {"^GSPC": ("S&P 500", "Equity index"), "^NDX": ("Nasdaq 100", "Equity index"), "^STOXX50E": ("Euro Stoxx 50", "Equity index"),
             "^FCHI": ("CAC 40", "Equity index"), "^GDAXI": ("DAX", "Equity index"), "^N225": ("Nikkei 225", "Equity index"),
             "AAPL": ("Apple", "Equity"), "NVDA": ("Nvidia", "Equity"), "MSFT": ("Microsoft", "Equity"), "MC.PA": ("LVMH", "Equity"),
             "ASML.AS": ("ASML", "Equity"), "NESN.SW": ("Nestlé", "Equity"), "EURUSD=X": ("EUR/USD", "FX"), "USDJPY=X": ("USD/JPY", "FX"),
             "GBPUSD=X": ("GBP/USD", "FX"), "USDCHF=X": ("USD/CHF", "FX"), "TLT": ("US Treasuries 20Y+ (TLT)", "Fixed income"),
             "GC=F": ("Gold", "Commodity"), "BZ=F": ("Brent crude", "Commodity"), "HG=F": ("Copper", "Commodity"), "BTC-USD": ("Bitcoin", "Crypto")}
    ccy_ev = {"EURUSD=X": ("EUR", "USD"), "USDJPY=X": ("USD", "JPY"), "GBPUSD=X": ("GBP", "USD"), "USDCHF=X": ("USD", "CHF")}
    ideas = []
    for s, (nm, cls) in names.items():
        t = tech.get(s)
        if not t:
            continue
        last, atr, rsi, score = t["last"], t["atr14"], t.get("rsi14"), t["score"]
        if abs(score) < 2 or rsi is None:
            continue
        direction = "LONG" if score > 0 else "SHORT"
        if (direction == "LONG" and rsi > 70) or (direction == "SHORT" and rsi < 30):
            continue  # momentum stretched against a fresh entry
        sup, res = t.get("supports") or [], t.get("resistances") or []
        if direction == "LONG":
            entry_lo, entry_hi = last - 0.5 * atr, last
            stop = (sup[0] - 0.25 * atr) if sup and last - sup[0] >= 0.75 * atr else last - 1.5 * atr
            stop = min(stop, last - 1.0 * atr)
            mid = (entry_lo + entry_hi) / 2
            risk = mid - stop
            t1 = res[0] if res and res[0] - mid >= 1.5 * risk else mid + 2 * risk
            t2 = res[1] if len(res) > 1 and res[1] > t1 else mid + 3 * risk
        else:
            entry_lo, entry_hi = last, last + 0.5 * atr
            stop = (res[0] + 0.25 * atr) if res and res[0] - last >= 0.75 * atr else last + 1.5 * atr
            stop = max(stop, last + 1.0 * atr)
            mid = (entry_lo + entry_hi) / 2
            risk = stop - mid
            t1 = sup[0] if sup and mid - sup[0] >= 1.5 * risk else mid - 2 * risk
            t2 = sup[1] if len(sup) > 1 and sup[1] < t1 else mid - 3 * risk
        rr = abs(t1 - mid) / risk if risk > 0 else None
        if not rr or rr < 1.5:
            continue
        sig = ", ".join(f"{x['name'].lower()} {x['value']}" for x in t["signals"][:4])
        tech_txt = (f"{t['trend']} (score {score:+d}): {sig}. RSI {rsi:.0f}; price {'above' if last > (t['sma'][200] or 0) else 'below'} "
                    f"the 200-day MA ({fnum(t['sma'][200], dec({'symbol': s, 'price': last}))}).")
        if cls in ("Equity index", "Equity"):
            pe = (d.get("etf_pe") or {}).get({"^GSPC": "SPY", "^NDX": "SPY", "^STOXX50E": "FEZ", "^N225": "EWJ"}.get(s, ""))
            fund = (f"Index valuation proxy P/E {pe:.1f}x (ETF holdings, Yahoo Finance)." if pe else
                    "Company/index fundamentals: see the instrument's VALUATION tab; no valuation signal is used in this systematic screen.")
            macro_txt = f"Macro regime: {(regime.get('macro') or {}).get('label', 'n/a')}; trend regime: {(regime.get('trend') or {}).get('label', 'n/a')}; " \
                        f"volatility: {(regime.get('volatility') or {}).get('label', 'n/a')}."
        elif cls == "FX":
            banks = {b["code"]: b.get("rate") for b in (d.get("banks") or {}).get("banks", [])}
            m = {"USD": "FED", "EUR": "ECB", "GBP": "BOE", "CHF": "SNB", "JPY": "BOJ"}
            b, qc = ccy_ev[s]
            rb, rq = banks.get(m[b]), banks.get(m[qc])
            fund = (f"Policy-rate differential {b}–{qc}: {fsign(rb - rq, 2, ' pp')} ({'positive' if rb > rq else 'negative'} carry for the base currency)."
                    if rb is not None and rq is not None else "Rate differential unavailable.")
            macro_txt = "Relative central-bank paths are the main macro driver for this pair; see the macro section."
        elif cls == "Fixed income":
            tnx = qs.get("^TNX") or {}
            fund = f"US 10Y yield {fnum(tnx.get('price'), 3)}% (TLT moves inversely to long-term yields)."
            macro_txt = f"Macro regime: {(regime.get('macro') or {}).get('label', 'n/a')}."
        else:
            fund = "Commodity/crypto fundamentals are not scored in this systematic screen; see the VALUATION tab (curve shape, real price)."
            macro_txt = f"Dollar index today {fsign(pct(qs, 'DX-Y.NYB'), 2, '%')}; risk regime {themes(d, qs)['regime']}."
        risks = "A break of the invalidation level; "
        if s in ccy_ev:
            evs = [e for e in upcoming if e.get("currency") in ccy_ev[s]][:2]
        elif cls in ("Equity index", "Equity", "Fixed income"):
            evs = [e for e in upcoming if e.get("currency") in ("USD", "EUR")][:2]
        else:
            evs = upcoming[:1]
        risks += ("event risk: " + "; ".join(f"{e['currency']} {e['title']} ({datetime.fromtimestamp(e['ts'], PARIS):%a %d %b})" for e in evs)) if evs else "gap risk on unscheduled news."
        dd = dec({"symbol": s, "price": last})
        ideas.append({"symbol": s, "name": nm, "class": cls, "direction": direction,
                      "thesis": f"Systematic {'trend-following long' if direction == 'LONG' else 'trend-following short'}: trend, MACD and moving averages aligned; "
                                f"entry on a pullback toward {'support' if direction == 'LONG' else 'resistance'} with a level-based stop.",
                      "fundamental": fund, "macro": macro_txt, "technical": tech_txt,
                      "entry": f"{fnum(entry_lo, dd)} – {fnum(entry_hi, dd)}", "stop": fnum(stop, dd), "targets": f"{fnum(t1, dd)} / {fnum(t2, dd)}",
                      "rr": rr, "risks": risks, "horizon": "2–6 weeks (swing)"})
    ideas.sort(key=lambda x: -x["rr"])
    return ideas[:8]


# ------------------------------------------------------------------ charts (matplotlib)

def _fig_to_img(fig, width_cm):
    from reportlab.lib.units import cm
    from reportlab.platypus import Image
    buf = io.BytesIO()
    fig.savefig(buf, format="png", dpi=170, bbox_inches="tight")
    import matplotlib.pyplot as plt
    plt.close(fig)
    buf.seek(0)
    img = Image(buf)
    ratio = img.imageHeight / img.imageWidth
    img.drawWidth = width_cm * cm
    img.drawHeight = width_cm * cm * ratio
    return img


def _plt():
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    plt.rcParams.update({"font.size": 8, "font.family": "DejaVu Sans", "axes.edgecolor": "#cbd5e1", "axes.linewidth": 0.6,
                         "axes.grid": True, "grid.color": "#e5e7eb", "grid.linewidth": 0.5, "axes.spines.top": False,
                         "axes.spines.right": False})
    return plt


def heatmap_chart(cells):
    plt = _plt()
    n = len(cells)
    cols = 6
    rows = math.ceil(n / cols)
    fig, ax = plt.subplots(figsize=(7.2, 0.62 * rows + 0.2))
    ax.set_axis_off()
    for i, (lab, v) in enumerate(cells):
        r, c = divmod(i, cols)
        a = min(abs(v or 0) / 2.0, 1)
        col = (0.08 + 0.0 * a, 0.5 + 0.0 * a, 0.24) if (v or 0) > 0 else (0.72, 0.11, 0.11) if (v or 0) < 0 else (0.6, 0.6, 0.6)
        face = tuple(1 - (1 - x) * (0.25 + 0.75 * a) for x in col)
        ax.add_patch(plt.Rectangle((c, rows - r - 1), 0.96, 0.9, color=face))
        ax.text(c + 0.48, rows - r - 0.35, lab, ha="center", va="center", fontsize=7, weight="bold", color="#111827")
        ax.text(c + 0.48, rows - r - 0.68, fsign(v, 2, "%"), ha="center", va="center", fontsize=7, color="#111827")
    ax.set_xlim(0, cols)
    ax.set_ylim(0, rows)
    return fig


def line_chart(series_map, title, yfmt=None, zero=False, height=2.3):
    plt = _plt()
    fig, ax = plt.subplots(figsize=(7.2, height))
    colors = ["#2563eb", "#f59e0b", "#a855f7", "#14b8a6"]
    for i, (lab, pts) in enumerate(series_map.items()):
        if not pts:
            continue
        xs = [datetime.strptime(p[0][:10], "%Y-%m-%d") if isinstance(p[0], str) else datetime.fromtimestamp(p[0]) for p in pts]
        ax.plot(xs, [p[1] for p in pts], lw=1.4 if i == 0 else 1.0, color=colors[i % 4], label=lab)
    if zero:
        ax.axhline(0, color="#9ca3af", lw=0.6, ls="--")
    ax.set_title(title, fontsize=8.5, loc="left", color=NAVY, weight="bold")
    ax.legend(fontsize=6.5, frameon=False, loc="upper left")
    fig.autofmt_xdate()
    return fig


def curve_chart(curves):
    plt = _plt()
    fig, ax = plt.subplots(figsize=(7.2, 2.3))
    styles = {"current": ("-", 1.8), "prev_month": ("--", 1.0), "prev_year": (":", 1.0)}
    for (cty, color) in (("US", "#2563eb"), ("DE", "#f59e0b")):
        snaps = ((((curves or {}).get(cty) or {}).get("data") or {}).get("snapshots")) or {}
        for k, (ls, lw) in styles.items():
            sn = snaps.get(k)
            if not sn:
                continue
            pts = sn["points"]
            ax.plot([p["tenor"] for p in pts], [p["yield"] for p in pts], ls=ls, lw=lw, color=color, marker="o" if k == "current" else None,
                    ms=2.5, label=f"{cty} {k.replace('_', ' ')} ({sn['date']})")
    ax.set_xscale("log")
    ticks = [0.25, 0.5, 1, 2, 5, 10, 20, 30]
    ax.set_xticks(ticks)
    ax.set_xticklabels(["3M", "6M", "1Y", "2Y", "5Y", "10Y", "20Y", "30Y"])
    ax.set_ylabel("%")
    ax.set_title("Government yield curves — US Treasuries vs German Bunds", fontsize=8.5, loc="left", color=NAVY, weight="bold")
    ax.legend(fontsize=6, frameon=False, ncol=2)
    return fig


# ------------------------------------------------------------------ PDF building

def _fonts():
    from reportlab.pdfbase import pdfmetrics
    from reportlab.pdfbase.ttfonts import TTFont
    import matplotlib
    base = Path(matplotlib.get_data_path()) / "fonts" / "ttf"
    if "DV" not in pdfmetrics.getRegisteredFontNames():
        pdfmetrics.registerFont(TTFont("DV", str(base / "DejaVuSans.ttf")))
        pdfmetrics.registerFont(TTFont("DV-B", str(base / "DejaVuSans-Bold.ttf")))
        pdfmetrics.registerFont(TTFont("DV-I", str(base / "DejaVuSans-Oblique.ttf")))
        from reportlab.pdfbase.pdfmetrics import registerFontFamily
        registerFontFamily("DV", normal="DV", bold="DV-B", italic="DV-I", boldItalic="DV-B")


def build_pdf(d: dict, path: Path) -> dict:
    _fonts()
    from reportlab.lib import colors
    from reportlab.lib.enums import TA_LEFT
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.styles import ParagraphStyle
    from reportlab.lib.units import cm
    from reportlab.pdfgen import canvas as rl_canvas
    from reportlab.platypus import (BaseDocTemplate, Frame, KeepTogether, NextPageTemplate, PageBreak, PageTemplate, Paragraph,
                                    Spacer, Table, TableStyle)

    gen = datetime.fromtimestamp(d["generated_at"], PARIS)
    qs = flatten_quotes(d)
    th = themes(d, qs)
    data_ts = max([q.get("ts") or 0 for q in qs.values()] or [0])
    C = colors.HexColor

    ss = {
        "h1": ParagraphStyle("h1", fontName="DV-B", fontSize=15, leading=19, textColor=C(NAVY), spaceBefore=4, spaceAfter=6),
        "h2": ParagraphStyle("h2", fontName="DV-B", fontSize=10.5, leading=14, textColor=C(ACCENT), spaceBefore=8, spaceAfter=4),
        "body": ParagraphStyle("body", fontName="DV", fontSize=8.4, leading=11.6, textColor=C("#111827"), alignment=TA_LEFT),
        "small": ParagraphStyle("small", fontName="DV", fontSize=7, leading=9.2, textColor=C(GREY)),
        "cell": ParagraphStyle("cell", fontName="DV", fontSize=7.2, leading=9, textColor=C("#111827")),
        "cellb": ParagraphStyle("cellb", fontName="DV-B", fontSize=7.2, leading=9, textColor=C("#111827")),
        "label": ParagraphStyle("label", fontName="DV-B", fontSize=6.8, leading=8.5, textColor=C(GREY)),
        "tag": ParagraphStyle("tag", fontName="DV-B", fontSize=7, leading=9, textColor=colors.white),
    }
    P = lambda t, s="body": Paragraph(t, ss[s])  # noqa: E731

    def col(v):
        return GREEN if (v or 0) > 0 else RED if (v or 0) < 0 else GREY

    def chg(v, d_=2, suffix="%"):
        if v is None:
            return P("—", "cell")
        arrow = "▲" if v > 0 else "▼" if v < 0 else "■"
        return P(f"<font color='{col(v)}'>{arrow} {fsign(v, d_, suffix)}</font>", "cell")

    def table(header, rows, widths, zebra=True):
        t = Table([[P(h, "label") for h in header]] + rows, colWidths=[w * cm for w in widths], repeatRows=1)
        st = [("LINEBELOW", (0, 0), (-1, 0), 0.6, C(NAVY)), ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
              ("TOPPADDING", (0, 0), (-1, -1), 2.2), ("BOTTOMPADDING", (0, 0), (-1, -1), 2.2),
              ("LEFTPADDING", (0, 0), (-1, -1), 3), ("RIGHTPADDING", (0, 0), (-1, -1), 3)]
        if zebra:
            for i in range(1, len(rows) + 1):
                if i % 2 == 0:
                    st.append(("BACKGROUND", (0, i), (-1, i), C("#f8fafc")))
        t.setStyle(TableStyle(st))
        return t

    def qrow(sym, name=None, extra=None):
        q = qs.get(sym)
        if not q or q.get("price") is None:
            return None
        pos = w52pos(q)
        stt = (q.get("status") or {})
        tag = "RT" if stt.get("kind") == "realtime" else (f"{stt['delay_min']}m" if stt.get("delay_min") else "DLY") if stt.get("kind") == "delayed" else "EOD"
        r = [P(name or q.get("name") or sym, "cellb"), P(fnum(q["price"], dec(q)), "cell"),
             chg(q.get("change"), dec(q), ""), chg(q.get("change_pct")),
             P(f"{fnum(q.get('w52_low'), dec(q))} – {fnum(q.get('w52_high'), dec(q))}" if q.get("w52_low") else "—", "cell"),
             P(f"{pos:.0f}%" if pos is not None else "—", "cell"), P(tag, "cell")]
        return r + (extra or [])

    QH = ["Instrument", "Last", "Chg", "Chg %", "52-week range", "Pos. in range", "Data"]
    QW = [4.6, 2.2, 1.9, 1.9, 3.6, 1.7, 1.1]

    story = []
    # ---------------- cover
    story.append(Spacer(1, 1.0 * cm))
    story.append(Paragraph("GLOBAL MARKETS RESEARCH", ParagraphStyle("k", fontName="DV-B", fontSize=9, leading=12, textColor=C("#93c5fd"))))
    story.append(Spacer(1, 0.15 * cm))
    story.append(Paragraph("Daily Market Intelligence", ParagraphStyle("t", fontName="DV-B", fontSize=26, leading=32, textColor=colors.white)))
    story.append(Spacer(1, 0.1 * cm))
    story.append(Paragraph(f"{gen:%A %d %B %Y}", ParagraphStyle("dt", fontName="DV", fontSize=12, leading=16, textColor=C("#cbd5e1"))))
    story.append(Spacer(1, 1.0 * cm))
    sc = th["score"]
    sent_col = GREEN if sc > 15 else RED if sc < -15 else GREY
    meta = [[P("Generated", "label"), P(f"{gen:%d %b %Y, %H:%M} Paris", "cell")],
            [P("Market data as of", "label"), P(f"{datetime.fromtimestamp(data_ts, PARIS):%d %b %Y, %H:%M} Paris" if data_ts else "—", "cell")],
            [P("Overall sentiment", "label"), P(f"<font color='{sent_col}'><b>{th['regime']}</b></font> (cross-asset risk score {fsign(sc, 0)})", "cell")],
            [P("Main theme", "label"), P(f"<b>{th['theme']}</b>", "cell")]]
    t = Table(meta, colWidths=[4 * cm, 12.6 * cm])
    t.setStyle(TableStyle([("BACKGROUND", (0, 0), (-1, -1), colors.white), ("BOX", (0, 0), (-1, -1), 0.5, C("#cbd5e1")),
                           ("INNERGRID", (0, 0), (-1, -1), 0.3, C("#e5e7eb")), ("TOPPADDING", (0, 0), (-1, -1), 5), ("BOTTOMPADDING", (0, 0), (-1, -1), 5)]))
    story.append(t)
    story.append(Spacer(1, 2.0 * cm))
    story.append(P("<b>Executive summary</b>", "h2"))
    summ = []
    spx, sx5e, nk = qs.get("^GSPC") or {}, qs.get("^STOXX50E") or {}, qs.get("^N225") or {}
    if th["asia_avg"] is not None:
        summ.append(f"Asian equities averaged {fsign(th['asia_avg'], 2, '%')} (Nikkei {fsign(nk.get('change_pct'), 2, '%')}, "
                    f"Hang Seng {fsign(pct(qs, '^HSI'), 2, '%')}).")
    summ.append(f"Wall Street: S&amp;P 500 {fnum(spx.get('price'))} ({fsign(spx.get('change_pct'), 2, '%')}), Nasdaq 100 {fsign(pct(qs, '^NDX'), 2, '%')}; "
                f"Europe: Euro Stoxx 50 {fsign(sx5e.get('change_pct'), 2, '%')}, CAC 40 {fsign(pct(qs, '^FCHI'), 2, '%')}.")
    tnx = qs.get("^TNX") or {}
    summ.append(f"Rates: US 10Y {fnum(tnx.get('price'), 3)}% ({fsign((tnx.get('change') or 0) * 100, 1, ' bp')}). FX: EUR/USD {fnum((qs.get('EURUSD=X') or {}).get('price'), 4)} "
                f"({fsign(pct(qs, 'EURUSD=X'), 2, '%')}), USD/JPY {fsign(pct(qs, 'USDJPY=X'), 2, '%')}, dollar index {fsign(pct(qs, 'DX-Y.NYB'), 2, '%')}.")
    summ.append(f"Commodities: Brent {fnum((qs.get('BZ=F') or {}).get('price'))} ({fsign(pct(qs, 'BZ=F'), 2, '%')}), gold {fnum((qs.get('GC=F') or {}).get('price'))} "
                f"({fsign(pct(qs, 'GC=F'), 2, '%')}); VIX {fnum((qs.get('^VIX') or {}).get('price'))}; Bitcoin {fsign(pct(qs, 'BTC-USD'), 2, '%')}.")
    for x in summ:
        story.append(P("• " + x))
    ideas = trade_ideas(d, qs)
    events = ((d.get("calendar") or {}).get("data") or {}).get("events") or []
    now = time.time()
    hi_events = [e for e in events if now < e["ts"] < now + 3 * 86400 and e.get("impact") == "high"]
    story.append(P("<b>Biggest risks</b>", "h2"))
    risks = []
    if hi_events:
        risks.append("Event risk: " + "; ".join(f"{e['currency']} {e['title']} ({datetime.fromtimestamp(e['ts'], PARIS):%a %H:%M})" for e in hi_events[:4]) + ".")
    vixq = qs.get("^VIX") or {}
    if vixq.get("price"):
        risks.append(f"Volatility: VIX at {fnum(vixq['price'])} — " + ("elevated, hedging demand high." if vixq["price"] > 22 else "subdued; complacency leaves room for upside volatility shocks." if vixq["price"] < 15 else "in its normal range."))
    geo = [n for n in ((d.get("news") or {}).get("data") or {}).get("items", []) if "geopolitics" in n.get("tags", []) and n.get("importance") != "low"][:2]
    for n in geo:
        risks.append(f"Geopolitics: {n['title']} ({n['source']}).")
    for x in risks or ["No major scheduled risk identified in the next 72 hours."]:
        story.append(P("• " + x))
    story.append(P("<b>Opportunities (systematic screen — see section 6)</b>", "h2"))
    if ideas:
        for i in ideas[:3]:
            story.append(P(f"• <b>{i['direction']} {i['name']}</b> — entry {i['entry']}, stop {i['stop']}, targets {i['targets']} (R/R {i['rr']:.1f})."))
    else:
        story.append(P("• No setup meets the evidence threshold today."))
    story.append(NextPageTemplate("main"))
    story.append(PageBreak())

    # ---------------- section 2: global markets
    story.append(P("2. Global markets", "h1"))
    idx_cells = []
    for s in ("^GSPC", "^NDX", "^DJI", "^RUT", "^STOXX50E", "^FCHI", "^GDAXI", "^FTSE", "^SSMI", "^IBEX", "FTSEMIB.MI", "^N225",
              "^HSI", "000300.SS", "^KS11", "^NSEI", "^AXJO", "^BVSP"):
        q = qs.get(s)
        if q and q.get("change_pct") is not None:
            idx_cells.append(((q.get("name") or s)[:16], q["change_pct"]))
    if idx_cells:
        story.append(P("Equity index heatmap (daily % change)", "h2"))
        story.append(_fig_to_img(heatmap_chart(idx_cells), 17))
    for title, syms in (("United States", ["^GSPC", "^NDX", "^DJI", "^RUT", "ES=F", "NQ=F"]),
                        ("Europe", ["^STOXX50E", "^STOXX", "^FCHI", "^GDAXI", "^FTSE", "^SSMI", "^IBEX", "FTSEMIB.MI"]),
                        ("Asia-Pacific", ["^N225", "^HSI", "000300.SS", "^KS11", "^NSEI", "^AXJO"])):
        rows = [r for r in (qrow(s) for s in syms) if r]
        if rows:
            story.append(P(f"Equities — {title}", "h2"))
            story.append(table(QH, rows, QW))
    pts = d.get("spx_1y") if isinstance(d.get("spx_1y"), list) else []
    if pts:
        closes = [c for _, c in pts]
        ma50 = [(pts[i][0], sum(closes[i - 49:i + 1]) / 50) for i in range(49, len(pts))]
        story.append(_fig_to_img(line_chart({"S&P 500": pts, "50-day MA": ma50}, "S&P 500 — last 12 months (daily close)"), 17))
    story.append(P("Foreign exchange", "h2"))
    story.append(table(QH, [r for r in (qrow(s) for s in ("EURUSD=X", "GBPUSD=X", "USDJPY=X", "USDCHF=X", "EURCHF=X", "AUDUSD=X", "USDCAD=X",
                                                            "USDCNY=X", "DX-Y.NYB")) if r], QW))
    story.append(P("Fixed income", "h2"))
    rrows = []
    for s, nm in (("^IRX", "US 13-week T-bill"), ("2YY=F", "US 2Y (CME yield future)"), ("^FVX", "US 5Y"), ("^TNX", "US 10Y"), ("^TYX", "US 30Y")):
        q = qs.get(s)
        if q and q.get("price") is not None:
            rrows.append([P(nm, "cellb"), P(f"{fnum(q['price'], 3)}%", "cell"), chg((q.get("change") or 0) * 100, 1, " bp"), P("intraday, delayed", "cell")])
    de = ((((d.get("curves") or {}).get("DE") or {}).get("data") or {}).get("snapshots") or {})
    cur = {p["tenor"]: p["yield"] for p in (de.get("current") or {}).get("points", [])}
    prev = {p["tenor"]: p["yield"] for p in (de.get("prev_day") or {}).get("points", [])}
    for t_, nm in ((2, "Germany 2Y (Schatz)"), (10, "Germany 10Y (Bund)"), (30, "Germany 30Y")):
        if t_ in cur:
            rrows.append([P(nm, "cellb"), P(f"{fnum(cur[t_], 3)}%", "cell"), chg((cur[t_] - prev[t_]) * 100 if t_ in prev else None, 1, " bp"),
                          P(f"Bundesbank EOD {(de.get('current') or {}).get('date', '')}", "cell")])
    for s in ((d.get("spreads") or {}).get("data") or [])[:8]:
        m = s.get("frequency") == "Monthly"
        rrows.append([P(s["name"], "cell"), P(f"{fnum(s['bp'], 1)} bp", "cell"), chg(s.get("chg_1m") if m else s.get("chg_1d"), 1, " bp"),
                      P(f"{s.get('frequency', '')} · {s.get('date', '')}", "cell")])
    for c_ in ((d.get("credit") or {}).get("data") or [])[:4]:
        rrows.append([P(c_["name"], "cell"), P(f"{fnum(c_['value'] * 100, 0)} bp", "cell"), chg(c_.get("chg_1d_bp"), 0, " bp"), P(f"ICE BofA OAS · {c_.get('date', '')}", "cell")])
    story.append(table(["Instrument", "Level", "Daily change", "Source / date"], rrows, [6.4, 2.6, 2.8, 5.2]))
    if d.get("curves") and "_error" not in d["curves"]:
        story.append(_fig_to_img(curve_chart(d["curves"]), 17))
    story.append(P("Commodities", "h2"))
    story.append(table(QH, [r for r in (qrow(s) for s in ("BZ=F", "CL=F", "NG=F", "TTF=F", "GC=F", "SI=F", "PL=F", "HG=F", "ZW=F", "ZC=F", "KC=F", "CC=F")) if r], QW))
    story.append(P("Cryptocurrencies &amp; volatility", "h2"))
    story.append(table(QH, [r for r in (qrow(s) for s in ("BTC-USD", "ETH-USD", "SOL-USD", "^VIX", "^VVIX", "^MOVE", "^OVX", "^GVZ")) if r], QW))
    story.append(P("Data status: RT = real-time indicative; 10m/15m/20m = exchange delay; EOD = end of day. Sources: Yahoo Finance, US Treasury, "
                   "Deutsche Bundesbank, FRED (ICE BofA). “Pos. in range” = position of the last price within its 52-week range (calculated).", "small"))
    story.append(PageBreak())

    # ---------------- section 3: macro
    story.append(P("3. Macroeconomic analysis", "h1"))
    md = d.get("macro") or {}
    inds = md.get("indicators") or []
    countries = md.get("countries") or {}
    for cc in ("US", "EU", "GB", "CH", "CN", "JP"):
        rows = []
        for i in [x for x in inds if x["country"] == cc and x.get("last")][:9]:
            last, prev_ = i["last"], i.get("prev")
            delta = last["value"] - prev_["value"] if prev_ else None
            good = (-delta if i.get("higher_is") == "bad" else delta) if delta is not None else None
            u = "%" if i.get("unit") == "%" else "k" if i.get("unit") == "k" else ""
            cal = i.get("calendar") or {}
            rows.append([P(i["name"], "cell"), P(f"{fnum(last['value'], i.get('decimals', 2))}{u}", "cellb"), P(last["date"][:7], "cell"),
                         P(f"{fnum(prev_['value'], i.get('decimals', 2))}{u}" if prev_ else "—", "cell"),
                         P(f"<font color='{col(good)}'>{fsign(delta, i.get('decimals', 2))}</font>" if delta is not None else "—", "cell"),
                         P(cal.get("forecast") or "—", "cell"), P(i.get("source_label", ""), "cell")])
        if rows:
            story.append(P(f"{countries.get(cc, cc)}", "h2"))
            story.append(table(["Indicator", "Latest", "Period", "Previous", "Change", "Consensus", "Source"], rows, [5.4, 1.9, 1.5, 1.9, 1.7, 1.8, 2.8]))
    story.append(P("Central banks", "h2"))
    brow = []
    for b in (d.get("banks") or {}).get("banks", []):
        lc, nm = b.get("last_change"), b.get("next_meeting") or {}
        rate = (f"{fnum(b['lower'], 2)}–{fnum(b['rate'], 2)}%" if b.get("lower") is not None else f"{fnum(b.get('rate'), 2)}%") if b.get("rate") is not None else "—"
        brow.append([P(b["name"], "cellb"), P(rate, "cell"), P(f"{fsign(lc['bp'], 0, ' bp')} on {lc['date']}" if lc else "—", "cell"), P(nm.get("date") or "—", "cell")])
    story.append(table(["Central bank", "Policy rate", "Last change", "Next decision"], brow, [6.2, 3, 4.4, 3.4]))
    from .services import research as _r
    surp = _r.surprise_index(events)
    srows = [[P(ccy, "cellb"), P(str(v["beats"]), "cell"), P(str(v["misses"]), "cell"), P(str(v["inline"]), "cell"),
              P(f"<font color='{col(v['score'])}'>{fsign(v['score'], 0)}</font>" if v["score"] is not None else "—", "cell")]
             for ccy, v in surp["by_currency"].items()]
    if srows:
        story.append(P("Economic surprises this week (actual vs consensus)", "h2"))
        story.append(table(["Currency", "Beats", "Misses", "In line", "Net score"], srows, [3, 2, 2, 2, 2.5]))
        story.append(P(surp["method"], "small"))
    story.append(P("Why it matters (analytical interpretation, rule-based)", "h2"))
    interp = []
    us_cpi = next((i for i in inds if i["id"] == "US_CPI" and i.get("last") and i.get("prev")), None)
    if us_cpi:
        dlt = us_cpi["last"]["value"] - us_cpi["prev"]["value"]
        interp.append(f"US CPI inflation at {fnum(us_cpi['last']['value'], 1)}% ({fsign(dlt, 1, ' pp')} vs prior): "
                      + ("a re-acceleration argues against near-term Fed easing and supports the dollar and front-end yields." if dlt > 0
                         else "disinflation keeps the door open to easier policy, supportive for duration and equities." if dlt < 0 else "stable inflation leaves policy expectations unchanged."))
    us_u = next((i for i in inds if i["id"] == "US_UNRATE" and i.get("last") and i.get("prev")), None)
    if us_u:
        dlt = us_u["last"]["value"] - us_u["prev"]["value"]
        interp.append(f"US unemployment at {fnum(us_u['last']['value'], 1)}% ({fsign(dlt, 1, ' pp')}): " +
                      ("a rising jobless rate raises recession odds and pressure for rate cuts." if dlt > 0 else "a tight labour market supports consumption but limits room for cuts." if dlt <= 0 else ""))
    reg = (d.get("regime") or {}).get("macro")
    if reg:
        interp.append(f"US macro regime: <b>{reg['label']}</b>. {reg['method']}")
    for x in interp:
        story.append(P("• " + x))
    if geo:
        story.append(P("Geopolitical developments", "h2"))
        for n in geo:
            story.append(P(f"• <b>{n['title']}</b> — {n['source']}, {datetime.fromtimestamp(n['ts'] or 0, PARIS):%d %b %H:%M}. {WHY['geopolitics']}"))
    story.append(PageBreak())

    # ---------------- section 4: news
    story.append(P("4. Financial news", "h1"))
    items = ((d.get("news") or {}).get("data") or {}).get("items", [])
    rank = {"high": 3, "medium": 2, "low": 1}
    cutoff = now - 30 * 3600
    top = sorted([n for n in items if (n.get("ts") or 0) > cutoff], key=lambda n: (-rank.get(n["importance"], 0), -(len(n.get("also") or [])), -(n.get("ts") or 0)))[:14]
    for n in top:
        also = ", ".join(sorted({a["source"] for a in n.get("also") or []}))
        block = [P(f"<b>{n['title']}</b>"),
                 P(f"{n['source']}{' via Google News' if n.get('via') else ''} · {datetime.fromtimestamp(n['ts'] or 0, PARIS):%d %b %H:%M} · "
                   f"importance {n['importance']}{' · also covered by ' + also if also else ''}", "small")]
        if n.get("summary"):
            block.append(P(n["summary"][:260]))
        block.append(P(f"<i>Why it matters:</i> {why_it_matters(n)} <i>Potential impact:</i> {n.get('impact', '')}. "
                       f"<i>Asset classes:</i> {', '.join(n.get('tags', [])[:3])}.", "body"))
        block.append(Spacer(1, 0.18 * cm))
        story.append(KeepTogether(block))
    story.append(P("Headlines and short summaries from public RSS feeds (Google News search feeds for sources without their own feed). Full articles "
                   "remain with the publishers; no paywalled content is reproduced. “Why it matters” is a rule-based interpretation by topic.", "small"))
    story.append(PageBreak())

    # ---------------- section 5: technical levels
    story.append(P("5. Technical market levels", "h1"))
    trows = []
    for s, t in (d.get("tech") or {}).items():
        q = {"symbol": s, "price": t["last"]}
        dd = dec(q)
        nm = (qs.get(s) or {}).get("name") or s
        trows.append([P(nm[:22], "cellb"), P(fnum(t["last"], dd), "cell"),
                      P(" / ".join(fnum(x, dd) for x in t["supports"][:2]) or "—", "cell"),
                      P(" / ".join(fnum(x, dd) for x in t["resistances"][:2]) or "—", "cell"),
                      P(fnum(t["sma"][50], dd), "cell"), P(fnum(t["sma"][200], dd), "cell"),
                      P(f"{t['rsi14']:.0f}" if t.get("rsi14") is not None else "—", "cell"),
                      P(f"{fnum(t['low_52w'], dd)} – {fnum(t['high_52w'], dd)}", "cell"),
                      P(f"<font color='{col(t['score'])}'>{t['trend']}</font>", "cell")])
    story.append(table(["Instrument", "Last", "Support S1 / S2", "Resistance R1 / R2", "SMA 50", "SMA 200", "RSI", "52-week range", "Trend"],
                       trows, [3.0, 1.6, 2.6, 2.6, 1.5, 1.5, 0.9, 2.6, 2.0]))
    story.append(Spacer(1, 0.2 * cm))
    story.append(P("<b>Methodology.</b> All levels are computed from daily Yahoo Finance candles (last 2 years). Supports and resistances are swing lows/highs "
                   "(5-bar fractals over the last 250 sessions) clustered within 0.75 × ATR(14); S1/R1 are the nearest levels below/above the last price. "
                   "SMA = simple moving average; RSI = Wilder 14-day; trend score combines price vs 200-day MA, 50/200 MA cross, MACD (12/26/9) vs signal "
                   "and RSI extremes.", "small"))
    story.append(PageBreak())

    # ---------------- section 6: trading ideas
    story.append(P("6. Trading ideas", "h1"))
    story.append(P("<b>Read first.</b> These are <b>hypothetical, systematic setups</b> generated by fixed rules from market data — not investment advice and "
                   "not a recommendation to trade. An idea is only listed when trend, momentum and price levels agree and the reward/risk to the first "
                   "target is at least 1.5. <font color='#2563eb'>Facts</font> (prices, levels, rates) come from data providers; "
                   "<font color='#a855f7'>interpretations</font> are rule-based; entries, stops and targets are <i>scenarios</i>.", "small"))
    story.append(Spacer(1, 0.2 * cm))
    if not ideas:
        story.append(P("<b>No idea meets the evidence threshold today.</b> Trends and momentum are not aligned with acceptable reward/risk on the screened "
                       "instruments; forcing a trade would not be justified by the data."))
    for i in ideas:
        dcol = GREEN if i["direction"] == "LONG" else RED
        hdr = Table([[P(f"<font color='white'><b>{i['direction']}</b></font>", "cell"), P(f"<b>{i['name']}</b> · {i['class']}", "cellb"),
                      P(f"R/R {i['rr']:.1f}", "cellb")]], colWidths=[1.6 * cm, 12.4 * cm, 3 * cm])
        hdr.setStyle(TableStyle([("BACKGROUND", (0, 0), (0, 0), C(dcol)), ("BACKGROUND", (1, 0), (-1, 0), C(LIGHT)), ("TOPPADDING", (0, 0), (-1, -1), 3),
                                 ("BOTTOMPADDING", (0, 0), (-1, -1), 3)]))
        rows = [[P("Investment thesis", "label"), P(i["thesis"], "cell")], [P("Fundamental rationale", "label"), P(i["fundamental"], "cell")],
                [P("Macro rationale", "label"), P(i["macro"], "cell")], [P("Technical rationale", "label"), P(i["technical"], "cell")],
                [P("Entry zone", "label"), P(f"<b>{i['entry']}</b>", "cell")], [P("Stop / invalidation", "label"), P(f"<b>{i['stop']}</b>", "cell")],
                [P("Targets", "label"), P(f"<b>{i['targets']}</b>", "cell")], [P("Reward / risk", "label"), P(f"{i['rr']:.2f} (to first target, from mid-entry)", "cell")],
                [P("Main risks", "label"), P(i["risks"], "cell")], [P("Horizon", "label"), P(i["horizon"], "cell")]]
        body = Table(rows, colWidths=[3.4 * cm, 13.6 * cm])
        body.setStyle(TableStyle([("VALIGN", (0, 0), (-1, -1), "TOP"), ("LINEBELOW", (0, 0), (-1, -1), 0.25, C("#e5e7eb")),
                                  ("TOPPADDING", (0, 0), (-1, -1), 2), ("BOTTOMPADDING", (0, 0), (-1, -1), 2)]))
        story.append(KeepTogether([hdr, body, Spacer(1, 0.3 * cm)]))
    story.append(P("Stops: nearest support/resistance ± 0.25 ATR, at least 1 ATR from the price. Targets: next level beyond 1.5 × risk, otherwise 2 × and "
                   "3 × risk. Volatility and rates are covered via VIX/MOVE context and the TLT bond ETF.", "small"))
    story.append(PageBreak())

    # ---------------- section 7: upcoming events
    story.append(P("7. Upcoming events", "h1"))
    erows = []
    for e in [e for e in events if e["ts"] > now and e.get("impact") in ("high", "medium")][:28]:
        erows.append([P(f"{datetime.fromtimestamp(e['ts'], PARIS):%a %d %b %H:%M}", "cell"), P(e.get("currency", ""), "cellb"),
                      P(f"<font color='{RED if e['impact'] == 'high' else '#b45309'}'>{e['impact'].upper()}</font>", "cell"),
                      P(e["title"], "cell"), P(e.get("forecast") or "—", "cell"), P(e.get("previous") or "—", "cell")])
    if erows:
        story.append(P("Economic releases &amp; central-bank events (Paris time)", "h2"))
        story.append(table(["Date / time", "Ccy", "Impact", "Event", "Consensus", "Previous"], erows, [3.1, 1.2, 1.6, 7, 2, 2.1]))
    earn = d.get("earnings") if isinstance(d.get("earnings"), list) else []
    if earn:
        story.append(P("Earnings announcements (large caps followed by the terminal)", "h2"))
        story.append(table(["Date", "Company", "Ticker"], [[P(f"{datetime.fromtimestamp(x['ts'], PARIS):%a %d %b}", "cell"), P(x["name"], "cell"), P(x["symbol"], "cell")] for x in earn],
                           [3.4, 9, 4.6]))
    auc = d.get("auctions") if isinstance(d.get("auctions"), list) else []
    if auc:
        story.append(P("US Treasury auctions", "h2"))
        story.append(table(["Auction date", "Security", "Type", "Offering"], [[P(a["date"], "cell"), P(a.get("term") or "", "cell"), P(a.get("type") or "", "cell"),
                                                                             P(f"${float(a['amount']) / 1e9:,.0f}bn" if a.get("amount") else "—", "cell")] for a in auc],
                           [3.4, 5, 4, 4.6]))
    story.append(P("Geopolitical and political events are not scheduled in a structured free source; see the geopolitics headlines in sections 3 and 4. "
                   "Sources: Forex Factory weekly feed, central-bank calendars, Yahoo Finance (earnings dates), TreasuryDirect (auctions).", "small"))

    # ---------------- section 8: takeaways
    story.append(P("8. Final takeaways", "h1"))
    take = [("Overall outlook", f"{th['regime']} (risk score {fsign(sc, 0)}). Theme: {th['theme']}."),
            ("Main drivers", "; ".join(f"{(qs.get(s) or {}).get('name') or s} {fsign(pct(qs, s), 2, '%')}" for s in th["big"]) or "—"),
            ("Biggest risks", " ".join(risks[:2]) if risks else "No major scheduled risk in the next 72 hours.")]
    lv = []
    for s in ("^GSPC", "EURUSD=X", "^TNX", "GC=F", "BZ=F"):
        t = (d.get("tech") or {}).get(s)
        if t:
            dd = dec({"symbol": s, "price": t["last"]})
            lv.append(f"{(qs.get(s) or {}).get('name') or s}: S1 {fnum(t['supports'][0], dd) if t['supports'] else '—'} / R1 {fnum(t['resistances'][0], dd) if t['resistances'] else '—'}")
    take.append(("Key levels to watch", "; ".join(lv) or "—"))
    take.append(("Most interesting opportunities", "; ".join(f"{i['direction']} {i['name']} (R/R {i['rr']:.1f})" for i in ideas[:4]) or "None meets the threshold today."))
    for k, v in take:
        story.append(P(f"<b>{k}.</b> {v}"))
    story.append(P("Priorities for the trading day", "h2"))
    pri = [f"{datetime.fromtimestamp(e['ts'], PARIS):%H:%M} — {e['currency']} {e['title']} (consensus {e.get('forecast') or 'n/a'})"
           for e in events if now < e["ts"] < now + 18 * 3600 and e.get("impact") == "high"][:3]
    if lv:
        pri.append("Watch " + lv[0] + ".")
    if vixq.get("price"):
        pri.append(f"Monitor volatility: VIX {fnum(vixq['price'])} vs its regime thresholds (16 / 22 / 30).")
    for i, x in enumerate(pri[:5] or ["No high-impact release scheduled today; focus on price action around key levels."], 1):
        story.append(P(f"{i}. {x}"))
    story.append(Spacer(1, 0.5 * cm))
    story.append(P("Prepared automatically by Markets Terminal from public data sources (Yahoo Finance, FRED/ALFRED, US Treasury, Deutsche Bundesbank, ECB, "
                   "Eurostat, ONS, OECD, SNB, Cboe, CoinGecko, Forex Factory, public RSS feeds). Delayed data are flagged. For information only — "
                   "not investment advice.", "small"))

    # ---------------- page templates
    W, H = A4

    class NumberedCanvas(rl_canvas.Canvas):
        def __init__(self, *a, **k):
            super().__init__(*a, **k)
            self._states = []

        def showPage(self):
            self._states.append(dict(self.__dict__))
            self._startPage()

        def save(self):
            n = len(self._states)
            for st_ in self._states:
                self.__dict__.update(st_)
                if self._pageNumber > 1:
                    self.setFont("DV", 7)
                    self.setFillColor(C(GREY))
                    self.drawRightString(W - 1.6 * cm, 0.62 * cm, f"Page {self._pageNumber} / {n}")
                super().showPage()
            super().save()

    def cover(c, doc):
        c.saveState()
        c.setFillColor(C(NAVY))
        c.rect(0, H - 10.0 * cm, W, 10.0 * cm, stroke=0, fill=1)
        c.setFillColor(C(ACCENT))
        c.rect(0, H - 10.15 * cm, W, 0.15 * cm, stroke=0, fill=1)
        c.setFont("DV", 7)
        c.setFillColor(C(GREY))
        c.drawString(1.6 * cm, 1.0 * cm, "Markets Terminal · Daily Market Intelligence · For information only, not investment advice")
        c.restoreState()

    def page(c, doc):
        c.saveState()
        c.setFillColor(C(NAVY))
        c.rect(0, H - 1.25 * cm, W, 1.25 * cm, stroke=0, fill=1)
        c.setFont("DV-B", 8)
        c.setFillColor(colors.white)
        c.drawString(1.6 * cm, H - 0.8 * cm, "DAILY MARKET INTELLIGENCE")
        c.setFont("DV", 8)
        c.drawRightString(W - 1.6 * cm, H - 0.8 * cm, f"{gen:%A %d %B %Y} · generated {gen:%H:%M} Paris")
        c.setStrokeColor(C("#cbd5e1"))
        c.line(1.6 * cm, 1.4 * cm, W - 1.6 * cm, 1.4 * cm)
        c.setFont("DV", 7)
        c.setFillColor(C(GREY))
        c.drawString(1.6 * cm, 1.0 * cm, "Markets Terminal · Data: Yahoo Finance, FRED, Treasury, Bundesbank, ECB, Eurostat, Cboe, CoinGecko, RSS · Not investment advice")
        c.restoreState()

    doc = BaseDocTemplate(str(path), pagesize=A4, leftMargin=1.6 * cm, rightMargin=1.6 * cm, topMargin=1.8 * cm, bottomMargin=1.8 * cm,
                          title=f"Daily Market Intelligence — {gen:%Y-%m-%d}", author="Markets Terminal")
    fr_cover = Frame(1.6 * cm, 1.8 * cm, W - 3.2 * cm, H - 2.6 * cm, id="cover")
    fr = Frame(1.6 * cm, 1.8 * cm, W - 3.2 * cm, H - 3.6 * cm, id="main")
    doc.addPageTemplates([PageTemplate("cover", [fr_cover], onPage=cover), PageTemplate("main", [fr], onPage=page)])
    doc.build(story, canvasmaker=NumberedCanvas)
    return {"sentiment": th["regime"], "score": sc, "theme": th["theme"], "ideas": len(ideas), "data_ts": data_ts}


_LOOP = None


# ------------------------------------------------------------------ sales-desk morning brief (text)

async def morning_brief() -> dict:
    from . import main as api
    from .services import cycle, fxlab, ratelab

    async def safe(coro):
        try:
            return await coro
        except Exception:  # noqa: BLE001
            return None
    ov, fx, usd, cv, cy, cal = await asyncio.gather(safe(api.overview()), safe(fxlab.strength("1m")), safe(ratelab.us_curve_detail()),
                                                    safe(ratelab.credit_vol()), safe(cycle.cycle()), safe(api.calendar()))
    qs = {}
    for k in ("snapshot", "futures", "fx", "rates", "commodities", "vol", "crypto"):
        for q in (ov or {}).get(k) or []:
            qs.setdefault(q["symbol"], q)

    def q(s, nm, d_=2):
        x = qs.get(s) or {}
        return f"{nm} {fnum(x.get('price'), d_)} ({fsign(x.get('change_pct'), 2, '%')})" if x.get("price") is not None else None
    now = datetime.now(PARIS)
    risk = (ov or {}).get("risk") or {}
    L = [f"MORNING BRIEF CROSS-ASSET · {now:%A %d %B %Y}", "",
         f"Sentiment: {(risk.get('regime') or 'n/a').upper()} (cross-asset score {fsign(risk.get('score'), 0)}).", ""]
    eq = [x for x in (q("^GSPC", "S&P 500"), q("^NDX", "Nasdaq 100"), q("^STOXX50E", "Euro Stoxx 50"), q("^FCHI", "CAC 40"), q("^GDAXI", "DAX"), q("^N225", "Nikkei 225"), q("^HSI", "Hang Seng")) if x]
    if eq:
        L.append("• Equities: " + ", ".join(eq) + ".")
    u = (usd or {}).get("data") or {}
    if u.get("cards"):
        parts = [f"{c['label']} {fnum(c['value'], 3) + '%' if c['unit'] == '%' else fsign(c['value'], 0) + ' bp'} ({fsign(c['chg'], 1, ' bp')} {c['chg_label']})" for c in u["cards"]]
        L.append("• US rates: " + ", ".join(parts) + f". Curve over 1 month: {u.get('deformation', {}).get('1m', {}).get('reading', 'n/a')}.")
    fxl = [x for x in (q("EURUSD=X", "EUR/USD", 4), q("USDJPY=X", "USD/JPY", 2), q("GBPUSD=X", "GBP/USD", 4), q("EURCHF=X", "EUR/CHF", 4), q("DX-Y.NYB", "DXY", 2)) if x]
    if fxl:
        L.append("• FX: " + ", ".join(fxl) + ".")
    t = ((fx or {}).get("data") or {}).get("table") or []
    if t:
        L.append(f"• Currency strength (1M): strongest {t[0]['ccy']} {fsign(t[0]['strength'], 2, '%')}, weakest {t[-1]['ccy']} {fsign(t[-1]['strength'], 2, '%')}; "
                 + ", ".join(f"{r['ccy']} {r['trend'].lower()}" for r in t if r['trend'] != 'Stable')[:200] + ".")
    cm = [x for x in (q("BZ=F", "Brent"), q("CL=F", "WTI"), q("NG=F", "Nat Gas", 3), q("GC=F", "Gold"), q("HG=F", "Copper", 3)) if x]
    if cm:
        L.append("• Commodities: " + ", ".join(cm) + ".")
    c = (cv or {}).get("data") or {}
    lines = {r["symbol"]: r for r in c.get("lines", []) if not r.get("error")}
    vl = []
    for s, nm, unit in (("^VIX", "VIX", ""), ("^MOVE", "MOVE (rates vol)", ""), ("BAMLH0A0HYM2", "US HY OAS", " bp"), ("BAMLC0A0CM", "US IG OAS", " bp"), ("BAMLHE00EHYIOAS", "Euro HY OAS", " bp")):
        r = lines.get(s)
        if r:
            vl.append(f"{nm} {fnum(r['last'], 0 if unit else 2)}{unit} ({fsign(r.get('r1w'), 1, '%')} 1W)")
    if vl:
        L.append("• Vol & credit: " + ", ".join(vl) + ".")
    cr = [x for x in (q("BTC-USD", "Bitcoin", 0), q("ETH-USD", "Ethereum", 0)) if x]
    if cr:
        L.append("• Crypto: " + ", ".join(cr) + ".")
    L.append("")
    sig = [(abs(r.get("sigma_1d") or 0), r) for r in lines.values() if abs(r.get("sigma_1d") or 0) >= 1.5]
    if sig:
        L.append("Notable moves (in standard deviations): " + ", ".join(f"{r['name']} {fsign(r['r1d'], 2, '%')} ({fsign(r['sigma_1d'], 1)}σ)" for _, r in sorted(sig, key=lambda x: -x[0])[:5]) + ".")
    S = c.get("series") or {}
    if S.get("vix") and S.get("rv21"):
        L.append(f"Implied vs realised S&P vol: VIX {fnum(S['vix'][-1][1], 1)} vs realised {fnum(S['rv21'][-1][1], 1)}, variance premium {fsign(S['vix'][-1][1] - S['rv21'][-1][1], 1)} pt.")
    y = (cy or {}).get("data") or {}
    if y.get("current"):
        play = y["playbook"][y["current"]["phase"]]
        L.append(f"Macro regime: cycle phase {y['current']['phase']}, growth/inflation regime {y.get('current_regime') or 'n/a'}. Conventional playbook favours: {play['favour']}")
    evs = [e for e in ((cal or {}).get("data") or {}).get("events", []) if e["ts"] > time.time() and e.get("impact") == "high"][:6]
    if evs:
        L.append("Agenda: " + "; ".join(f"{datetime.fromtimestamp(e['ts'], PARIS):%d/%m} {e['currency']} {e['title']}" for e in evs) + ".")
    L += ["", "Sources: Yahoo Finance, FRED, ICE BofA, Cboe, Forex Factory. Rule-based interpretation; not investment advice."]
    return {"text": "\n".join(L), "generated_at": time.time()}


# ------------------------------------------------------------------ public API

async def generate(trigger: str = "manual", out_dir: Path | None = None) -> dict:
    global _LOOP
    if STATUS["running"]:
        raise core.ProviderError("A report is already being generated")
    STATUS["running"] = True
    try:
        _LOOP = asyncio.get_running_loop()
        d = await collect()
        out = out_dir or REPORT_DIR
        out.mkdir(parents=True, exist_ok=True)
        gen = datetime.fromtimestamp(d["generated_at"], PARIS)
        name = f"{gen:%Y-%m-%d_%H%M}_daily-market-intelligence.pdf"
        path = out / name
        from . import pdfreport
        meta = await asyncio.to_thread(pdfreport.build, d, path)
        meta["qc"] = pdfreport.validate(path, meta, d["generated_at"])
        meta.update({"file": name, "created": d["generated_at"], "trigger": trigger, "date": f"{gen:%Y-%m-%d}", "size": path.stat().st_size})
        path.with_suffix(".json").write_text(json.dumps(meta))
        STATUS.update({"last_success": time.time(), "last_error": None})
        if trigger == "auto":
            STATUS["last_auto_day"] = f"{gen:%Y-%m-%d}"
        return meta
    except Exception as e:  # noqa: BLE001
        STATUS.update({"last_error": str(e)[:300], "last_error_at": time.time()})
        log.exception("report generation failed")
        raise
    finally:
        STATUS["running"] = False


def archive() -> list[dict]:
    out = []
    for folder, origin in ((REPORT_DIR, "app"), (REPO_REPORTS, "scheduled (GitHub)")):
        if not folder.exists():
            continue
        for pdf in folder.glob("*.pdf"):
            meta = {}
            js = pdf.with_suffix(".json")
            if js.exists():
                try:
                    meta = json.loads(js.read_text())
                except ValueError:
                    meta = {}
            out.append({"file": pdf.name, "origin": origin, "date": meta.get("date") or pdf.name[:10], "created": meta.get("created") or pdf.stat().st_mtime,
                        "sentiment": meta.get("sentiment"), "theme": meta.get("theme"), "ideas": meta.get("ideas"), "trigger": meta.get("trigger", "auto"),
                        "size": pdf.stat().st_size, "qc": meta.get("qc")})
    return sorted(out, key=lambda x: -x["created"])


def find(name: str) -> Path | None:
    if "/" in name or ".." in name or not name.endswith(".pdf"):
        return None
    for folder in (REPORT_DIR, REPO_REPORTS):
        p = folder / name
        if p.exists():
            return p
    return None


def _has_report_for(day: str) -> bool:
    return any(r["date"] == day for r in archive())


async def scheduler_loop():
    """Generate the report at 07:30 Paris on weekdays (and catch up later that morning if the app was asleep)."""
    await asyncio.sleep(60)
    while True:
        try:
            now = datetime.now(PARIS)
            day = f"{now:%Y-%m-%d}"
            due = now.weekday() < 5 and (now.hour, now.minute) >= (7, 30) and now.hour < 12
            recent_fail = STATUS["last_error_at"] and time.time() - STATUS["last_error_at"] < 900
            if due and STATUS["last_auto_day"] != day and not STATUS["running"] and not recent_fail and not _has_report_for(day):
                log.info("scheduled report: generating for %s", day)
                await generate("auto")
            elif due and _has_report_for(day):
                STATUS["last_auto_day"] = day
        except Exception as e:  # noqa: BLE001
            log.warning("scheduled report failed: %s", e)
        await asyncio.sleep(60)


def status() -> dict:
    now = datetime.now(PARIS)
    nxt = now.replace(hour=7, minute=30, second=0, microsecond=0)
    if now >= nxt:
        nxt += timedelta(days=1)
    while nxt.weekday() >= 5:
        nxt += timedelta(days=1)
    return {**STATUS, "next_run": nxt.isoformat(), "schedule": "Every weekday at 07:30 Europe/Paris"}


def _cli():
    ap = argparse.ArgumentParser(description="Generate the Daily Market Intelligence PDF")
    ap.add_argument("--out", default=str(REPO_REPORTS))
    ap.add_argument("--only-at-paris-hour", type=int, default=None, help="exit unless the current Paris hour equals this value")
    a = ap.parse_args()
    if a.only_at_paris_hour is not None and datetime.now(PARIS).hour != a.only_at_paris_hour:
        print("Not the scheduled Paris hour; skipping.")
        return
    logging.basicConfig(level=logging.INFO)
    meta = asyncio.run(generate("auto", Path(a.out)))
    print(json.dumps(meta, indent=1))


if __name__ == "__main__":
    os.environ.setdefault("MT_ENABLE_STREAMING", "0")
    _cli()
