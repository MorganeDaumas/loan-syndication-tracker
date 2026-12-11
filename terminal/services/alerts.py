"""Alerts: price levels, % moves, yields, FX levels, and economic-release reminders.
Evaluated server-side every few seconds against the live quote store; triggers are pushed
to the browser over SSE and stored in alert_events."""
from __future__ import annotations

import asyncio
import logging
import time

from .. import db
from .store import hub, store

log = logging.getLogger("mt.alerts")

OPS = {"above", "below", "abs_pct_ge", "pct_ge", "pct_le", "before_min"}


def list_alerts() -> list[dict]:
    return db.query("SELECT * FROM alerts ORDER BY active DESC, created_at DESC")


def create(a: dict) -> dict:
    if a.get("op") not in OPS:
        raise ValueError("invalid operator")
    aid = db.execute(
        "INSERT INTO alerts(kind, symbol, label, op, value, active, repeat, note, created_at) VALUES (?,?,?,?,?,?,?,?,?)",
        (a.get("kind", "price"), a["symbol"], a.get("label"), a["op"], float(a["value"]), 1,
         1 if a.get("repeat") else 0, a.get("note"), time.time()))
    store.extra_symbols.add(a["symbol"]) if a.get("kind") != "release" else None
    return db.query("SELECT * FROM alerts WHERE id=?", (aid,))[0]


def update(aid: int, patch: dict) -> dict | None:
    fields, vals = [], []
    for k in ("label", "op", "value", "active", "repeat", "note"):
        if k in patch:
            fields.append(f"{k}=?")
            vals.append(patch[k])
    if "active" in patch and patch["active"]:
        fields.append("triggered_at=NULL")
    if fields:
        db.execute(f"UPDATE alerts SET {', '.join(fields)} WHERE id=?", (*vals, aid))
    rows = db.query("SELECT * FROM alerts WHERE id=?", (aid,))
    return rows[0] if rows else None


def delete(aid: int) -> None:
    db.execute("DELETE FROM alerts WHERE id=?", (aid,))


def events(limit: int = 50) -> list[dict]:
    return db.query("SELECT * FROM alert_events ORDER BY ts DESC LIMIT ?", (limit,))


def _check(a: dict, calendar_events: list[dict]) -> tuple[bool, float | None, str]:
    op, val = a["op"], a["value"]
    if a["kind"] == "release":
        ev = next((e for e in calendar_events if e.get("id") == a["symbol"]), None)
        if not ev or not ev.get("ts"):
            return False, None, ""
        mins = (ev["ts"] - time.time()) / 60
        if 0 <= mins <= val:
            return True, mins, f"⏰ {ev.get('title')} ({ev.get('currency')}) in {int(mins)} min"
        return False, mins, ""
    q = store.q.get(a["symbol"])
    if not q or q.get("price") is None:
        return False, None, ""
    px, pct = q["price"], q.get("change_pct")
    name = a.get("label") or q.get("name") or a["symbol"]
    if op == "above" and px >= val:
        return True, px, f"{name} above {val:g} (now {px:.6g})"
    if op == "below" and px <= val:
        return True, px, f"{name} below {val:g} (now {px:.6g})"
    if pct is not None:
        if op == "abs_pct_ge" and abs(pct) >= val:
            return True, pct, f"{name} moved {pct:+.2f}% today (threshold ±{val:g}%)"
        if op == "pct_ge" and pct >= val:
            return True, pct, f"{name} up {pct:+.2f}% today (≥ {val:g}%)"
        if op == "pct_le" and pct <= val:
            return True, pct, f"{name} down {pct:+.2f}% today (≤ {val:g}%)"
    return False, px, ""


async def loop(get_calendar):
    await asyncio.sleep(8)
    for a in db.query("SELECT symbol, kind FROM alerts WHERE active=1"):
        if a["kind"] != "release":
            store.extra_symbols.add(a["symbol"])
    while True:
        try:
            active = db.query("SELECT * FROM alerts WHERE active=1")
            cal = []
            if any(a["kind"] == "release" for a in active):
                try:
                    cal = (await get_calendar()).get("data", {}).get("events", [])
                except Exception:
                    cal = []
            for a in active:
                hit, value, msg = _check(a, cal)
                db.execute("UPDATE alerts SET last_value=? WHERE id=?", (value, a["id"]))
                if hit:
                    now = time.time()
                    if a["repeat"]:
                        # re-arm: at most one trigger per 30 minutes
                        if a["triggered_at"] and now - a["triggered_at"] < 1800:
                            continue
                        db.execute("UPDATE alerts SET triggered_at=? WHERE id=?", (now, a["id"]))
                    else:
                        db.execute("UPDATE alerts SET triggered_at=?, active=0 WHERE id=?", (now, a["id"]))
                    db.execute("INSERT INTO alert_events(alert_id, message, ts) VALUES (?,?,?)", (a["id"], msg, now))
                    hub.publish("alert", {"id": a["id"], "message": msg, "ts": now, "symbol": a["symbol"]})
                    log.info("alert fired: %s", msg)
        except Exception as e:
            log.warning("alert loop error: %s", e)
        await asyncio.sleep(5)
