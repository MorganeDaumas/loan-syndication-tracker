import { useCallback, useEffect, useRef, useState } from 'react'
import { api } from '../lib/api'
import { useQuotes } from '../store/quotes'
import type { Quote } from '../lib/types'

/** Fetch an endpoint, re-fetch every `interval` ms while the tab is visible, and push any quotes
 *  found in the payload into the live quote store (so SSE ticks keep them updated). */
/** Every section of the terminal refreshes at least every 20 seconds (the server decides how often
 *  each upstream source is actually re-read, so this never hammers the data providers). */
export const MAX_POLL_MS = 20000

export function usePoll<T = any>(path: string | null, requested = 20000, opts: { harvest?: (d: T) => (Quote | null | undefined)[] } = {}) {
  const interval = requested > 0 ? Math.min(requested, MAX_POLL_MS) : MAX_POLL_MS
  const [data, setData] = useState<T | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [loading, setLoading] = useState(true)
  const [updatedAt, setUpdatedAt] = useState<number | null>(null)
  const merge = useQuotes((s) => s.merge)
  const harvestRef = useRef(opts.harvest)
  harvestRef.current = opts.harvest
  const alive = useRef(true)

  const load = useCallback(async () => {
    if (!path) return
    try {
      const d = await api<T>(path)
      if (!alive.current) return
      setData(d)
      setError(null)
      setUpdatedAt(Date.now() / 1000)
      const h = harvestRef.current ? harvestRef.current(d) : autoHarvest(d)
      if (h.length) merge(h)
    } catch (e: any) {
      if (alive.current) setError(e?.message || 'Request failed')
    } finally {
      if (alive.current) setLoading(false)
    }
  }, [path, merge])

  useEffect(() => {
    alive.current = true
    setLoading(true)
    load()
    const id = setInterval(() => {
      if (document.visibilityState === 'visible') load()
    }, interval)
    const onVis = () => document.visibilityState === 'visible' && load()
    document.addEventListener('visibilitychange', onVis)
    return () => {
      alive.current = false
      clearInterval(id)
      document.removeEventListener('visibilitychange', onVis)
    }
  }, [load, interval])

  return { data, error, loading, refresh: load, updatedAt }
}

/** Find quote-shaped objects anywhere in a payload (depth-limited). */
export function autoHarvest(d: any, depth = 0, out: Quote[] = []): Quote[] {
  if (!d || depth > 4) return out
  if (Array.isArray(d)) {
    for (const x of d) autoHarvest(x, depth + 1, out)
  } else if (typeof d === 'object') {
    if (typeof d.symbol === 'string' && 'price' in d && 'change_pct' in d) out.push(d as Quote)
    else for (const k of Object.keys(d)) {
      const v = d[k]
      if (v && typeof v === 'object') autoHarvest(v, depth + 1, out)
    }
  }
  return out
}
