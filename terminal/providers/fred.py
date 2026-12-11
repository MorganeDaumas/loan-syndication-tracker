"""FRED / ALFRED (Federal Reserve Bank of St. Louis).

Two access paths:
  * Official API (api.stlouisfed.org) when FRED_API_KEY is set: 120 requests/minute,
    series metadata, release calendar and full ALFRED real-time (vintage) queries.
  * Without a key: the public fredgraph.csv / alfredgraph.csv download endpoints used by the
    FRED website's "Download" button (no metadata, no release calendar).
Data is official and release-based (end-of-day or lower frequency)."""
from __future__ import annotations

import csv
import io
from datetime import date, timedelta

from .. import core
from ..config import FRED_API_KEY, env

PROVIDER = "fred"
core.provider(PROVIDER, "FRED – Federal Reserve Bank of St. Louis", "https://fred.stlouisfed.org")
core.provider("alfred", "ALFRED – archival FRED vintages", "https://alfred.stlouisfed.org")

API = "https://api.stlouisfed.org/fred"


def has_key() -> bool:
    return bool(FRED_API_KEY)


def _parse_csv(text: str) -> dict[str, list[tuple[str, float]]]:
    """fredgraph.csv → {series_id: [(date, value), ...]} (missing '.' values dropped)."""
    if text.lstrip().startswith("<"):
        raise core.ProviderError("FRED returned HTML instead of CSV")
    rdr = csv.reader(io.StringIO(text))
    header = next(rdr, None)
    if not header:
        return {}
    ids = header[1:]
    out: dict[str, list[tuple[str, float]]] = {i: [] for i in ids}
    for row in rdr:
        if not row:
            continue
        d = row[0]
        for i, sid in enumerate(ids, start=1):
            if i < len(row):
                v = row[i].strip()
                if v and v != ".":
                    try:
                        out[sid].append((d, float(v)))
                    except ValueError:
                        pass
    return out


# ICE BofA index data (series ids starting with BAML) may not be reproduced without ICE Data Indices' written
# permission, so this site does not serve it unless the owner explicitly enables it (LS_SHOW_ICE_SPREADS=1).
ICE_ALLOWED = env("LS_SHOW_ICE_SPREADS", "0") == "1"
ICE_BLOCK_MSG = ("ICE BofA index data is not reproduced on this site (ICE Data Indices licence); "
                 "see the series on fred.stlouisfed.org")


def is_blocked(series_id: str) -> bool:
    return not ICE_ALLOWED and series_id.upper().startswith("BAML")


async def observations(series_ids: list[str] | str, start: str | None = None) -> dict[str, list[tuple[str, float]]]:
    ids = [series_ids] if isinstance(series_ids, str) else list(series_ids)
    ids = [i for i in ids if not is_blocked(i)]
    if not ids:
        raise core.ProviderError(ICE_BLOCK_MSG)
    start = start or "1950-01-01"
    if has_key() and len(ids) == 1:
        j = await core.http_get(f"{API}/series/observations", provider_name=PROVIDER, expect="json",
                                params={"series_id": ids[0], "api_key": FRED_API_KEY,
                                        "file_type": "json", "observation_start": start})
        pts = []
        for o in j.get("observations", []):
            v = o.get("value")
            if v not in (None, ".", ""):
                try:
                    pts.append((o["date"], float(v)))
                except ValueError:
                    pass
        return {ids[0]: pts}
    # fredgraph.csv returns a ZIP when several series are requested, and a 404 for the whole request
    # if one id is invalid -> fetch one series per request (concurrently, rate-limited per host).
    import asyncio

    async def one(sid):
        try:
            text = await core.http_get("https://fred.stlouisfed.org/graph/fredgraph.csv", provider_name=PROVIDER,
                                       params={"id": sid, "cosd": start}, retries=1)
            parsed = _parse_csv(text)
            return sid, next(iter(parsed.values()), [])
        except core.ProviderError as e:
            if len(ids) == 1:
                raise
            return sid, e
    res = await asyncio.gather(*(one(s) for s in ids))
    out = {}
    for sid, v in res:
        if isinstance(v, list):
            out[sid] = v
    if not out and ids:
        raise core.ProviderError(f"FRED: no data for {', '.join(ids)}")
    return out


async def series_info(series_id: str) -> dict | None:
    if not has_key():
        return None
    j = await core.http_get(f"{API}/series", provider_name=PROVIDER, expect="json",
                            params={"series_id": series_id, "api_key": FRED_API_KEY, "file_type": "json"})
    s = (j.get("seriess") or [None])[0]
    return s


async def next_release(series_id: str) -> dict | None:
    """Next scheduled release date for the release that contains this series (API key only)."""
    if not has_key():
        return None
    j = await core.http_get(f"{API}/series/release", provider_name=PROVIDER, expect="json",
                            params={"series_id": series_id, "api_key": FRED_API_KEY, "file_type": "json"})
    rel = (j.get("releases") or [None])[0]
    if not rel:
        return None
    today = date.today().isoformat()
    j2 = await core.http_get(f"{API}/release/dates", provider_name=PROVIDER, expect="json",
                             params={"release_id": rel["id"], "api_key": FRED_API_KEY, "file_type": "json",
                                     "include_release_dates_with_no_data": "true",
                                     "realtime_start": today, "sort_order": "asc", "limit": 5})
    dates = [d["date"] for d in j2.get("release_dates", []) if d.get("date", "") >= today]
    return {"release_id": rel["id"], "release_name": rel.get("name"), "next_date": dates[0] if dates else None,
            "link": rel.get("link")}


async def release_calendar(days_ahead: int = 14) -> list[dict]:
    """Upcoming FRED release dates across all releases (API key only)."""
    if not has_key():
        return []
    start = date.today().isoformat()
    end = (date.today() + timedelta(days=days_ahead)).isoformat()
    j = await core.http_get(f"{API}/releases/dates", provider_name=PROVIDER, expect="json",
                            params={"api_key": FRED_API_KEY, "file_type": "json",
                                    "realtime_start": start, "realtime_end": end,
                                    "include_release_dates_with_no_data": "true",
                                    "sort_order": "asc", "limit": 1000})
    return j.get("release_dates", [])


# ------------------------------------------------------------------ ALFRED (vintages)

async def vintage_dates(series_id: str) -> list[str]:
    if not has_key():
        return []
    j = await core.http_get(f"{API}/series/vintagedates", provider_name="alfred", expect="json",
                            params={"series_id": series_id, "api_key": FRED_API_KEY, "file_type": "json",
                                    "limit": 10000})
    return j.get("vintage_dates", [])


async def as_of(series_id: str, vintage: str, start: str | None = None) -> list[tuple[str, float]]:
    """The series exactly as it was published on `vintage` (what markets saw at that date)."""
    start = start or "1990-01-01"
    if has_key():
        j = await core.http_get(f"{API}/series/observations", provider_name="alfred", expect="json",
                                params={"series_id": series_id, "api_key": FRED_API_KEY, "file_type": "json",
                                        "realtime_start": vintage, "realtime_end": vintage,
                                        "observation_start": start})
        pts = []
        for o in j.get("observations", []):
            v = o.get("value")
            if v not in (None, ".", ""):
                try:
                    pts.append((o["date"], float(v)))
                except ValueError:
                    pass
        return pts
    text = await core.http_get("https://alfred.stlouisfed.org/graph/alfredgraph.csv", provider_name="alfred",
                               params={"id": series_id, "vintage_date": vintage, "cosd": start})
    parsed = _parse_csv(text)
    return next(iter(parsed.values()), []) if parsed else []


async def first_release(series_id: str, start: str | None = None) -> list[tuple[str, float]]:
    """First-published value of each observation (output_type=4), API key only."""
    if not has_key():
        return []
    j = await core.http_get(f"{API}/series/observations", provider_name="alfred", expect="json",
                            params={"series_id": series_id, "api_key": FRED_API_KEY, "file_type": "json",
                                    "realtime_start": "1776-07-04", "realtime_end": "9999-12-31",
                                    "output_type": 4, "observation_start": start or "2000-01-01"})
    pts = []
    for o in j.get("observations", []):
        v = o.get("value")
        if v not in (None, ".", ""):
            try:
                pts.append((o["date"], float(v)))
            except ValueError:
                pass
    return pts


async def revisions(series_id: str, start: str | None = None) -> list[dict]:
    """All vintages of each observation (API key only) – used to show revision history."""
    if not has_key():
        return []
    j = await core.http_get(f"{API}/series/observations", provider_name="alfred", expect="json",
                            params={"series_id": series_id, "api_key": FRED_API_KEY, "file_type": "json",
                                    "realtime_start": "1776-07-04", "realtime_end": "9999-12-31",
                                    "observation_start": start or "2023-01-01"})
    return [o for o in j.get("observations", []) if o.get("value") not in (None, ".", "")]
