"""News aggregation (RSS) and the economic calendar (Forex Factory feed + central bank meetings
+ FRED release calendar when an API key is configured)."""
from __future__ import annotations

import asyncio
import logging
import re
import time
from datetime import date, datetime, timedelta, timezone  # noqa: F401

from .. import core
from ..providers import fred, misc
from . import centralbanks, macro

log = logging.getLogger("mt.feeds")

for _f in misc.FEEDS:
    core.provider(f"news:{_f[0]}", f"RSS – {_f[1]} ({_f[0]})", _f[2])


_STOP = set("the a an and or of to in on for with at by from as is are was be after over into amid says said new its their this that will could may more than up down".split())


def _tokens(title: str) -> set[str]:
    return {w for w in re.findall(r"[a-zà-ÿ0-9]+", title.lower()) if len(w) > 2 and w not in _STOP}


def group_stories(items: list[dict], threshold: float = 0.45, window: float = 36 * 3600) -> list[dict]:
    """Attach near-duplicate stories (same event, other sources) to the most important/earliest item."""
    out: list[dict] = []
    toks = []
    for it in items:
        t = _tokens(it["title"])
        match = None
        for j, (o, ot) in enumerate(zip(out, toks)):
            if not t or not ot or o["source"] == it["source"]:
                continue
            if abs((o.get("ts") or 0) - (it.get("ts") or 0)) > window:
                continue
            inter = len(t & ot)
            if inter >= 3 and inter / len(t | ot) >= threshold:
                match = j
                break
        if match is None:
            out.append({**it, "also": []})
            toks.append(t)
        else:
            out[match]["also"].append({"source": it["source"], "title": it["title"], "link": it["link"], "ts": it.get("ts")})
            rank = {"high": 3, "medium": 2, "low": 1}
            if rank.get(it["importance"], 0) > rank.get(out[match]["importance"], 0):
                out[match]["importance"] = it["importance"]
    return out


async def news(limit: int = 400) -> dict:
    async def fetch_all():
        results = await asyncio.gather(*(_one(f) for f in misc.FEEDS))
        items, status = [], {}
        for fid, res in results:
            if isinstance(res, Exception):
                status[fid] = {"ok": False, "error": str(res)[:160]}
            else:
                status[fid] = {"ok": True, "count": len(res)}
                items.extend(res)
        # de-duplicate identical titles, then group stories covering the same event (title similarity)
        seen, uniq = set(), []
        for it in sorted(items, key=lambda x: x.get("ts") or 0, reverse=True):
            key = re.sub(r"[^a-z0-9]", "", it["title"].lower())[:90]
            if key in seen:
                continue
            seen.add(key)
            uniq.append(it)
        uniq = group_stories(uniq)
        if not uniq:
            raise core.ProviderError("All news feeds failed")
        return {"items": uniq[:limit], "feeds": status}

    async def _one(f):
        e = await core.cached(f"feed:{f[0]}", 240, lambda: _fetch(f))
        if e.value is None:
            return f[0], core.ProviderError(e.error or "unavailable")
        return f[0], e.value

    async def _fetch(f):
        try:
            text = await core.http_get(f[2], provider_name=f"news:{f[0]}", retries=0, timeout=15)
            return misc.parse_feed(text, f[0], f[1], f[3], f[4])
        except core.ProviderError:
            raise
        except Exception as ex:
            core.mark_err(f"news:{f[0]}", f"parse error: {ex}")
            raise core.ProviderError(f"parse error: {ex}")

    e = await core.cached("news:all", 120, fetch_all)
    return core.envelope(e)


# ------------------------------------------------------------------ calendar

def _match_macro(title: str, currency: str) -> str | None:
    cc = {"USD": "US", "EUR": "EU", "GBP": "GB", "CHF": "CH", "CNY": "CN", "JPY": "JP"}.get(currency)
    if not cc:
        return None
    t = title.lower().strip()
    for m in macro.M:
        if m["country"] != cc or not m.get("ff"):
            continue
        for name in m["ff"]:
            if t == name.lower():
                return m["id"]
    return None


_refresh_at: dict[str, float] = {}


def _num(s: str | None) -> float | None:
    if not s:
        return None
    m = re.search(r"-?\d+(?:\.\d+)?", s.replace(",", ""))
    if not m:
        return None
    v = float(m.group(0))
    t = s.strip().upper()
    if t.endswith("M"):
        v *= 1000          # FF writes millions for some series; our 'k' unit expects thousands
    return v


def _fmt_like(v: float, sample: str | None, decimals: int) -> str:
    sample = (sample or "").strip()
    if sample.endswith("%"):
        return f"{v:.{decimals}f}%"
    if sample.upper().endswith("K"):
        return f"{v:.0f}K"
    if sample.upper().endswith("M"):
        return f"{v / 1000:.2f}M"
    return f"{v:.{decimals}f}"


async def _official_actual(e: dict) -> None:
    """Fill the actual figure of a past release from the official source when the free calendar
    feed lacks it. Only done when our official series demonstrably contains the new release:
    fetched after the release time, and its previous observation matches the calendar's 'previous'."""
    mid = e.get("macro_id")
    now = time.time()
    if not mid or e.get("actual") or not e.get("ts") or e["ts"] > now:
        return
    m = macro.CATALOG.get(mid)
    if not m or m["source"] == "unavailable":
        return
    ent = core.peek(f"macro:v2:{mid}")
    if ent is None or not ent.value:
        return
    # refresh the official series shortly after the release (at most every 15 min, for 8 hours)
    if ent.fetched_at < e["ts"] + 900 and now - e["ts"] < 8 * 3600 and now - _refresh_at.get(mid, 0) > 900:
        _refresh_at[mid] = now
        core._mem.pop(f"macro:v2:{mid}", None)
        asyncio.create_task(macro.series(mid))
        return
    if ent.fetched_at < e["ts"] + 900:
        return
    pts = ent.value
    if len(pts) < 2:
        return
    last_d, last_v = pts[-1]
    prev_v = pts[-2][1]
    try:
        age = (datetime.fromtimestamp(e["ts"], timezone.utc).date() - date.fromisoformat(last_d)).days
    except ValueError:
        return
    max_age = 200 if m["freq"] == "Quarterly" else 75 if m["freq"] in ("Monthly",) else 14
    if age < 0 or age > max_age:
        return
    ff_prev = _num(e.get("previous"))
    tol = 1.5 if (e.get("previous") or "").upper().endswith(("K", "M")) else 0.06
    if ff_prev is not None and abs(prev_v - ff_prev) > tol:
        return           # our previous obs isn't the calendar's previous -> can't be sure which release we hold
    e["actual"] = _fmt_like(last_v, e.get("forecast") or e.get("previous"), m["decimals"])
    e["actual_source"] = f"official ({macro.SOURCE_LABELS.get(m['source'], m['source'])})"


async def calendar() -> dict:
    async def fetch():
        events, errors = [], {}
        for which in ("thisweek", "nextweek"):
            try:
                evs = await misc.ff_calendar(which)
                events.extend(evs)
            except core.ProviderError as e:
                if which == "thisweek":
                    errors["forexfactory"] = str(e)
        for e in events:
            e["macro_id"] = _match_macro(e["title"] or "", e.get("currency") or "")
        return {"events": events, "errors": errors}

    e = await core.cached("calendar:ff", 300, fetch, persist=True)
    data = e.value or {"events": [], "errors": {}}
    evs = list(data.get("events", []))
    # central bank decisions (official calendars)
    for m in centralbanks.upcoming(days=60):
        evs.append({"id": f"cb:{m['bank']}:{m['date']}", "ts": m["ts"],
                    "datetime_utc": datetime.fromtimestamp(m["ts"], timezone.utc).isoformat(),
                    "currency": m["currency"], "country": m["country"],
                    "title": f"{m['name']} – policy decision" if m["bank"] != "PBOC" else m["name"],
                    "impact": "high", "forecast": None, "previous": None, "actual": None,
                    "source": "Official central bank calendar", "approx_time": m.get("approx_time"),
                    "kind": "central_bank"})
    # FRED official release calendar (API key)
    fred_rel = []
    if fred.has_key():
        try:
            fe = await core.cached("calendar:fred", 6 * 3600, lambda: fred.release_calendar(21), persist=True)
            for r in fe.value or []:
                fred_rel.append({"date": r.get("date"), "release": r.get("release_name"), "id": r.get("release_id")})
        except Exception as ex:
            log.warning("fred calendar: %s", ex)
    for ev in evs:
        if ev.get("macro_id") and not ev.get("actual"):
            await _official_actual(ev)
    evs.sort(key=lambda x: x.get("ts") or 0)
    return {"data": {"events": evs, "fred_releases": fred_rel, "errors": data.get("errors", {})},
            "fetched_at": e.fetched_at or None, "stale": bool(e.error and e.value), "error": e.error,
            "sources": ["Forex Factory weekly calendar feed (consensus/previous; times in UTC)",
                        "Official central bank meeting calendars",
                        "FRED release calendar (requires FRED_API_KEY)" if not fred.has_key() else "FRED release calendar"]}
