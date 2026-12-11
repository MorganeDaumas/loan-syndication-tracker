import { Search as SearchIcon } from 'lucide-react'
import { useEffect, useRef, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { api } from '../lib/api'
import { MARKETS, NAV, TOOLS } from './Shell'
import { useUI } from '../store/ui'

interface Res { symbol: string; name: string; asset_class?: string; exchange?: string; source?: string; sector?: string }

const AC_LABEL: Record<string, string> = {
  index: 'Index', equity: 'Stock', fx: 'FX', commodity: 'Commodity', crypto: 'Crypto', cryptocurrency: 'Crypto', future: 'Future',
  volatility: 'Volatility', rate: 'Rate', macro: 'Macro', etf: 'ETF', mutualfund: 'Fund', currency: 'FX',
}

export function SearchPalette() {
  const open = useUI((s) => s.searchOpen)
  const setOpen = useUI((s) => s.setSearchOpen)
  const openDrawer = useUI((s) => s.openDrawer)
  const nav = useNavigate()
  const [q, setQ] = useState('')
  const [res, setRes] = useState<Res[]>([])
  const [sel, setSel] = useState(0)
  const [loading, setLoading] = useState(false)
  const input = useRef<HTMLInputElement>(null)

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === 'k') {
        e.preventDefault()
        setOpen(true)
      }
      if (e.key === '/' && !(e.target instanceof HTMLInputElement) && !(e.target instanceof HTMLTextAreaElement)) {
        e.preventDefault()
        setOpen(true)
      }
      if (e.altKey && /^[0-9]$/.test(e.key)) {
        const n = [...NAV, ...MARKETS].find((x) => 'key' in x && x.key === e.key)
        if (n) nav(n.to)
      }
    }
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [setOpen, nav])

  useEffect(() => {
    if (open) {
      setTimeout(() => input.current?.focus(), 10)
      setSel(0)
    } else {
      setQ('')
      setRes([])
    }
  }, [open])

  useEffect(() => {
    if (!q.trim()) {
      setRes([])
      return
    }
    setLoading(true)
    const t = setTimeout(() => {
      api<{ results: Res[] }>(`/search?q=${encodeURIComponent(q.trim())}`)
        .then((d) => { setRes(d.results); setSel(0) })
        .catch(() => setRes([]))
        .finally(() => setLoading(false))
    }, 160)
    return () => clearTimeout(t)
  }, [q])

  if (!open) return null
  const pages = q.trim() ? [...NAV, ...MARKETS, ...TOOLS].filter((n) => n.label.toLowerCase().includes(q.toLowerCase())) : []
  const choose = (r: Res) => {
    setOpen(false)
    if (r.symbol.startsWith('MACRO:')) nav(`/macro?ind=${encodeURIComponent(r.symbol.slice(6))}`)
    else openDrawer(r.symbol, r.name)
  }
  const onKey = (e: React.KeyboardEvent) => {
    if (e.key === 'Escape') setOpen(false)
    if (e.key === 'ArrowDown') { e.preventDefault(); setSel((s) => Math.min(s + 1, res.length - 1)) }
    if (e.key === 'ArrowUp') { e.preventDefault(); setSel((s) => Math.max(s - 1, 0)) }
    if (e.key === 'Enter') {
      if (res[sel]) choose(res[sel])
      else if (q.trim()) choose({ symbol: q.trim().toUpperCase(), name: q.trim().toUpperCase() })
    }
  }
  return (
    <div className="fixed inset-0 z-[70] flex items-start justify-center bg-black/50 pt-[12vh] backdrop-blur-sm" onClick={() => setOpen(false)}>
      <div className="fade-in w-[640px] max-w-[92vw] overflow-hidden rounded-2xl border border-line bg-panel shadow-2xl" onClick={(e) => e.stopPropagation()}>
        <div className="flex items-center gap-2 border-b border-line px-4">
          <SearchIcon size={16} className="text-faint" />
          <input ref={input} value={q} onChange={(e) => setQ(e.target.value)} onKeyDown={onKey}
            placeholder="Apple, MC.PA, CAC 40, EUR/USD, gold, Bund, CPI, payrolls…" className="h-12 flex-1 bg-transparent text-sm outline-none placeholder:text-faint" />
          {loading && <span className="text-2xs text-faint">searching…</span>}
          <kbd className="rounded border border-line px-1.5 text-[10px] text-faint">esc</kbd>
        </div>
        <div className="max-h-[56vh] overflow-y-auto p-1.5">
          {pages.map((p) => (
            <button key={p.to} onClick={() => { setOpen(false); nav(p.to) }} className="flex w-full items-center gap-2.5 rounded-lg px-3 py-2 text-left text-xs hover:bg-panel2">
              <p.icon size={14} className="text-accent" /> Go to <b>{p.label}</b>
            </button>
          ))}
          {res.map((r, i) => (
            <button key={r.symbol + i} onMouseEnter={() => setSel(i)} onClick={() => choose(r)}
              className={`flex w-full items-center gap-3 rounded-lg px-3 py-2 text-left ${i === sel ? 'bg-accent/12' : 'hover:bg-panel2'}`}>
              <span className="mono w-[120px] shrink-0 truncate text-xs font-semibold text-ink">{r.symbol.replace('MACRO:', '')}</span>
              <span className="flex-1 truncate text-xs text-mute">{r.name}</span>
              {r.exchange && <span className="text-2xs text-faint">{r.exchange}</span>}
              <span className="chip">{AC_LABEL[r.asset_class || ''] || r.asset_class || '—'}</span>
            </button>
          ))}
          {!res.length && !pages.length && (
            <div className="px-4 py-8 text-center text-xs text-faint">
              {q ? (loading ? 'Searching…' : `No match. Press Enter to open “${q.toUpperCase()}” as a Yahoo ticker.`) : 'Type to search across indices, stocks, FX, commodities, crypto, rates and macro indicators.'}
            </div>
          )}
        </div>
        <div className="flex gap-4 border-t border-line px-4 py-2 text-[10px] text-faint">
          <span>↑↓ navigate</span><span>↵ open</span><span>⌥1–9 jump to section</span><span>/ or ⌘K search</span>
        </div>
      </div>
    </div>
  )
}
