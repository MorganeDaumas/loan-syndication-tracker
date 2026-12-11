"""Live quote store, background refreshers and the server-sent-events hub.

* QuoteStore keeps the latest normalized quote per symbol.
* Refresher tasks poll Yahoo in batches (core universe every ~30 s, stocks every ~90 s).
* Yahoo's websocket streamer pushes ticks for the most-watched symbols in between polls.
* Every change is broadcast to connected browsers over SSE (/api/stream)."""
from __future__ import annotations

import asyncio
import json
import logging
import time
from typing import Any

from .. import core, universe as U
from ..config import ENABLE_STREAMING, QUOTE_REFRESH_SEC, STOCK_REFRESH_SEC
from ..providers import yahoo

log = logging.getLogger("mt.store")


class Hub:
    """Fan-out of events to SSE subscribers."""

    def __init__(self):
        self.subs: set[asyncio.Queue] = set()
        self.closing = False

    def shutdown(self):
        """Tell every open SSE stream to finish so the server can stop/reload promptly."""
        self.closing = True
        for q in list(self.subs):
            try:
                q.put_nowait(None)
            except asyncio.QueueFull:
                pass

    def subscribe(self) -> asyncio.Queue:
        q: asyncio.Queue = asyncio.Queue(maxsize=500)
        self.subs.add(q)
        return q

    def unsubscribe(self, q: asyncio.Queue):
        self.subs.discard(q)

    def publish(self, event: str, data: Any):
        msg = f"event: {event}\ndata: {json.dumps(data, default=str)}\n\n"
        for q in list(self.subs):
            try:
                q.put_nowait(msg)
            except asyncio.QueueFull:
                pass


hub = Hub()


class QuoteStore:
    def __init__(self):
        self.q: dict[str, dict] = {}
        self.updated: dict[str, float] = {}
        self.extra_symbols: set[str] = set()      # watchlists, alerts, recently viewed
        self.viewed: dict[str, float] = {}
        self._pending_ticks: dict[str, dict] = {}
        self.last_core_refresh: float | None = None
        self.last_stock_refresh: float | None = None
        self.streamer: yahoo.Streamer | None = None

    # -------------------------------------------------- reads
    def get(self, symbols: list[str]) -> dict[str, dict]:
        return {s: self.q[s] for s in symbols if s in self.q}

    async def ensure(self, symbols: list[str], max_age: float = 60) -> dict[str, dict]:
        """Return quotes, fetching any that are missing or older than max_age."""
        now = time.time()
        need = [s for s in symbols if s not in self.q or now - self.updated.get(s, 0) > max_age]
        if need:
            try:
                fresh = await asyncio.wait_for(yahoo.quotes(need), timeout=10)
                self._merge(fresh)
            except asyncio.TimeoutError:
                log.warning("ensure quotes timed out for %d symbols; serving cached values", len(need))
            except core.ProviderError as e:
                log.warning("ensure quotes failed: %s", e)
        return self.get(symbols)

    def touch(self, symbols: list[str]):
        now = time.time()
        for s in symbols:
            self.viewed[s] = now

    # -------------------------------------------------- writes
    def _merge(self, fresh: dict[str, dict]):
        now = time.time()
        changed = []
        for s, qd in fresh.items():
            old = self.q.get(s)
            # keep a streamed price if it is newer than the polled one
            if old and old.get("ts") and qd.get("ts") and old["ts"] > qd["ts"] and old.get("_streamed"):
                for k in ("price", "change", "change_pct", "high", "low", "ts"):
                    qd[k] = old.get(k, qd.get(k))
                qd["_streamed"] = True
            self.q[s] = qd
            self.updated[s] = now
            changed.append(s)
        if changed:
            hub.publish("quotes", {"quotes": [self._public(self.q[s]) for s in changed]})

    def on_tick(self, tick: dict):
        s = tick["symbol"]
        base = self.q.get(s)
        if not base:
            return
        if base.get("ts") and tick.get("ts") and tick["ts"] < base["ts"]:
            return
        upd = dict(base)
        upd.update({k: v for k, v in tick.items() if k != "symbol"})
        prev = upd.get("prev_close")
        if prev and upd.get("price") is not None:
            upd["change"] = upd["price"] - prev
            upd["change_pct"] = upd["change"] / prev * 100
            if upd.get("asset_class") == "fx" and upd.get("pip"):
                upd["change_pips"] = upd["change"] / upd["pip"]
        upd["_streamed"] = True
        self.q[s] = upd
        self.updated[s] = time.time()
        self._pending_ticks[s] = upd

    async def flush_ticks_loop(self):
        while True:
            await asyncio.sleep(1.0)
            if self._pending_ticks:
                batch = [self._public(v) for v in self._pending_ticks.values()]
                self._pending_ticks.clear()
                hub.publish("ticks", {"quotes": batch})

    @staticmethod
    def _public(qd: dict) -> dict:
        d = {k: v for k, v in qd.items() if not k.startswith("_")}
        d["streamed"] = bool(qd.get("_streamed"))
        return d

    def public(self, s: str) -> dict | None:
        qd = self.q.get(s)
        return self._public(qd) if qd else None

    # -------------------------------------------------- universes
    @staticmethod
    def core_symbols() -> list[str]:
        syms = [s for _, s, *_ in U.INDICES] + [s for s, *_ in U.FUTURES]
        syms += [U.fx_symbol(p) for p in U.FX_MAJORS + U.FX_CROSSES + U.FX_EM + U.strength_pairs()]
        syms += [U.DXY] + [s for s, *_ in U.COMMODITIES] + [s for s, *_ in U.CRYPTO]
        syms += [s for s, *_ in U.VOL if s != "^V2TX"] + [s for s, *_ in U.RATES_INTRADAY]
        syms += [s for s, _ in U.SECTOR_ETFS]
        syms += [p for p, _ in U.INDEX_PROXIES.values()]
        syms += [v[0] for v in U.FX_TO_USD.values()]
        return list(dict.fromkeys(syms))

    @staticmethod
    def stock_symbols() -> list[str]:
        return [s for s, *_ in U.STOCKS]

    def stream_symbols(self) -> set[str]:
        core_stream = (set(U.OVERVIEW_SNAPSHOT) | {s for s, *_ in U.FUTURES}
                       | {U.fx_symbol(p) for p in U.FX_MAJORS + ["EURGBP", "EURJPY", "EURCHF"]}
                       | {"BZ=F", "CL=F", "GC=F", "SI=F", "NG=F", "HG=F", "BTC-USD", "ETH-USD", "SOL-USD",
                          "^VIX", "^TNX", "^FVX", "^TYX", U.DXY})
        recent = {s for s, t in self.viewed.items() if time.time() - t < 600}
        return core_stream | recent | self.extra_symbols

    # -------------------------------------------------- loops
    async def core_loop(self):
        await asyncio.sleep(0.5)
        while True:
            t0 = time.time()
            try:
                syms = self.core_symbols() + sorted(self.extra_symbols)
                fresh = await yahoo.quotes(syms)
                self._merge(fresh)
                self.last_core_refresh = time.time()
            except Exception as e:  # never let the loop die
                log.warning("core refresh failed: %s", e)
            await asyncio.sleep(max(5.0, QUOTE_REFRESH_SEC - (time.time() - t0)))

    async def stock_loop(self):
        await asyncio.sleep(4)
        while True:
            t0 = time.time()
            try:
                fresh = await yahoo.quotes(self.stock_symbols())
                self._merge(fresh)
                self.last_stock_refresh = time.time()
            except Exception as e:
                log.warning("stock refresh failed: %s", e)
            await asyncio.sleep(max(15.0, STOCK_REFRESH_SEC - (time.time() - t0)))

    async def stream_manager_loop(self):
        if not ENABLE_STREAMING:
            return
        self.streamer = yahoo.Streamer(self.on_tick)
        await self.streamer.set_symbols(self.stream_symbols())
        self.streamer.start()
        while True:
            await asyncio.sleep(10)
            try:
                await self.streamer.set_symbols(self.stream_symbols())
            except Exception as e:
                log.warning("stream resubscribe failed: %s", e)

    def status(self) -> dict:
        s = self.streamer
        return {
            "quotes_in_store": len(self.q),
            "last_core_refresh": self.last_core_refresh,
            "last_stock_refresh": self.last_stock_refresh,
            "core_refresh_sec": QUOTE_REFRESH_SEC, "stock_refresh_sec": STOCK_REFRESH_SEC,
            "streaming": {"enabled": ENABLE_STREAMING, "connected": bool(s and s.connected),
                          "symbols": len(s.symbols) if s else 0,
                          "messages": s.msg_count if s else 0, "last_message": s.last_msg if s else None},
            "sse_clients": len(hub.subs),
        }


store = QuoteStore()
