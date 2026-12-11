import { create } from 'zustand'
import type { Quote } from '../lib/types'

interface QuoteState {
  quotes: Record<string, Quote>
  flash: Record<string, { dir: 'up' | 'down'; at: number }>
  merge: (list: (Quote | null | undefined)[], fromTick?: boolean) => void
}

export const useQuotes = create<QuoteState>((set) => ({
  quotes: {},
  flash: {},
  merge: (list, fromTick = false) =>
    set((s) => {
      const quotes = { ...s.quotes }
      const flash = { ...s.flash }
      const now = Date.now()
      let changed = false
      for (const q of list) {
        if (!q || !q.symbol) continue
        const old = quotes[q.symbol]
        if (old && old.ts && q.ts && q.ts < old.ts && !fromTick) continue
        if (old && old.price != null && q.price != null && q.price !== old.price) {
          flash[q.symbol] = { dir: q.price > old.price ? 'up' : 'down', at: now }
        }
        quotes[q.symbol] = old ? { ...old, ...q } : q
        changed = true
      }
      return changed ? { quotes, flash } : s
    }),
}))

export function useQuote(symbol: string | undefined, fallback?: Quote | null): Quote | null {
  const q = useQuotes((s) => (symbol ? s.quotes[symbol] : undefined))
  return q || fallback || null
}

export function useFlash(symbol: string | undefined): string {
  const f = useQuotes((s) => (symbol ? s.flash[symbol] : undefined))
  if (!f || Date.now() - f.at > 1300) return ''
  return f.dir === 'up' ? 'flash-up' : 'flash-down'
}
