import { ArrowDown, ArrowUp, Pencil, Plus, Trash2, X } from 'lucide-react'
import { useEffect, useMemo, useState } from 'react'
import { QuoteTable } from '../components/QuoteTable'
import { PageHeader, Panel, Seg, Skeleton, Warning } from '../components/ui'
import { api, del, patch, post, put } from '../lib/api'
import type { Quote } from '../lib/types'
import { useQuotes } from '../store/quotes'
import { useUI } from '../store/ui'

interface Item { symbol: string; name: string; asset_class: string | null; position: number }
interface WL { id: number; name: string; items: Item[] }
const AC: Record<string, string> = { index: 'Indices', equity: 'Equities', fx: 'FX', commodity: 'Commodities', crypto: 'Crypto', rate: 'Rates', volatility: 'Volatility', future: 'Futures', etf: 'ETFs' }

export default function Watchlists() {
  const [lists, setLists] = useState<WL[] | null>(null)
  const [active, setActive] = useState<number | null>(null)
  const [group, setGroup] = useState<'class' | 'flat'>('class')
  const [renaming, setRenaming] = useState(false)
  const [name, setName] = useState('')
  const [q, setQ] = useState('')
  const [res, setRes] = useState<any[]>([])
  const merge = useQuotes((s) => s.merge)
  const toast = useUI((s) => s.toast)
  const load = async () => {
    const d = await api<{ lists: WL[] }>('/watchlists')
    setLists(d.lists)
    if (d.lists.length && (active == null || !d.lists.find((l) => l.id === active))) setActive(d.lists[0].id)
  }
  useEffect(() => { load() }, [])
  const wl = lists?.find((l) => l.id === active)
  const syms = useMemo(() => (wl?.items || []).map((i) => i.symbol).filter((s) => !s.includes(':')), [wl])
  useEffect(() => {
    if (!syms.length) return
    const f = () => api(`/quotes?symbols=${encodeURIComponent(syms.join(','))}`).then((d) => merge(Object.values(d.quotes) as Quote[])).catch(() => {})
    f()
    const id = setInterval(f, 20000)
    return () => clearInterval(id)
  }, [syms.join(','), merge])
  useEffect(() => {
    if (!q.trim()) { setRes([]); return }
    const t = setTimeout(() => api(`/search?q=${encodeURIComponent(q)}`).then((d) => setRes(d.results.slice(0, 8))).catch(() => {}), 180)
    return () => clearTimeout(t)
  }, [q])

  if (!lists) return <Skeleton rows={10} />
  const addItem = async (r: any) => {
    if (!wl) return
    await post(`/watchlists/${wl.id}/items`, { symbol: r.symbol, name: r.name, asset_class: r.asset_class })
    setQ(''); setRes([]); load()
  }
  const move = async (idx: number, d: number) => {
    if (!wl) return
    const arr = [...wl.items]
    const j = idx + d
    if (j < 0 || j >= arr.length) return
    ;[arr[idx], arr[j]] = [arr[j], arr[idx]]
    await put(`/watchlists/${wl.id}/order`, { symbols: arr.map((i) => i.symbol) })
    load()
  }
  const groups = group === 'class'
    ? Object.entries((wl?.items || []).reduce((acc: Record<string, Item[]>, i) => { const k = AC[i.asset_class || ''] || 'Other'; (acc[k] ||= []).push(i); return acc }, {}))
    : [['All instruments', wl?.items || []] as [string, Item[]]]
  return (
    <div className="space-y-3">
      <PageHeader title="My watchlists" subtitle="Saved locally in your terminal database · add instruments from here, from search (⌘K) or from any instrument panel" />
      <div className="flex flex-wrap items-center gap-1.5">
        {lists.map((l) => (
          <button key={l.id} onClick={() => setActive(l.id)} className={`rounded-lg border px-3 py-1.5 text-xs ${l.id === active ? 'border-accent bg-accent/10 text-ink' : 'border-line text-mute hover:text-ink'}`}>
            {l.name} <span className="text-faint">{l.items.length}</span>
          </button>
        ))}
        <button className="btn" onClick={async () => { const r = await post<{ id: number }>('/watchlists', { name: `Watchlist ${lists.length + 1}` }); await load(); setActive(r.id) }}><Plus size={13} /> New list</button>
      </div>
      {wl ? (
        <Panel title={renaming ? (
          <span className="flex items-center gap-1 normal-case"><input autoFocus className="input !w-56" value={name} onChange={(e) => setName(e.target.value)} onKeyDown={async (e) => { if (e.key === 'Enter') { await patch(`/watchlists/${wl.id}`, { name }); setRenaming(false); load() } }} /><button onClick={() => setRenaming(false)}><X size={13} /></button></span>
        ) : wl.name}
          right={<div className="flex items-center gap-1.5">
            <Seg value={group} options={[{ v: 'class', l: 'By asset class' }, { v: 'flat', l: 'Custom order' }]} onChange={setGroup} />
            <button className="btn" onClick={() => { setName(wl.name); setRenaming(true) }}><Pencil size={12} /> Rename</button>
            <button className="btn hover:!border-down hover:!text-down" onClick={async () => { if (confirm(`Delete watchlist “${wl.name}”?`)) { await del(`/watchlists/${wl.id}`); setActive(null); load(); toast({ title: 'Watchlist deleted' }) } }}><Trash2 size={12} /> Delete</button>
          </div>}>
          <div className="relative px-3.5 pb-2">
            <div className="flex items-center gap-2"><Plus size={13} className="text-faint" /><input className="input !w-80" placeholder="Add instrument: ticker, company, pair, commodity…" value={q} onChange={(e) => setQ(e.target.value)} /></div>
            {res.length > 0 && (
              <div className="absolute z-20 mt-1 w-[420px] rounded-lg border border-line bg-panel p-1 shadow-xl">
                {res.map((r) => <button key={r.symbol} onClick={() => addItem(r)} className="flex w-full justify-between gap-2 rounded px-2 py-1 text-left text-xs hover:bg-panel2"><span className="mono font-medium">{r.symbol}</span><span className="truncate text-mute">{r.name}</span></button>)}
              </div>
            )}
          </div>
          {!wl.items.length && <div className="p-8 text-center text-faint">Empty list — add instruments above.</div>}
          {groups.map(([g, items]) => items.length > 0 && (
            <div key={g}>
              {group === 'class' && <div className="bg-panel2/60 px-3.5 py-1 text-2xs font-semibold uppercase tracking-wider text-mute">{g}</div>}
              <QuoteTable rows={items.map((i) => ({ symbol: i.symbol, name: i.name, sub: i.symbol }))}
                cols={['name', 'price', 'change', 'pct', 'range', 'w52bar', 'volume', 'time', 'status']} dense
                renderName={(r) => {
                  const idx = wl.items.findIndex((x) => x.symbol === r.symbol)
                  return (
                    <div className="flex items-center gap-2">
                      {group === 'flat' && <span className="flex flex-col" onClick={(e) => e.stopPropagation()}>
                        <button onClick={() => move(idx, -1)} className="text-faint hover:text-ink"><ArrowUp size={10} /></button>
                        <button onClick={() => move(idx, 1)} className="text-faint hover:text-ink"><ArrowDown size={10} /></button>
                      </span>}
                      <div className="min-w-0"><div className="truncate font-medium">{r.name}</div><div className="text-2xs text-faint">{r.symbol}</div></div>
                      <button onClick={async (e) => { e.stopPropagation(); await del(`/watchlists/${wl.id}/items/${encodeURIComponent(r.symbol)}`); load() }} className="ml-auto text-faint hover:text-down" title="Remove"><X size={12} /></button>
                    </div>
                  )
                }} />
            </div>
          ))}
        </Panel>
      ) : <Warning kind="info">Create a watchlist to get started.</Warning>}
    </div>
  )
}
