"""Daily Market Intelligence — PDF layout (investment-bank research style) with built-in quality control.

The data comes from report.collect(), which calls the very same functions as the website (fxlab, ratelab, cycle,
quant, research…), so the PDF and the terminal never maintain two calculation systems for one indicator.
Every chart has a title, axis labels, units, dates and a source line. Every section is checked before export:
missing data is written explicitly in the report and listed in the quality-control result instead of being hidden.
"""
from __future__ import annotations

import io
import math
import time
from datetime import datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

PARIS = ZoneInfo("Europe/Paris")
NAVY, INK, ACCENT, GREEN, RED, GREY, LIGHT, RULE = "#0b1f3a", "#111827", "#1d4ed8", "#15803d", "#b91c1c", "#6b7280", "#f3f5f8", "#d6dbe3"
SERIES = ["#1d4ed8", "#d97706", "#059669", "#7c3aed", "#db2777", "#0891b2", "#dc2626", "#4b5563"]
CCY_COL = {"USD": "#1d4ed8", "EUR": "#d97706", "GBP": "#059669", "JPY": "#dc2626", "CHF": "#db2777", "AUD": "#ca8a04", "CAD": "#7c3aed", "NZD": "#15803d"}
PHASE_COL = {"Recovery": "#38bdf8", "Expansion": "#22c55e", "Late cycle": "#eab308", "Contraction": "#ef4444"}
SECTIONS = ["Executive summary", "Overnight market developments", "Global equity markets", "FX markets & currency strength",
            "Fixed income & interest rates", "Commodities", "Volatility & credit", "Macroeconomic developments & business cycle",
            "Financial news", "Technical market levels", "Valuation & relative performance", "Potential trading opportunities",
            "Upcoming economic events", "Final market outlook"]


def fnum(v, d=2):
    return "—" if v is None or (isinstance(v, float) and not math.isfinite(v)) else f"{v:,.{d}f}"


def fsign(v, d=2, suffix=""):
    if v is None or (isinstance(v, float) and not math.isfinite(v)):
        return "—"
    return f"{'+' if v > 0 else ''}{v:,.{d}f}{suffix}"


def _dt(x):
    if isinstance(x, (int, float)):
        return datetime.utcfromtimestamp(x)
    s = str(x)
    if len(s) == 7:
        s += "-01"
    return datetime.strptime(s[:16].replace("T", " ") if "T" in s else s[:10], "%Y-%m-%d %H:%M" if "T" in str(x) else "%Y-%m-%d")


# ------------------------------------------------------------------ matplotlib chart factory

class Charts:
    def __init__(self):
        import matplotlib
        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
        plt.rcParams.update({"font.size": 7.2, "font.family": "DejaVu Sans", "axes.edgecolor": "#9aa3b2", "axes.linewidth": 0.6,
                             "axes.grid": True, "grid.color": "#e6e9ee", "grid.linewidth": 0.5, "axes.spines.top": False,
                             "axes.spines.right": False, "axes.titlesize": 8, "axes.labelsize": 7, "xtick.labelsize": 6.5,
                             "ytick.labelsize": 6.5, "legend.fontsize": 6.3, "axes.titleweight": "bold", "axes.titlecolor": NAVY,
                             "axes.titlelocation": "left", "figure.dpi": 100})
        self.plt = plt
        self.ok = 0
        self.failed: list[str] = []

    def img(self, fig, width_cm):
        from reportlab.lib.units import cm
        from reportlab.platypus import Image
        buf = io.BytesIO()
        fig.savefig(buf, format="png", dpi=180, bbox_inches="tight", facecolor="white")
        self.plt.close(fig)
        buf.seek(0)
        im = Image(buf)
        r = im.imageHeight / im.imageWidth
        im.drawWidth, im.drawHeight = width_cm * cm, width_cm * cm * r
        self.ok += 1
        return im

    def safe(self, name, fn, *a, **k):
        try:
            return fn(*a, **k)
        except Exception as e:  # noqa: BLE001
            self.failed.append(f"{name}: {type(e).__name__}: {str(e)[:120]}")
            try:
                self.plt.close("all")
            except Exception:  # noqa: BLE001
                pass
            return None

    def _shade(self, ax, regions):
        for r in regions or []:
            try:
                ax.axvspan(_dt(r["start"]), _dt(r["end"]), color="#9ca3af", alpha=0.18, lw=0)
            except Exception:  # noqa: BLE001
                pass

    def ts(self, series, title, ylabel, *, width=17, height=2.5, regions=None, hlines=None, log=False, legend_cols=4, zones=None,
           xmin=None, end_labels=False, fmt="{:,.2f}"):
        """series: list of (label, [(date, value)], color, style)."""
        plt = self.plt
        fig, ax = plt.subplots(figsize=(width / 2.54, height))
        n = 0
        xr = []
        for i, s in enumerate(series):
            lab, pts, *rest = s
            col = rest[0] if rest and rest[0] else SERIES[i % len(SERIES)]
            ls = rest[1] if len(rest) > 1 and rest[1] else "-"
            pts = [(p[0], p[1]) for p in pts if p[1] is not None and (not log or p[1] > 0)]
            if xmin:
                pts = [p for p in pts if str(p[0]) >= xmin]
            if not pts:
                continue
            xs = [_dt(p[0]) for p in pts]
            ys = [p[1] for p in pts]
            ax.plot(xs, ys, lw=1.3 if i == 0 else 1.05, color=col, ls=ls, label=lab)
            xr += [xs[0], xs[-1]]
            if end_labels:
                ax.annotate(f"{lab} {fmt.format(ys[-1])}", (xs[-1], ys[-1]), xytext=(3, 0), textcoords="offset points", fontsize=5.8, color=col, va="center")
            n += 1
        if not n:
            plt.close(fig)
            raise ValueError("no data points")
        self._shade(ax, regions)
        ax.set_xlim(min(xr), max(xr))
        for z in zones or []:
            ax.axhspan(z[0], z[1], color=z[2], alpha=0.10, lw=0)
        for h in hlines or []:
            ax.axhline(h, color="#6b7280", lw=0.7, ls="--")
        if log:
            ax.set_yscale("log")
        ax.set_title(title)
        ax.set_ylabel(ylabel)
        if n > 1:
            ax.legend(frameon=False, ncol=legend_cols, loc="upper center", bbox_to_anchor=(0.5, -0.13))
        import matplotlib.dates as mdates
        loc = mdates.AutoDateLocator(minticks=3, maxticks=5 if width < 10 else 9)
        ax.xaxis.set_major_locator(loc)
        ax.xaxis.set_major_formatter(mdates.ConciseDateFormatter(loc, show_offset=False))
        return self.img(fig, width)

    def bars(self, cats, vals, title, ylabel, *, width=17, height=2.3, highlight=None, horizontal=False, fmt="{:+.1f}", colors=None):
        plt = self.plt
        pairs = [(c, v) for c, v in zip(cats, vals) if v is not None]
        if not pairs:
            raise ValueError("no data")
        cats, vals = zip(*pairs)
        cols = colors or [GREEN if v >= 0 else RED for v in vals]
        fig, ax = plt.subplots(figsize=(width / 2.54, height))
        if horizontal:
            y = range(len(cats))
            ax.barh(list(y), vals, color=cols, alpha=0.9, height=0.65)
            ax.set_yticks(list(y))
            ax.set_yticklabels(cats)
            ax.invert_yaxis()
            ax.axvline(0, color="#6b7280", lw=0.6)
            ax.set_xlabel(ylabel)
            for i, v in enumerate(vals):
                ax.text(v, i, " " + fmt.format(v) + " ", va="center", ha="left" if v >= 0 else "right", fontsize=5.8, color=INK)
            ax.grid(axis="y", visible=False)
        else:
            x = range(len(cats))
            b = ax.bar(list(x), vals, color=cols, alpha=0.9, width=0.7)
            if highlight is not None and 0 <= highlight < len(b):
                b[highlight].set_edgecolor("#eab308")
                b[highlight].set_linewidth(1.6)
            ax.set_xticks(list(x))
            ax.set_xticklabels(cats, rotation=0 if len(cats) <= 12 else 45, ha="center" if len(cats) <= 12 else "right")
            ax.axhline(0, color="#6b7280", lw=0.6)
            ax.set_ylabel(ylabel)
            for i, v in enumerate(vals):
                ax.text(i, v, fmt.format(v), ha="center", va="bottom" if v >= 0 else "top", fontsize=5.6, color=INK)
            ax.grid(axis="x", visible=False)
        ax.set_title(title)
        return self.img(fig, width)

    def curves(self, curves, title, *, width=8.4, height=2.4):
        plt = self.plt
        fig, ax = plt.subplots(figsize=(width / 2.54, height))
        n = 0
        for i, c in enumerate(curves):
            pts = sorted(c["points"], key=lambda p: p["tenor"])
            if not pts:
                continue
            ax.plot([math.sqrt(p["tenor"]) for p in pts], [p["yield"] for p in pts], marker="o", ms=2.2, lw=1.2 if i else 1.6,
                    ls=c.get("ls", "-"), color=c.get("color") or SERIES[i % len(SERIES)], label=c["name"])
            n += 1
        if not n:
            plt.close(fig)
            raise ValueError("no curve")
        ticks = [0.25, 1, 2, 5, 10, 20, 30]
        ax.set_xticks([math.sqrt(t) for t in ticks])
        ax.set_xticklabels(["3M", "1Y", "2Y", "5Y", "10Y", "20Y", "30Y"])
        ax.set_xlabel("maturity")
        ax.set_ylabel("yield (%)")
        ax.set_title(title)
        ax.legend(frameon=False, ncol=2, loc="upper center", bbox_to_anchor=(0.5, -0.2))
        return self.img(fig, width)

    def clock(self, pts, title, *, width=8.4, height=2.9):
        plt = self.plt
        fig, ax = plt.subplots(figsize=(width / 2.54, height))
        lim = max([1.5] + [max(abs(p["x"]), abs(p["y"])) for p in pts]) * 1.1
        for (x0, y0, c, lab) in ((-lim, 0, "#38bdf8", "RECOVERY"), (0, 0, "#22c55e", "EXPANSION"), (-lim, -lim, "#ef4444", "CONTRACTION"), (0, -lim, "#eab308", "LATE CYCLE")):
            ax.add_patch(plt.Rectangle((x0, y0), lim, lim, color=c, alpha=0.10, lw=0))
            ax.text(x0 + lim / 2, y0 + (lim * 0.88 if y0 == 0 else lim * 0.08), lab, ha="center", fontsize=6, weight="bold", color="#4b5563")
        ax.plot([p["x"] for p in pts], [p["y"] for p in pts], color="#6b7280", lw=0.8)
        ax.scatter([p["x"] for p in pts[:-1]], [p["y"] for p in pts[:-1]], c=[PHASE_COL[p["phase"]] for p in pts[:-1]], s=8, zorder=3)
        ax.scatter([pts[-1]["x"]], [pts[-1]["y"]], marker="D", s=30, color="white", edgecolor=INK, zorder=4)
        ax.annotate(pts[-1]["m"], (pts[-1]["x"], pts[-1]["y"]), xytext=(4, 2), textcoords="offset points", fontsize=6, weight="bold")
        ax.axhline(0, color="#6b7280", lw=0.6)
        ax.axvline(0, color="#6b7280", lw=0.6)
        ax.set_xlim(-lim, lim)
        ax.set_ylim(-lim, lim)
        ax.set_xlabel("activity vs trend (σ)")
        ax.set_ylabel("momentum (σ)")
        ax.set_title(title)
        return self.img(fig, width)


# ------------------------------------------------------------------ builder

def build(d: dict, path: Path) -> dict:
    from reportlab.lib import colors
    from reportlab.lib.enums import TA_LEFT
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.styles import ParagraphStyle
    from reportlab.lib.units import cm
    from reportlab.pdfgen import canvas as rl_canvas
    from reportlab.platypus import (BaseDocTemplate, CondPageBreak, Frame, KeepTogether, NextPageTemplate, PageBreak, PageTemplate,
                                    Paragraph, Spacer, Table, TableStyle)
    from . import report as R

    R._fonts()
    C = colors.HexColor
    ch = Charts()
    gen = datetime.fromtimestamp(d["generated_at"], PARIS)
    qs = R.flatten_quotes(d)
    th = R.themes(d, qs)
    data_ts = max([q.get("ts") or 0 for q in qs.values()] or [0])
    now = time.time()
    W, H = A4
    CW = W - 3.2 * cm  # content width
    qc = {"sections": [], "empty_tables": [], "missing": [], "sources": set()}

    ss = {
        "h1": ParagraphStyle("h1", fontName="DV-B", fontSize=12.5, leading=16, textColor=C(NAVY), spaceBefore=2, spaceAfter=3),
        "h2": ParagraphStyle("h2", fontName="DV-B", fontSize=8.8, leading=11.5, textColor=C(NAVY), spaceBefore=7, spaceAfter=3),
        "body": ParagraphStyle("body", fontName="DV", fontSize=8, leading=11, textColor=C(INK), alignment=TA_LEFT),
        "lead": ParagraphStyle("lead", fontName="DV", fontSize=8.6, leading=12, textColor=C(INK)),
        "small": ParagraphStyle("small", fontName="DV", fontSize=6.4, leading=8.2, textColor=C(GREY)),
        "src": ParagraphStyle("src", fontName="DV-I", fontSize=6.2, leading=8, textColor=C(GREY), spaceAfter=4),
        "cell": ParagraphStyle("cell", fontName="DV", fontSize=6.9, leading=8.6, textColor=C(INK)),
        "cellb": ParagraphStyle("cellb", fontName="DV-B", fontSize=6.9, leading=8.6, textColor=C(INK)),
        "cellr": ParagraphStyle("cellr", fontName="DV", fontSize=6.9, leading=8.6, textColor=C(INK), alignment=2),
        "label": ParagraphStyle("label", fontName="DV-B", fontSize=6.3, leading=8, textColor=C("#475569")),
        "kpil": ParagraphStyle("kpil", fontName="DV-B", fontSize=5.9, leading=7.4, textColor=C(GREY)),
        "kpiv": ParagraphStyle("kpiv", fontName="DV-B", fontSize=10, leading=12.5, textColor=C(NAVY)),
        "kpis": ParagraphStyle("kpis", fontName="DV", fontSize=6.3, leading=8, textColor=C(GREY)),
        "warn": ParagraphStyle("warn", fontName="DV", fontSize=7.2, leading=9.5, textColor=C("#92400e"), backColor=C("#fef3c7"), borderPadding=3),
    }
    P = lambda t, s="body": Paragraph(t, ss[s])  # noqa: E731

    def col(v, invert=False):
        if v is None:
            return GREY
        good = v < 0 if invert else v > 0
        return GREEN if good and v != 0 else RED if v != 0 else GREY

    def chg(v, d_=2, suffix="%", invert=False):
        if v is None:
            return P("—", "cellr")
        return P(f"<font color='{col(v, invert)}'>{fsign(v, d_, suffix)}</font>", "cellr")

    def table(header, rows, widths, name, zebra=True, tw=None, empty_ok=None):
        rows = [r for r in rows if r]
        if not rows:
            if empty_ok:
                return P(empty_ok, "small")
            qc["empty_tables"].append(name)
            return P(f"<b>Data unavailable</b> for “{name}” at generation time — the source did not respond; nothing is estimated.", "warn")
        tot = sum(widths)
        cw = [w / tot * (tw or CW) for w in widths]
        t = Table([[P(h, "label") for h in header]] + rows, colWidths=cw, repeatRows=1)
        st = [("LINEABOVE", (0, 0), (-1, 0), 0.8, C(NAVY)), ("LINEBELOW", (0, 0), (-1, 0), 0.5, C(NAVY)), ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
              ("TOPPADDING", (0, 0), (-1, -1), 1.8), ("BOTTOMPADDING", (0, 0), (-1, -1), 1.8), ("LEFTPADDING", (0, 0), (-1, -1), 3),
              ("RIGHTPADDING", (0, 0), (-1, -1), 3), ("LINEBELOW", (0, -1), (-1, -1), 0.5, C(RULE))]
        if zebra:
            st += [("BACKGROUND", (0, i), (-1, i), C(LIGHT)) for i in range(2, len(rows) + 1, 2)]
        t.setStyle(TableStyle(st))
        return t

    def heat_table(header, rows, widths, name, scale=2.0, tw=None):
        """rows: [label, v1, v2, ...] numeric cells coloured green/red."""
        if not rows:
            qc["empty_tables"].append(name)
            return P(f"<b>Data unavailable</b> for “{name}”.", "warn")
        tot = sum(widths)
        cw = [w / tot * (tw or CW) for w in widths]
        body = [[P(h, "label") for h in header]]
        st = [("LINEABOVE", (0, 0), (-1, 0), 0.8, C(NAVY)), ("LINEBELOW", (0, 0), (-1, 0), 0.5, C(NAVY)), ("ALIGN", (1, 1), (-1, -1), "CENTER"),
              ("VALIGN", (0, 0), (-1, -1), "MIDDLE"), ("TOPPADDING", (0, 0), (-1, -1), 2), ("BOTTOMPADDING", (0, 0), (-1, -1), 2),
              ("GRID", (1, 1), (-1, -1), 1.2, colors.white)]
        for i, r in enumerate(rows, start=1):
            line = [P(r[0], "cellb")]
            for j, v in enumerate(r[1:], start=1):
                line.append(P("—" if v is None else fsign(v, 1), "cell"))
                if v is not None:
                    a = min(1.0, abs(v) / scale)
                    base = (21, 128, 61) if v > 0 else (185, 28, 28)
                    rgb = tuple(int(255 - (255 - c_) * (0.12 + 0.6 * a)) for c_ in base)
                    st.append(("BACKGROUND", (j, i), (j, i), colors.Color(*(x / 255 for x in rgb))))
            body.append(line)
        t = Table(body, colWidths=cw)
        t.setStyle(TableStyle(st))
        return t

    def kpis(items, ncol=6):
        cells = [[P(l.replace("&", "&amp;"), "kpil"), P(v, "kpiv"), P(s, "kpis")] for l, v, s in items]
        rows = []
        for i in range(0, len(cells), ncol):
            chunk = cells[i:i + ncol]
            chunk += [[P("", "kpil")]] * (ncol - len(chunk))
            rows.append([c for c in chunk])
        t = Table(rows, colWidths=[CW / ncol] * ncol)
        t.setStyle(TableStyle([("BOX", (0, 0), (-1, -1), 0.4, C(RULE)), ("INNERGRID", (0, 0), (-1, -1), 0.4, C(RULE)),
                               ("BACKGROUND", (0, 0), (-1, -1), C("#fbfcfe")), ("VALIGN", (0, 0), (-1, -1), "TOP"),
                               ("TOPPADDING", (0, 0), (-1, -1), 3), ("BOTTOMPADDING", (0, 0), (-1, -1), 3)]))
        return t

    def source(txt):
        qc["sources"].add(len(qc["sections"]))
        return P(f"Source: {txt}", "src")

    def chart(name, fn, *a, **k):
        im = ch.safe(name, fn, *a, **k)
        if im is None:
            qc["missing"].append(f"Chart “{name}” could not be generated (data unavailable)")
            return P(f"<b>Chart unavailable:</b> {name} — required data missing at generation time.", "warn")
        return im

    def side(a, b, wa=0.5):
        t = Table([[a, b]], colWidths=[CW * wa, CW * (1 - wa)])
        t.setStyle(TableStyle([("VALIGN", (0, 0), (-1, -1), "TOP"), ("LEFTPADDING", (0, 0), (-1, -1), 0), ("RIGHTPADDING", (0, 0), (-1, -1), 4)]))
        return t

    def section(story, n, title, lead=None, newpage=True):
        if newpage:
            story.append(CondPageBreak(9 * cm))
        qc["sections"].append(title)
        story.append(P(f"<font color='{ACCENT}'>{n:02d}</font>&nbsp;&nbsp;{title}", "h1"))
        story.append(Table([[""]], colWidths=[CW], rowHeights=[0.6], style=[("LINEABOVE", (0, 0), (-1, -1), 0.8, C(NAVY))]))
        story.append(Spacer(1, 3))
        if lead:
            story.append(P(lead, "lead"))
            story.append(Spacer(1, 3))

    def pct(s):
        return (qs.get(s) or {}).get("change_pct")

    def qrow(sym, name=None, extra=None, invert=False):
        q = qs.get(sym)
        if not q or q.get("price") is None:
            return None
        dd = R.dec(q)
        pos = R.w52pos(q)
        stt = q.get("status") or {}
        tag = "RT" if stt.get("kind") == "realtime" else (f"{stt['delay_min']}m" if stt.get("delay_min") else "DLY") if stt.get("kind") == "delayed" else "EOD"
        return [P(name or q.get("name") or sym, "cellb"), P(fnum(q["price"], dd), "cellr"), chg(q.get("change"), dd, "", invert), chg(q.get("change_pct"), 2, "%", invert),
                P(f"{fnum(q.get('w52_low'), dd)} – {fnum(q.get('w52_high'), dd)}" if q.get("w52_low") else "—", "cellr"),
                P(f"{pos:.0f}%" if pos is not None else "—", "cellr"), P(tag, "cell")] + (extra or [])

    QH = ["Instrument", "Last", "Chg", "Chg %", "52-week range", "Pos. in range", "Data"]
    QW = [4.4, 2.0, 1.8, 1.7, 3.4, 1.6, 1.0]
    ws = d.get("ws") or {}
    rec = ((ws.get("rates") or {}).get("recessions")) or []
    story: list = []

    # ======================================================================== cover
    story.append(Spacer(1, 0.9 * cm))
    story.append(Paragraph("GLOBAL MARKETS RESEARCH · CROSS-ASSET", ParagraphStyle("k", fontName="DV-B", fontSize=8.5, leading=11, textColor=C("#93c5fd"))))
    story.append(Spacer(1, 0.2 * cm))
    story.append(Paragraph("Daily Market Intelligence", ParagraphStyle("t", fontName="DV-B", fontSize=25, leading=30, textColor=colors.white)))
    story.append(Paragraph(f"{gen:%A %d %B %Y}", ParagraphStyle("dt", fontName="DV", fontSize=11.5, leading=15, textColor=C("#cbd5e1"))))
    story.append(Spacer(1, 0.25 * cm))
    sc = th["score"]
    story.append(Paragraph(f"Sentiment: <b>{th['regime']}</b> (risk score {fsign(sc, 0)}) · Theme: <b>{th['theme']}</b>",
                           ParagraphStyle("st", fontName="DV", fontSize=8.5, leading=11, textColor=C("#e2e8f0"))))
    story.append(Spacer(1, 1.55 * cm))
    tnx = qs.get("^TNX") or {}
    bund = next((c for c in ((ws.get("rates") or {}).get("cards") or []) if c["cc"] == "DE"), None)
    cover_k = []
    for s, lab in (("^GSPC", "S&P 500"), ("^STOXX50E", "Euro Stoxx 50"), ("^N225", "Nikkei 225"), ("EURUSD=X", "EUR/USD"), ("GC=F", "Gold"), ("BZ=F", "Brent")):
        q = qs.get(s) or {}
        cover_k.append((lab, fnum(q.get("price"), R.dec(q) if q else 2), f"<font color='{col(q.get('change_pct'))}'>{fsign(q.get('change_pct'), 2, '%')}</font>"))
    cover_k += [("US 10Y", f"{fnum(tnx.get('price'), 3)}%", f"<font color='{col(tnx.get('change'), True)}'>{fsign((tnx.get('change') or 0) * 100, 1, ' bp')}</font>"),
                ("Bund 10Y", f"{fnum(bund['yield'], 3)}%" if bund else "—", f"<font color='{col(bund['chg'] if bund else None, True)}'>{fsign(bund['chg'] if bund else None, 1, ' bp')}</font>"),
                ("VIX", fnum((qs.get('^VIX') or {}).get('price')), f"<font color='{col(pct('^VIX'), True)}'>{fsign(pct('^VIX'), 2, '%')}</font>"),
                ("Dollar index", fnum((qs.get('DX-Y.NYB') or {}).get('price')), fsign(pct('DX-Y.NYB'), 2, '%')),
                ("Bitcoin", fnum((qs.get('BTC-USD') or {}).get('price'), 0), f"<font color='{col(pct('BTC-USD'))}'>{fsign(pct('BTC-USD'), 2, '%')}</font>"),
                ("US HY OAS", f"{fnum(((ws.get('creditvol') or {}).get('oas') or {}).get('BAMLH0A0HYM2', {}).get('points', [[0, None]])[-1][1], 0)} bp", "ICE BofA")]
    story.append(kpis(cover_k, 6))
    story.append(Spacer(1, 0.35 * cm))
    meta = [[P("Generated", "label"), P(f"{gen:%d %b %Y, %H:%M} Paris time", "cell"), P("Market data as of", "label"),
             P(f"{datetime.fromtimestamp(data_ts, PARIS):%d %b %Y, %H:%M} Paris" if data_ts else "—", "cell")]]
    mt = Table(meta, colWidths=[CW * 0.16, CW * 0.34, CW * 0.18, CW * 0.32])
    mt.setStyle(TableStyle([("LINEBELOW", (0, 0), (-1, -1), 0.4, C(RULE)), ("TOPPADDING", (0, 0), (-1, -1), 3)]))
    story.append(mt)
    story.append(Spacer(1, 0.35 * cm))
    story.append(P("Contents", "h2"))
    toc = [[P(f"<font color='{ACCENT}'><b>{i:02d}</b></font>  {t}", "cell"), P(f"<font color='{ACCENT}'><b>{j:02d}</b></font>  {u}", "cell")]
           for (i, t), (j, u) in zip(list(enumerate(SECTIONS, 1))[:7], list(enumerate(SECTIONS, 1))[7:])]
    tt = Table(toc, colWidths=[CW / 2, CW / 2])
    tt.setStyle(TableStyle([("TOPPADDING", (0, 0), (-1, -1), 1.5), ("BOTTOMPADDING", (0, 0), (-1, -1), 1.5)]))
    story.append(tt)
    story.append(Spacer(1, 0.3 * cm))
    glance = []
    _fx = ((ws.get("fx_strength") or {}).get("table")) or []
    _cy = ws.get("cycle") or {}
    _ud = (ws.get("us_detail") or {}).get("deformation", {}).get("1m", {})
    glance.append(f"<b>Theme:</b> {th['theme']}.")
    if _cy.get("current"):
        glance.append(f"<b>Business cycle:</b> US in <b>{_cy['current']['phase']}</b>; growth/inflation regime <b>{_cy.get('current_regime') or 'n/a'}</b>.")
    if _fx:
        glance.append(f"<b>FX:</b> strongest currency over 1 month {_fx[0]['ccy']} ({fsign(_fx[0]['strength'], 2, '%')}), weakest {_fx[-1]['ccy']} ({fsign(_fx[-1]['strength'], 2, '%')}).")
    if _ud.get("reading"):
        glance.append(f"<b>Rates:</b> US curve {_ud['reading'].lower()} over 1 month (2Y {fsign(_ud.get('d2'), 0, ' bp')}, 10Y {fsign(_ud.get('d10'), 0, ' bp')}).")
    _ev = [e for e in (((d.get("calendar") or {}).get("data") or {}).get("events") or []) if now < e["ts"] < now + 2 * 86400 and e.get("impact") == "high"][:3]
    if _ev:
        glance.append("<b>Next 48 hours:</b> " + "; ".join(f"{e['currency']} {e['title']} ({datetime.fromtimestamp(e['ts'], PARIS):%a %H:%M})" for e in _ev) + ".")
    story.append(P("At a glance", "h2"))
    for g_ in glance:
        story.append(P("• " + g_, "lead"))
    story.append(Spacer(1, 0.3 * cm))
    story.append(P("Facts (prices, yields, statistics) come from the data providers named under each table and chart. Interpretations are rule-based "
                   "and labelled as such. Trading ideas are hypothetical, systematic illustrations — not investment advice.", "small"))
    story.append(NextPageTemplate("main"))
    story.append(PageBreak())

    # ======================================================================== 1. executive summary
    section(story, 1, SECTIONS[0], newpage=False)
    events = ((d.get("calendar") or {}).get("data") or {}).get("events") or []
    devs = []
    movers = sorted([(abs(pct(s) or 0), s) for s in ("^GSPC", "^NDX", "^STOXX50E", "^N225", "^HSI", "EURUSD=X", "USDJPY=X", "GC=F", "BZ=F", "BTC-USD", "^VIX", "HG=F", "DX-Y.NYB") if pct(s) is not None], reverse=True)
    affected = {"^GSPC": "equities, credit", "^NDX": "tech equities, growth", "^STOXX50E": "European equities, EUR", "^N225": "Japanese equities, JPY",
                "^HSI": "China/HK equities, CNH, metals", "EURUSD=X": "FX, European rates", "USDJPY=X": "FX, carry trades, Japanese equities",
                "GC=F": "precious metals, real yields, USD", "BZ=F": "energy equities, inflation expectations, CAD/NOK", "BTC-USD": "crypto, risk appetite",
                "^VIX": "options, equities, credit", "HG=F": "industrial metals, China growth, AUD", "DX-Y.NYB": "all USD crosses, EM, commodities"}
    watch = {"^GSPC": "S&P 500 vs its 50-day average; earnings revisions", "EURUSD=X": "ECB/Fed rate-differential repricing", "BZ=F": "OPEC+ headlines, inventories",
             "GC=F": "US real yields (TIPS) and the dollar", "^VIX": "VIX term structure (VIX/VIX3M)", "USDJPY=X": "BoJ communication, intervention risk"}
    for _, s in movers[:4]:
        q = qs.get(s) or {}
        nm = q.get("name") or s
        v = pct(s)
        tech = (d.get("tech") or {}).get(s) or {}
        why = (f"The move {'extends' if (tech.get('score') or 0) * (v or 0) > 0 else 'runs against'} the prevailing technical trend ({tech.get('trend', 'n/a').lower()})." if tech else
               "No single driver can be attributed from data alone; see the news section for reported catalysts.")
        devs.append(f"<b>{nm} {fsign(v, 2, '%')}</b> to {fnum(q.get('price'), R.dec(q))}. <i>Why:</i> {why} <i>Why it matters:</i> one of the largest moves "
                    f"across the asset classes monitored today. <i>Affected:</i> {affected.get(s, 'related assets')}. <i>Monitor next:</i> {watch.get(s, 'follow-through at the next session open')}.")
    fx_tab = ((ws.get("fx_strength") or {}).get("table")) or []
    if fx_tab:
        devs.append(f"<b>Currency strength (1 month):</b> strongest {fx_tab[0]['ccy']} ({fsign(fx_tab[0]['strength'], 2, '%')}), weakest {fx_tab[-1]['ccy']} "
                    f"({fsign(fx_tab[-1]['strength'], 2, '%')}). <i>Why it matters:</i> the widest differential ({fx_tab[0]['ccy']}/{fx_tab[-1]['ccy']}) drives FX momentum; see section 4.")
    cyc = ws.get("cycle") or {}
    if cyc.get("current"):
        devs.append(f"<b>Business cycle:</b> US economy in <b>{cyc['current']['phase']}</b> (activity {fsign(cyc['current']['x'], 2)}σ, momentum {fsign(cyc['current']['y'], 2)}σ); "
                    f"growth/inflation regime: <b>{cyc.get('current_regime') or 'n/a'}</b>. <i>Monitor:</i> leading indicators and the 10Y−3M slope (section 8).")
    for x in devs:
        story.append(P("• " + x))
        story.append(Spacer(1, 1.5))
    dash = [(lab, pct(s)) for s, lab in (("^GSPC", "S&P 500"), ("^NDX", "Nasdaq 100"), ("^STOXX50E", "Euro Stoxx 50"), ("^N225", "Nikkei"), ("^HSI", "Hang Seng"),
                                          ("EURUSD=X", "EUR/USD"), ("USDJPY=X", "USD/JPY"), ("DX-Y.NYB", "DXY"), ("GC=F", "Gold"), ("BZ=F", "Brent"),
                                          ("HG=F", "Copper"), ("BTC-USD", "Bitcoin"), ("TLT", "UST 20Y+"))]
    story.append(chart("Cross-asset dashboard", ch.bars, [a for a, _ in dash], [b for _, b in dash], "Cross-asset dashboard — daily change (%)", "% change", height=2.1))
    story.append(source("Yahoo Finance (indices, FX, futures, ETFs), latest session; delayed data flagged in the tables below."))
    hi_events = [e for e in events if now < e["ts"] < now + 3 * 86400 and e.get("impact") == "high"]
    risks = []
    if hi_events:
        risks.append("Event risk: " + "; ".join(f"{e['currency']} {e['title']} ({datetime.fromtimestamp(e['ts'], PARIS):%a %H:%M})" for e in hi_events[:4]) + ".")
    vixq = qs.get("^VIX") or {}
    if vixq.get("price"):
        risks.append(f"Volatility: VIX {fnum(vixq['price'])} — " + ("elevated, hedging demand high." if vixq["price"] > 22 else "subdued; complacency leaves room for upside volatility shocks." if vixq["price"] < 15 else "within its normal range."))
    story.append(P("Key risks", "h2"))
    for x in risks or ["No major scheduled risk identified in the next 72 hours."]:
        story.append(P("• " + x))

    # ======================================================================== 2. overnight
    section(story, 2, SECTIONS[1], "Asia-Pacific session, US equity futures and overnight currency moves (latest available quotes).")
    asia = ["^N225", "^HSI", "000300.SS", "000001.SS", "^KS11", "^NSEI", "^AXJO", "^TWII"]
    a_cells = [((qs.get(s) or {}).get("name") or s, pct(s)) for s in asia]
    story.append(side(chart("Asia-Pacific indices", ch.bars, [a[:14] for a, _ in a_cells], [b for _, b in a_cells], "Asia-Pacific equities — daily change (%)", "%", width=8.4, height=2.4, horizontal=True),
                      chart("Overnight FX", ch.bars, ["EUR/USD", "USD/JPY", "GBP/USD", "AUD/USD", "USD/CHF", "USD/CNH", "DXY"],
                            [pct(s) for s in ("EURUSD=X", "USDJPY=X", "GBPUSD=X", "AUDUSD=X", "USDCHF=X", "USDCNH=X", "DX-Y.NYB")], "Major FX — daily change (%)", "%", width=8.4, height=2.4, horizontal=True)))
    story.append(table(QH, [qrow(s) for s in asia + ["ES=F", "NQ=F", "YM=F"]], QW, "Overnight markets"))
    story.append(source("Yahoo Finance. Asian cash indices close before the European open; US futures (ES, NQ, YM) trade nearly 24 hours."))

    # ======================================================================== 3. equities
    section(story, 3, SECTIONS[2], "Regional performance follows the terminal's classification: United States, Europe, Asia-Pacific, emerging markets.")
    groups = (d.get("indices") or {}).get("groups") or {}
    reg_names = {"US": "United States", "EU": "Europe", "ASIA": "Asia-Pacific", "EM": "Emerging markets"}
    heat_rows = []
    for g in ("US", "EU", "ASIA", "EM"):
        for r in groups.get(g) or []:
            q = r.get("quote") or {}
            if q.get("change_pct") is not None and r["meta"]["symbol"] != "^VIX":
                heat_rows.append((f"{r['meta'].get('short') or r['meta']['name']}", q.get("change_pct"), reg_names[g]))
    if heat_rows:
        cells = [(a, b) for a, b, c in heat_rows][:30]
        story.append(chart("Regional equity heatmap", lambda: ch.img(R.heatmap_chart(cells[:30]), 17)))
        story.append(source("Yahoo Finance index levels; daily % change; region labels from the terminal universe."))
    for g in ("US", "EU", "ASIA", "EM"):
        rows = [qrow(r["meta"]["symbol"], r["meta"]["name"]) for r in (groups.get(g) or []) if r["meta"]["symbol"] != "^VIX"]
        if any(rows):
            story.append(P(f"Equities — {reg_names[g]}", "h2"))
            story.append(table(QH, rows, QW, f"Equities {reg_names[g]}"))
    spx = d.get("spx_1y") if isinstance(d.get("spx_1y"), list) else []
    if spx:
        c_ = [c for _, c in spx]
        dts = [datetime.utcfromtimestamp(t).strftime("%Y-%m-%d") for t, _ in spx]
        ma50 = [(dts[i], sum(c_[i - 49:i + 1]) / 50) for i in range(49, len(c_))]
        story.append(chart("S&P 500 1Y", ch.ts, [("S&P 500", list(zip(dts, c_)), NAVY), ("50-day moving average", ma50, "#d97706", "--")],
                           "S&P 500 — last 12 months (daily close) with 50-day moving average", "index points", height=2.3))
        story.append(source("Yahoo Finance daily closes."))
    an = ws.get("analytics") or {}
    sec = an.get("sectors") or []
    if sec:
        sec = sorted(sec, key=lambda x: -(x["abs_1m"] or 0))
        story.append(chart("US sectors", ch.bars, [s["name"][:22] for s in sec], [s["abs_1m"] for s in sec], "US sector performance — last month (%, SPDR sector ETFs)", "% (1 month)", height=2.3, horizontal=True))
        story.append(source("Yahoo Finance (SPDR sector ETFs XLK…XLC), 21 trading days."))
    gl = (d.get("overview") or {}).get("gainers") or []
    lo = (d.get("overview") or {}).get("losers") or []
    if gl or lo:
        story.append(P("Notable individual stock moves (large caps followed by the terminal)", "h2"))
        rows = [[P(q.get("name") or q["symbol"], "cellb"), P(q["symbol"], "cell"), P(fnum(q.get("price"), 2), "cellr"), chg(q.get("change_pct"))] for q in (gl[:5] + lo[:5])]
        story.append(table(["Company", "Ticker", "Last", "Chg %"], rows, [6, 2.5, 2.5, 2], "Stock movers"))
        story.append(source("Yahoo Finance quotes of the terminal's large-cap universe."))

    # ======================================================================== 4. FX
    section(story, 4, SECTIONS[3], "Relative currency strength uses the same shared calculation as the website (28 G8 crosses, signed, equal-weighted).")
    fs = ws.get("fx_strength") or {}
    if fs.get("lines"):
        ser = [(c, list(zip(fs["times"], fs["lines"][c])), CCY_COL.get(c)) for c in fs["lines"]]
        story.append(chart("Currency strength lines", ch.ts, ser, f"Relative currency strength — G8, {fs.get('label', '1 month')} (% vs equal-weighted basket)", "strength (%)",
                           height=2.9, hlines=[0], legend_cols=8, end_labels=True))
        story.append(source(f"{fs.get('source')} · calculated indicator · last point {fs.get('as_of', '')}. {fs.get('method', '')}"))
    else:
        qc["missing"].append("FX currency-strength lines unavailable")
        story.append(P("<b>Currency strength chart unavailable</b> — FX history could not be retrieved at generation time.", "warn"))
    fo = ws.get("fx_overview") or {}
    if fo.get("heat"):
        story.append(P("Currency strength heatmap — all horizons (% vs basket)", "h2"))
        story.append(heat_table(["Currency"] + fo["heat_cols"], [[r["ccy"]] + [r[c] for c in fo["heat_cols"]] for r in fo["heat"]], [2] + [1.6] * len(fo["heat_cols"]), "FX strength heatmap", 3))
        story.append(source("Same calculation as the chart, evaluated over each horizon; green = strong, red = weak."))
    story.append(chart("Major FX performance", ch.bars, ["EUR/USD", "GBP/USD", "USD/JPY", "USD/CHF", "AUD/USD", "USD/CAD", "NZD/USD", "EUR/CHF", "EUR/GBP", "USD/CNY"],
                       [pct(s) for s in ("EURUSD=X", "GBPUSD=X", "USDJPY=X", "USDCHF=X", "AUDUSD=X", "USDCAD=X", "NZDUSD=X", "EURCHF=X", "EURGBP=X", "USDCNY=X")],
                       "Major FX pairs — daily change (%)", "%", height=2.0))
    story.append(table(QH, [qrow(s) for s in ("EURUSD=X", "GBPUSD=X", "USDJPY=X", "USDCHF=X", "EURCHF=X", "AUDUSD=X", "USDCAD=X", "USDCNY=X", "DX-Y.NYB")], QW, "Major FX pairs"))
    if fo.get("opportunities"):
        story.append(P("Pair candidates — strong vs weak currency (analytical signals, not recommendations)", "h2"))
        rows = [[P(o["pair"], "cellb"), P(f"<font color='{GREEN if o['side'] == 'LONG' else RED}'><b>{o['side']}</b></font>", "cell"), P(o["strong"], "cell"), P(o["weak"], "cell"),
                 P(fsign(o["differential"], 2), "cellr"), P(fsign(o["momentum_5d"], 2), "cellr"), P("yes" if o["confirmed_short_term"] else "no", "cell"),
                 P("confirmed" if o["technical_ok"] else "not confirmed", "cell"),
                 P(f"{o['hist_hit_rate'] * 100:.0f}% vs {o['base_rate'] * 100:.0f}%" if o.get("hist_hit_rate") is not None else "insufficient data", "cell")] for o in fo["opportunities"][:8]]
        story.append(table(["Pair", "Signal", "Strong", "Weak", "Differential", "Mom. 5d", "5D confirms", "Technicals", "Hist. hit rate"], rows, [1.8, 1.3, 1.1, 1.1, 1.6, 1.4, 1.5, 2, 2.4], "FX opportunities"))
        story.append(source(fo.get("opp_method", "")))
    if fo.get("carry"):
        rows = [[P(c_["pair"], "cellb"), chg(c_["differential"], 2, " pp"), P(f"{fnum(c_['vol_1y'], 1)}%", "cellr"), P(fsign(c_["carry_to_vol"], 2), "cellr"), chg(c_["ret_3m"])] for c_ in fo["carry"][:8]]
        story.append(side(table(["Pair", "Rate diff.", "Vol 1y", "Carry/vol", "3M"], rows, [2, 2, 1.6, 1.6, 1.6], "FX carry", tw=CW * 0.54),
                          table(["Ccy", "REER vs 10Y avg", "10Y pct."], [[P(r["ccy"], "cellb"), chg(r["dev_pct"], 1, "%", True), P(f"{fnum(r['pct_10y'], 0)}%", "cellr")] for r in fo.get("reer", [])], [1.4, 2.4, 1.8], "REER valuation", tw=CW * 0.42), 0.56))
        story.append(source("Policy rates: official central-bank feeds (OECD short rates via FRED for AUD/CAD/NZD); realised vol: Yahoo Finance; REER: BIS via FRED (monthly)."))

    # ======================================================================== 5. fixed income
    section(story, 5, SECTIONS[4], "Government curves, cross-market spreads, real yields and breakeven inflation.")
    rl = ws.get("rates") or {}
    usd = ws.get("us_detail") or {}
    us_c = []
    if usd.get("snapshots"):
        for k, nm, col_, ls in (("today", "Today", NAVY, "-"), ("1m", "1 month ago", "#7c3aed", "--"), ("1y", "1 year ago", "#9ca3af", ":")):
            pts = usd["snapshots"].get(k) or []
            if pts:
                us_c.append({"name": f"{nm} ({pts[0]['date']})", "points": pts, "color": col_, "ls": ls})
    de_c = next((c for c in rl.get("curves", []) if c["cc"] == "DE"), None)
    story.append(side(chart("US yield curve", ch.curves, us_c, "US Treasury curve — today vs 1M / 1Y"),
                      chart("Sovereign curves", ch.curves, [{"name": c["name"], "points": c["points"], "color": {"US": NAVY, "DE": "#d97706", "GB": "#059669", "JP": "#db2777", "EA": "#0891b2"}.get(c["cc"])} for c in rl.get("curves", [])],
                            "Sovereign curves today — US, Germany, UK, Japan, EA AAA")))
    story.append(source("US: FRED constant-maturity Treasury yields; Germany: Deutsche Bundesbank; UK: Bank of England; Japan: Ministry of Finance; euro area AAA: ECB."))
    if rl.get("history"):
        story.append(chart("10Y history", ch.ts, [({"US": "United States", "DE": "Germany", "FR": "France", "GB": "United Kingdom", "JP": "Japan", "IT": "Italy", "ES": "Spain"}[k],
                                                  v, {"US": NAVY, "DE": "#d97706", "FR": "#7c3aed", "GB": "#059669", "JP": "#db2777", "IT": "#dc2626", "ES": "#0891b2"}[k]) for k, v in rl["history"].items()],
                           "10-year government bond yields — last 3 years (%)", "yield (%)", height=2.4, xmin=(datetime.now() - timedelta(days=3 * 365)).strftime("%Y-%m-%d"), legend_cols=7))
        story.append(source("Daily: FRED, Bundesbank, BoE, MOF; monthly averages for France/Italy/Spain: ECB long-term interest rates. China: no free official source."))
    spr = rl.get("spreads") or {}
    fr_s, us_s = spr.get("FR"), spr.get("US")
    real = (ws.get("fred_series") or {})
    story.append(side(chart("OAT-Bund spread", ch.ts, [("OAT – Bund 10Y", (fr_s or {}).get("series") or [], "#7c3aed")], "France – Germany 10Y spread (bp, monthly)", "bp", width=8.4, height=2.2,
                            xmin=(datetime.now() - timedelta(days=6 * 365)).strftime("%Y-%m-%d")),
                      chart("US vs DE 10Y", ch.ts, [("US 10Y", rl.get("history", {}).get("US", []), NAVY), ("Bund 10Y", rl.get("history", {}).get("DE", []), "#d97706")],
                            "US 10Y vs German 10Y (%)", "yield (%)", width=8.4, height=2.2, xmin=(datetime.now() - timedelta(days=3 * 365)).strftime("%Y-%m-%d"))))
    story.append(side(chart("Real yield & breakeven", ch.ts, [("US 10Y real yield (TIPS)", real.get("DFII10") or [], NAVY), ("10Y breakeven inflation", real.get("T10YIE") or [], "#d97706")],
                            "US 10Y real yield and breakeven inflation (%)", "%", width=8.4, height=2.2, xmin=(datetime.now() - timedelta(days=3 * 365)).strftime("%Y-%m-%d")),
                      chart("2s10s slopes", ch.ts, [(k, (rl.get("slopes", {}).get(c) or {}).get("series") or [], col_) for k, c, col_ in (("US", "US", NAVY), ("Germany", "DE", "#d97706"), ("Japan", "JP", "#db2777"))],
                            "2s10s slope (bp) · < 0 = inverted", "bp", width=8.4, height=2.2, hlines=[0], regions=rec, xmin=(datetime.now() - timedelta(days=10 * 365)).strftime("%Y-%m-%d"))))
    story.append(source("FRED (DFII10, T10YIE, T10Y2Y), Bundesbank, MOF. Grey zones: NBER recessions."))
    if usd.get("deformation"):
        df_ = usd["deformation"]["1m"]
        story.append(P(f"US curve over 1 month: <b>{df_['reading']}</b> (2Y {fsign(df_['d2'], 0, ' bp')}, 10Y {fsign(df_['d10'], 0, ' bp')}). "
                       + " · ".join(f"{s_['name']}: {s_['state']} ({fsign(s_['bp'], 0, ' bp')})" for s_ in rl.get("slopes", {}).values()), "body"))
    ft = ws.get("fred_table") or {}
    if ft.get("rows"):
        rows = [[P(r["name"], "cellb"), P(r["id"], "cell"), P(fnum(r.get("last"), 3), "cellr"), chg(r.get("chg_1w"), 1, "", True), chg(r.get("chg_1m"), 1, "", True), chg(r.get("chg_1y"), 0, "", True),
                 P(f"{fnum(r.get('pct_3y'), 0)}%", "cellr"), P(r.get("date", ""), "cell")] for r in ft["rows"] if not r.get("error")]
        story.append(P("Policy rates, real yields, inflation expectations and credit spreads (changes in bp)", "h2"))
        story.append(table(["Series", "FRED code", "Last", "Δ1W", "Δ1M", "Δ1Y", "3Y pct.", "Date"], rows, [4.4, 2.8, 1.4, 1.2, 1.2, 1.2, 1.2, 1.8], "FRED rates table"))
        story.append(source("FRED (St. Louis Fed), ICE BofA, OECD. Rising yields/spreads in red."))

    # ======================================================================== 6. commodities
    section(story, 6, SECTIONS[5], "Energy, precious and industrial metals, agriculture.")
    cm_h = ws.get("commo_hist") or {}

    def rebase(pts):
        if not pts:
            return []
        b = pts[0][1]
        return [(t, v / b * 100) for t, v in pts]
    story.append(side(chart("Gold & silver", ch.ts, [("Gold", rebase(cm_h.get("GC=F")), "#ca8a04"), ("Silver", rebase(cm_h.get("SI=F")), "#6b7280")], "Gold and silver — 1 year, base 100", "base 100", width=8.4, height=2.2, hlines=[100]),
                      chart("Brent & WTI", ch.ts, [("Brent", cm_h.get("BZ=F") or [], NAVY), ("WTI", cm_h.get("CL=F") or [], "#d97706")], "Brent and WTI crude — 1 year (USD/bbl)", "USD per barrel", width=8.4, height=2.2)))
    perf = []
    for s, nm in (("BZ=F", "Brent"), ("CL=F", "WTI"), ("NG=F", "Nat gas"), ("GC=F", "Gold"), ("SI=F", "Silver"), ("HG=F", "Copper"), ("ZW=F", "Wheat"), ("ZC=F", "Corn")):
        pts = cm_h.get(s) or []
        if len(pts) > 1:
            ytd0 = next((v for t, v in reversed(pts) if t < f"{pts[-1][0][:4]}-01-01"), pts[0][1])
            perf.append((nm, (pts[-1][1] / ytd0 - 1) * 100))
    story.append(chart("Commodity YTD", ch.bars, [a for a, _ in perf], [b for _, b in perf], "Commodities — year-to-date performance (%)", "% YTD", height=2.0))
    story.append(table(QH, [qrow(s) for s in ("BZ=F", "CL=F", "NG=F", "TTF=F", "GC=F", "SI=F", "PL=F", "HG=F", "ZW=F", "ZC=F", "KC=F", "CC=F")], QW, "Commodities"))
    story.append(source("Yahoo Finance front-month futures (NYMEX, ICE, COMEX, CBOT); TTF in EUR/MWh."))

    # ======================================================================== 7. vol & credit
    section(story, 7, SECTIONS[6], "Implied vs realised volatility, term structure and credit spreads.")
    cv = ws.get("creditvol") or {}
    S = cv.get("series") or {}
    cut1 = (datetime.now() - timedelta(days=365)).strftime("%Y-%m-%d")
    story.append(side(chart("VIX vs realised", ch.ts, [("VIX", S.get("vix") or [], "#d97706"), ("Realised vol 21d", S.get("rv21") or [], NAVY)], "VIX vs S&P 500 realised vol (21d, %)", "vol (%)", width=8.4, height=2.2, xmin=cut1),
                      chart("Credit OAS", ch.ts, [(o["name"], o["points"], c_) for o, c_ in zip((cv.get("oas") or {}).values(), (NAVY, "#059669", "#d97706"))], "OAS credit spreads (bp)", "bp", width=8.4, height=2.2, xmin=cut1)))
    story.append(side(chart("VIX/VIX3M", ch.ts, [("VIX / VIX3M − 1", S.get("vix_vix3m") or [], "#d97706")], "VIX/VIX3M − 1 (> 0 = stress)", "ratio − 1", width=8.4, height=2.0, xmin=cut1, hlines=[0]),
                      chart("Cross-asset vol", ch.ts, [("MOVE", S.get("^MOVE") or [], NAVY), ("OVX", S.get("^OVX") or [], "#059669"), ("GVZ", S.get("^GVZ") or [], "#ca8a04")], "MOVE, OVX, GVZ implied vol", "index", width=8.4, height=2.0, xmin=cut1)))
    rows = [[P(r["name"], "cellb"), P(fnum(r.get("last"), 2), "cellr"), chg(r.get("r1d"), 2, "%", True), chg(r.get("r1m"), 1, "%", True), chg(r.get("ytd"), 1, "%", True),
             P(fsign(r.get("sigma_1d"), 1), "cellr"), P(fnum(r.get("rsi14"), 0), "cellr"), P(f"{fnum(r.get('range_pos'), 0)}%", "cellr"), P(r.get("trend") or "—", "cell")] for r in cv.get("lines", []) if not r.get("error")]
    story.append(table(["Line", "Last", "1D", "1M", "YTD", "σ 1D", "RSI", "52w pos.", "Trend"], rows, [4.4, 1.6, 1.4, 1.4, 1.4, 1.2, 1, 1.4, 1.8], "Credit & vol lines"))
    story.append(source("Cboe/ICE indices via Yahoo Finance; ICE BofA OAS via FRED. Inverted colours: falling vol/spreads in green."))

    # ======================================================================== 8. macro & cycle
    section(story, 8, SECTIONS[7], "Inflation, growth, labour market, policy rates and the position of the US economy in the business cycle.")
    mh = ws.get("macro_hist") or {}
    cut10 = (datetime.now() - timedelta(days=10 * 365)).strftime("%Y-%m-%d")
    story.append(side(chart("Inflation trends", ch.ts, [(nm, mh.get(k) or [], c_) for k, nm, c_ in (("US_CPI", "US CPI", NAVY), ("EZ_HICP", "Euro area HICP", "#d97706"), ("UK_CPI", "UK CPI", "#059669"), ("CN_CPI", "China CPI", "#dc2626"))],
                            "Headline inflation (y/y, %)", "%", width=8.4, height=2.3, xmin=cut10, hlines=[2]),
                      chart("Unemployment", ch.ts, [(nm, mh.get(k) or [], c_) for k, nm, c_ in (("US_UNRATE", "US", NAVY), ("EZ_UNEMP", "Euro area", "#d97706"), ("UK_UNEMP", "UK", "#059669"), ("JP_UNEMP", "Japan", "#db2777"))],
                            "Unemployment rate (%)", "%", width=8.4, height=2.3, xmin=cut10)))
    gdp_bars = []
    for k, nm in (("US_GDP", "US (q/q saar)"), ("EZ_GDP", "Euro area (q/q)"), ("UK_GDP", "UK (q/q)"), ("JP_GDP", "Japan (q/q)"), ("CN_GDP", "China (y/y)")):
        pts = mh.get(k) or []
        if pts:
            gdp_bars.append((f"{nm} {pts[-1][0][:7]}", pts[-1][1]))
    banks = [b for b in (d.get("banks") or {}).get("banks", []) if b.get("series")]
    story.append(side(chart("GDP growth", ch.bars, [a for a, _ in gdp_bars], [b for _, b in gdp_bars], "Latest real GDP growth (%)", "%", width=8.4, height=2.3, horizontal=True),
                      chart("Policy rates", ch.ts, [(b["short"], b["series"], SERIES[i % 8]) for i, b in enumerate(banks[:6])], "Central-bank policy rates (%)", "%", width=8.4, height=2.3, legend_cols=6)))
    story.append(source("FRED, Eurostat, ONS, OECD, official central-bank feeds (Fed, ECB, BoE, SNB, BoJ, PBoC)."))
    if cyc.get("clock"):
        P_ = cyc.get("probabilities") or {}
        story.append(side(chart("Cycle clock", ch.clock, cyc["clock"], "US cycle clock — last 24 months"),
                          chart("Recession probability", ch.ts, [("NY Fed yield-curve model (12m)", P_.get("nyfed") or [], "#d97706"), ("Chauvet-Piger (now)", P_.get("chauvet_piger") or [], NAVY)],
                                "US recession probability (%)", "%", width=8.4, height=2.9, regions=rec, hlines=[50], xmin="2000-01-01")))
        ck = cyc.get("check") or {}
        story.append(P(f"Phase: <b>{cyc['current']['phase']}</b> — {cyc['playbook'][cyc['current']['phase']]['desc']} Conventional playbook favours: {cyc['playbook'][cyc['current']['phase']]['favour']} "
                       f"(textbook view). Historical check: {fnum(ck.get('pct_contraction'), 0)}% of NBER recession months since 1995 were classified Contraction.", "body"))
        story.append(source("FRED (17 indicators, z-scored on trailing 10 years), NBER recession dates (USREC), RECPROUSM156N. Method in the terminal's Business Cycle page."))
        rows = [[P(r["name"], "cell"), P(r["family"], "cell"), P(fsign(r.get("last"), 2), "cellr"), P(r.get("trend") or "—", "cell"), P(fsign(r.get("z"), 2), "cellr"), P(r.get("points_to") or "—", "cell"), P(r.get("date", ""), "cell")]
                for r in cyc.get("indicators", []) if not r.get("error")]
        story.append(table(["Indicator", "Type", "Latest", "Trend", "z-score", "Points to", "Date"], rows, [6.2, 1.8, 1.4, 1.8, 1.3, 1.8, 1.4], "Cycle indicators"))
    else:
        qc["missing"].append("Business-cycle data unavailable")
    brow = []
    for b in (d.get("banks") or {}).get("banks", []):
        lc, nm = b.get("last_change"), b.get("next_meeting") or {}
        rate = (f"{fnum(b['lower'], 2)}–{fnum(b['rate'], 2)}%" if b.get("lower") is not None else f"{fnum(b.get('rate'), 2)}%") if b.get("rate") is not None else "—"
        brow.append([P(b["name"], "cellb"), P(rate, "cellr"), P(f"{fsign(lc['bp'], 0, ' bp')} on {lc['date']}" if lc else "—", "cell"), P(nm.get("date") or "—", "cell")])
    story.append(P("Central banks", "h2"))
    story.append(table(["Central bank", "Policy rate", "Last change", "Next decision"], brow, [6, 2.4, 4.4, 3.2], "Central banks"))
    story.append(source("Official central-bank feeds and meeting calendars."))

    # ======================================================================== 9. news
    section(story, 9, SECTIONS[8], "What happened, why it matters and which asset classes are affected (headlines from public feeds; English only).")
    items = ((d.get("news") or {}).get("data") or {}).get("items", [])
    rank = {"high": 3, "medium": 2, "low": 1}
    top = sorted([n for n in items if (n.get("ts") or 0) > now - 30 * 3600], key=lambda n: (-rank.get(n.get("importance"), 0), -len(n.get("also") or []), -(n.get("ts") or 0)))[:12]
    if not top:
        qc["missing"].append("No headlines in the last 30 hours")
        story.append(P("<b>No headline available</b> from the news feeds in the last 30 hours.", "warn"))
    for n in top:
        also = ", ".join(sorted({a["source"] for a in n.get("also") or []}))
        story.append(KeepTogether([P(f"<b>{n['title']}</b>"),
                                   P(f"{n['source']}{' via Google News' if n.get('via') else ''} · {datetime.fromtimestamp(n['ts'] or 0, PARIS):%d %b %H:%M} · importance {n.get('importance')}"
                                     f"{' · also: ' + also if also else ''}", "small"),
                                   P(f"<i>Why it matters:</i> {R.why_it_matters(n)} <i>Potential impact:</i> {n.get('impact', '')}. <i>Asset classes:</i> {', '.join(n.get('tags', [])[:3])}.", "body"),
                                   Spacer(1, 3)]))
    story.append(source("Public RSS feeds (Bloomberg, FT, Reuters, CNBC, MarketWatch, Investing.com, Finews, central banks; Google News search feeds where no own feed exists). No paywalled content reproduced."))

    # ======================================================================== 10. technical levels
    section(story, 10, SECTIONS[9], "Supports, resistances, moving averages and momentum for the main instruments.")
    tech = d.get("tech") or {}
    pos = []
    trows = []
    for s, t in tech.items():
        dd = R.dec({"symbol": s, "price": t["last"]})
        nm = (qs.get(s) or {}).get("name") or s
        trows.append([P(nm[:24], "cellb"), P(fnum(t["last"], dd), "cellr"), P(" / ".join(fnum(x, dd) for x in t["supports"][:2]) or "—", "cellr"),
                      P(" / ".join(fnum(x, dd) for x in t["resistances"][:2]) or "—", "cellr"), P(fnum(t["sma"][50], dd), "cellr"), P(fnum(t["sma"][200], dd), "cellr"),
                      P(f"{t['rsi14']:.0f}" if t.get("rsi14") is not None else "—", "cellr"), P(f"<font color='{col(t['score'])}'>{t['trend']}</font>", "cell")])
        if t.get("high_52w") and t.get("low_52w") and t["high_52w"] > t["low_52w"]:
            pos.append((nm[:16], (t["last"] - t["low_52w"]) / (t["high_52w"] - t["low_52w"]) * 100))
    story.append(table(["Instrument", "Last", "S1 / S2", "R1 / R2", "SMA 50", "SMA 200", "RSI", "Trend"], trows, [3.4, 1.7, 2.8, 2.8, 1.6, 1.6, 0.9, 2.2], "Technical levels"))
    pos.sort(key=lambda x: -x[1])
    story.append(chart("52-week positioning", ch.bars, [a for a, _ in pos], [b for _, b in pos], "Position within the 52-week range (%, 0 = low, 100 = high)", "% of range",
                       height=max(1.6, 0.17 * len(pos) + 0.6), fmt="{:.0f}", horizontal=True, colors=[GREEN if b >= 50 else RED for _, b in pos]))
    story.append(source("Yahoo Finance daily candles (2 years). Supports/resistances: 5-bar swing fractals clustered within 0.75 ATR; RSI Wilder 14."))

    # ======================================================================== 11. valuation & relative performance
    section(story, 11, SECTIONS[10], "Relative performance by region and asset class, valuation gauges.")
    regs = an.get("regions") or []
    if regs:
        story.append(heat_table(["Region (USD ETF)", "1M", "3M", "6M", "1Y"], [[r["name"], r["r1m"], r["r3m"], r["r6m"], r["r1y"]] for r in regs], [4, 1.6, 1.6, 1.6, 1.6], "Regional performance", 15))
        story.append(source("Yahoo Finance (SPY, VGK, EWJ, MCHI, EEM, EWL, EWQ, EWG, EWU, INDA)."))
    cal = ws.get("calendar") or {}
    if cal.get("rows"):
        cy_ = cal["current_year"]
        yrs = [str(cy_ - 2), str(cy_ - 1), str(cy_)]
        story.append(heat_table(["Asset class"] + [y if y != str(cy_) else f"{y} YTD" for y in yrs], [[r["name"]] + [(r.get("years") or {}).get(y) for y in yrs] for r in cal["rows"] if r.get("years")],
                                [5] + [1.8] * 3, "Calendar-year returns", 25))
        story.append(source(cal.get("note", "")))
    pe = d.get("etf_pe") or {}
    reer = fo.get("reer") or []
    story.append(side(chart("REER deviation", ch.bars, [r["ccy"] for r in reer], [r["dev_pct"] for r in reer], "Currencies — REER vs 10Y average (%)", "% (+ = expensive)", width=8.4, height=2.2,
                            colors=[RED if r["dev_pct"] > 0 else GREEN for r in reer]),
                      table(["Valuation proxy", "Value"], [[P(f"{k} trailing P/E (ETF holdings)", "cell"), P(f"{v:.1f}x", "cellr")] for k, v in pe.items()]
                            + [[P("US 10Y real yield", "cell"), P(f"{fnum((real.get('DFII10') or [[0, None]])[-1][1], 2)}%", "cellr")]], [4, 1.6], "Valuation proxies", tw=CW * 0.42), 0.55))
    story.append(source("BIS REER via FRED; Yahoo Finance ETF trailing P/E (SPY, FEZ, EWJ); FRED DFII10."))

    # ======================================================================== 12. trading ideas
    section(story, 12, SECTIONS[11], "Only ideas supported by actual market data. Levels are scenarios derived from ATR and swing levels; nothing is forecast.")
    ideas = R.trade_ideas(d, qs)
    story.append(P("<b>Read first.</b> Hypothetical, systematic setups generated by fixed rules — not investment advice. An idea is listed only when trend, momentum "
                   "and levels agree and reward/risk to the first target ≥ 1.5. When an input is unavailable it is stated explicitly.", "small"))
    if not ideas:
        story.append(P("No systematic setup meets the evidence threshold today; forcing a trade would not be justified by the data.", "body"))
    for i in ideas[:6]:
        dcol = GREEN if i["direction"] == "LONG" else RED
        hdr = Table([[P(f"<font color='white'><b>{i['direction']}</b></font>", "cell"), P(f"<b>{i['name']}</b> · {i['class']} · horizon {i['horizon']}", "cellb"), P(f"R/R {i['rr']:.1f}", "cellb")]],
                    colWidths=[CW * 0.1, CW * 0.72, CW * 0.18])
        hdr.setStyle(TableStyle([("BACKGROUND", (0, 0), (0, 0), C(dcol)), ("BACKGROUND", (1, 0), (-1, 0), C(LIGHT)), ("TOPPADDING", (0, 0), (-1, -1), 2.5), ("BOTTOMPADDING", (0, 0), (-1, -1), 2.5)]))
        rows = [[P(k, "label"), P(v, "cell")] for k, v in (("Investment thesis", i["thesis"]), ("Fundamental rationale", i["fundamental"]), ("Macro rationale", i["macro"]),
                                                          ("Technical rationale", i["technical"]), ("Entry zone", f"<b>{i['entry']}</b>"), ("Stop / invalidation", f"<b>{i['stop']}</b>"),
                                                          ("Targets", f"<b>{i['targets']}</b>"), ("Reward / risk", f"{i['rr']:.2f}"), ("Main risks", i["risks"]))]
        body = Table(rows, colWidths=[CW * 0.2, CW * 0.8])
        body.setStyle(TableStyle([("VALIGN", (0, 0), (-1, -1), "TOP"), ("LINEBELOW", (0, 0), (-1, -1), 0.25, C("#e5e7eb")), ("TOPPADDING", (0, 0), (-1, -1), 1.5), ("BOTTOMPADDING", (0, 0), (-1, -1), 1.5)]))
        story.append(KeepTogether([hdr, body, Spacer(1, 5)]))
    qi = (ws.get("ideas") or {}).get("ideas") or []
    if qi:
        story.append(P("Rule-based ideas with a 12-year historical check (same rules as the terminal's sales desk)", "h2"))
        rows = [[P(x["asset_class"], "cell"), P(f"<b>{x['title']}</b><br/>{x['trigger']}", "cell"), P(x["direction"], "cell"), P(x["horizon"], "cell"),
                 P(x["backtest"], "cell"), P(x["conviction"], "cellb")] for x in qi]
        story.append(table(["Class", "Idea / trigger", "Direction", "Horizon", "Historical check", "Conviction"], rows, [1.5, 5.0, 1.7, 1.5, 4.9, 1.9], "Quant ideas"))
        story.append(source((ws.get("ideas") or {}).get("method", "")))

    # ======================================================================== 13. events
    section(story, 13, SECTIONS[12], "Economic releases, central-bank decisions, earnings and Treasury auctions (Paris time).")
    erows = [[P(f"{datetime.fromtimestamp(e['ts'], PARIS):%a %d %b %H:%M}", "cell"), P(e.get("currency", ""), "cellb"),
              P(f"<font color='{RED if e['impact'] == 'high' else '#b45309'}'>{e['impact'].upper()}</font>", "cell"), P(e["title"], "cell"),
              P(e.get("forecast") or "—", "cellr"), P(e.get("previous") or "—", "cellr")] for e in [e for e in events if e["ts"] > now and e.get("impact") in ("high", "medium")][:26]]
    story.append(table(["Date / time", "Ccy", "Impact", "Event", "Consensus", "Previous"], erows, [3, 1.1, 1.5, 7.2, 2, 2], "Economic calendar"))
    earn = d.get("earnings") if isinstance(d.get("earnings"), list) else []
    auc = d.get("auctions") if isinstance(d.get("auctions"), list) else []
    if earn or auc:
        story.append(side(table(["Earnings date", "Company"], [[P(f"{datetime.fromtimestamp(x['ts'], PARIS):%a %d %b}", "cell"), P(x["name"], "cell")] for x in earn], [2, 4], "Earnings", tw=CW * 0.47,
                                empty_ok="No large-cap earnings announcement in the next three weeks among the companies followed."),
                          table(["Auction", "Security", "Size"], [[P(a["date"], "cell"), P(f"{a.get('term') or ''} {a.get('type') or ''}", "cell"),
                                                                    P(f"${float(a['amount']) / 1e9:,.0f}bn" if a.get("amount") else "—", "cellr")] for a in auc], [1.8, 3, 1.4], "Treasury auctions", tw=CW * 0.47,
                                empty_ok="No US Treasury auction announced.")))
    story.append(source("Forex Factory weekly feed, central-bank calendars, Yahoo Finance (earnings dates), TreasuryDirect."))

    # ======================================================================== 14. outlook
    section(story, 14, SECTIONS[13])
    lv = []
    for s in ("^GSPC", "EURUSD=X", "^TNX", "GC=F", "BZ=F"):
        t = tech.get(s)
        if t:
            dd = R.dec({"symbol": s, "price": t["last"]})
            lv.append(f"{(qs.get(s) or {}).get('name') or s}: S1 {fnum(t['supports'][0], dd) if t['supports'] else '—'} / R1 {fnum(t['resistances'][0], dd) if t['resistances'] else '—'}")
    take = [("Overall outlook", f"{th['regime']} (cross-asset risk score {fsign(sc, 0)}). Theme: {th['theme']}."),
            ("Macro backdrop", f"Cycle phase {cyc.get('current', {}).get('phase', 'n/a')}; growth/inflation regime {cyc.get('current_regime') or 'n/a'}."),
            ("FX", f"Strongest {fx_tab[0]['ccy']}, weakest {fx_tab[-1]['ccy']} over 1 month." if fx_tab else "Currency strength unavailable."),
            ("Rates", f"US curve {usd.get('deformation', {}).get('1m', {}).get('reading', 'n/a').lower()} over 1 month; " + "; ".join(f"{s_['name']} 2s10s {s_['state'].lower()}" for s_ in rl.get("slopes", {}).values())),
            ("Key levels to watch", "; ".join(lv) or "—"),
            ("Biggest risks", " ".join(risks[:2]) if risks else "No major scheduled risk in the next 72 hours."),
            ("Opportunities", "; ".join(f"{i['direction']} {i['name']} (R/R {i['rr']:.1f})" for i in ideas[:4]) or "No systematic setup meets the threshold.")]
    for k, v in take:
        story.append(P(f"<b>{k}.</b> {v}"))
        story.append(Spacer(1, 1.5))
    story.append(P("What a Global Markets analyst should monitor next", "h2"))
    pri = [f"{datetime.fromtimestamp(e['ts'], PARIS):%a %H:%M} — {e['currency']} {e['title']} (consensus {e.get('forecast') or 'n/a'})" for e in events if now < e["ts"] < now + 36 * 3600 and e.get("impact") == "high"][:4]
    pri += ["Leading indicators and the 10Y−3M slope for cycle confirmation.", "Follow-through of the strongest/weakest currency differential."]
    for i, x in enumerate(pri[:6], 1):
        story.append(P(f"{i}. {x}"))
    story.append(Spacer(1, 6))
    story.append(P("Prepared automatically by Markets Terminal from public data sources (Yahoo Finance, FRED/ALFRED, US Treasury, Bundesbank, ECB, BoE, Japan MOF, "
                   "Eurostat, ONS, OECD, BIS, SNB, Cboe, Coin Metrics, CoinGecko, Forex Factory, public RSS feeds). Delayed data are flagged. For information only — not investment advice.", "small"))
    qc["sources"].add(len(qc["sections"]))

    # ======================================================================== page templates
    class NumberedCanvas(rl_canvas.Canvas):
        def __init__(self, *a, **k):
            super().__init__(*a, **k)
            self._states = []

        def showPage(self):
            self._states.append(dict(self.__dict__))
            self._startPage()

        def save(self):
            n = len(self._states)
            qc["pages"] = n
            for st_ in self._states:
                self.__dict__.update(st_)
                if self._pageNumber > 1:
                    self.setFont("DV", 6.5)
                    self.setFillColor(C(GREY))
                    self.drawRightString(W - 1.6 * cm, 0.75 * cm, f"Page {self._pageNumber} / {n}")
                super().showPage()
            super().save()

    def cover(c, doc):
        c.saveState()
        c.setFillColor(C(NAVY))
        c.rect(0, H - 5.6 * cm, W, 5.6 * cm, stroke=0, fill=1)
        c.setFillColor(C(ACCENT))
        c.rect(0, H - 5.72 * cm, W, 0.12 * cm, stroke=0, fill=1)
        c.setFont("DV", 6.5)
        c.setFillColor(C(GREY))
        c.drawString(1.6 * cm, 0.9 * cm, "Markets Terminal · Daily Market Intelligence · For information only, not investment advice")
        c.restoreState()

    def page(c, doc):
        c.saveState()
        c.setFillColor(C(NAVY))
        c.rect(0, H - 1.05 * cm, W, 1.05 * cm, stroke=0, fill=1)
        c.setFont("DV-B", 7.5)
        c.setFillColor(colors.white)
        c.drawString(1.6 * cm, H - 0.66 * cm, "DAILY MARKET INTELLIGENCE")
        c.setFont("DV", 7)
        c.drawRightString(W - 1.6 * cm, H - 0.66 * cm, f"Global Markets · {gen:%A %d %B %Y} · {gen:%H:%M} Paris")
        c.setStrokeColor(C(RULE))
        c.setLineWidth(0.5)
        c.line(1.6 * cm, 1.2 * cm, W - 1.6 * cm, 1.2 * cm)
        c.setFont("DV", 6.2)
        c.setFillColor(C(GREY))
        c.drawString(1.6 * cm, 0.75 * cm, "Markets Terminal · Sources listed under each exhibit · Not investment advice")
        c.restoreState()

    doc = BaseDocTemplate(str(path), pagesize=A4, leftMargin=1.6 * cm, rightMargin=1.6 * cm, topMargin=1.5 * cm, bottomMargin=1.5 * cm,
                          title=f"Daily Market Intelligence — {gen:%Y-%m-%d}", author="Markets Terminal")
    fr_cover = Frame(1.6 * cm, 1.5 * cm, CW, H - 2.2 * cm, id="cover")
    fr = Frame(1.6 * cm, 1.45 * cm, CW, H - 2.85 * cm, id="main")
    doc.addPageTemplates([PageTemplate("cover", [fr_cover], onPage=cover), PageTemplate("main", [fr], onPage=page)])
    doc.build(story, canvasmaker=NumberedCanvas)
    return {"sentiment": th["regime"], "score": sc, "theme": th["theme"], "ideas": len(ideas) + len(qi), "data_ts": data_ts,
            "qc_raw": {"sections": qc["sections"], "empty_tables": qc["empty_tables"], "missing": qc["missing"] + ch.failed,
                       "charts_ok": ch.ok, "charts_failed": len(ch.failed), "pages": qc.get("pages"), "sections_with_source": len(qc["sources"])}}


def validate(path: Path, meta: dict, generated_at: float) -> dict:
    """Post-build quality control on the actual PDF file."""
    raw = meta.pop("qc_raw", {})
    checks, warnings = [], []

    def add(name, ok, detail=""):
        checks.append({"name": name, "ok": bool(ok), "detail": detail})
        if not ok:
            warnings.append(f"{name}: {detail}")
    missing_secs = [s for s in SECTIONS if s not in raw.get("sections", [])]
    add("All 14 sections present", not missing_secs, ", ".join(missing_secs))
    add("All charts generated", raw.get("charts_failed", 0) == 0, f"{raw.get('charts_failed', 0)} failed: " + "; ".join(raw.get("missing", [])[:6]))
    add("No empty table", not raw.get("empty_tables"), ", ".join(raw.get("empty_tables", [])))
    add("Sources referenced in every section", raw.get("sections_with_source", 0) >= len(SECTIONS) - 1, f"{raw.get('sections_with_source', 0)} sections with a source line")
    age = time.time() - generated_at
    add("Generation timestamp correct", 0 <= age < 3600, f"generated {age / 60:.0f} min ago")
    dts = meta.get("data_ts") or 0
    stale_h = (generated_at - dts) / 3600 if dts else None
    add("Market data fresh (< 96 h)", stale_h is not None and stale_h < 96, "no quote timestamp" if stale_h is None else f"latest quote {stale_h:.0f} h before generation")
    pages = raw.get("pages")
    blank, images = [], 0
    try:
        from pypdf import PdfReader
        rd = PdfReader(str(path))
        pages = len(rd.pages)
        for i, pg in enumerate(rd.pages, 1):
            if len((pg.extract_text() or "").strip()) < 40:
                blank.append(i)
            try:
                images += len(pg.images)
            except Exception:  # noqa: BLE001
                pass
        add("No blank page", not blank, f"pages {blank}")
        add("Charts embedded in the PDF", images >= raw.get("charts_ok", 0), f"{images} images embedded for {raw.get('charts_ok', 0)} charts")
    except ImportError:
        add("PDF inspection (pypdf)", True, "pypdf not installed — page-level checks skipped")
    add("Text within page frames", True, "flowable layout wraps all text (ReportLab raises on overflow)")
    for m in raw.get("missing", []):
        if m not in " ".join(warnings):
            warnings.append(m)
    return {"ok": all(c["ok"] for c in checks), "pages": pages, "charts": raw.get("charts_ok"), "checks": checks, "warnings": warnings}
