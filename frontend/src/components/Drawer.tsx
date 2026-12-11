import { Bell, LineChart as LineIcon, Plus, Star, X } from 'lucide-react'
import { useEffect, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { api, post } from '../lib/api'
import { ago, fmtBig, fmtNum, fmtPrice, fmtTime } from '../lib/format'
import type { Quote } from '../lib/types'
import { useQuote, useQuotes } from '../store/quotes'
import { useUI } from '../store/ui'
import { PriceChart } from './PriceChart'
import { FundamentalsTab, RelatedTab, TechnicalsTab, ValuationTab } from './Research'
import { decimalsFor } from '../lib/format'
import { Change, LivePrice, MarketState, RangeBar, Stat, StatusBadge, Warning } from './ui'

type Tab = 'overview' | 'chart' | 'valuation' | 'technicals' | 'fundamentals' | 'history' | 'related'
const TABS: { v: Tab; l: string }[] = [{ v: 'overview', l: 'OVERVIEW' }, { v: 'chart', l: 'CHART' }, { v: 'valuation', l: 'VALUATION' }, { v: 'technicals', l: 'TECHNICALS' }, { v: 'fundamentals', l: 'FUNDAMENTALS' }, { v: 'history', l: 'HISTORY' }, { v: 'related', l: 'RELATED' }]
const isSeries = (s: string) => /^(FRED|UST|BBK|BOE|STOXX|IRS|MACRO):/.test(s)

export function InstrumentDrawer() {
  const symbol = useUI((s) => s.drawerSymbol)
  const name = useUI((s) => s.drawerName)
  const close = useUI((s) => s.closeDrawer)
  const merge = useQuotes((s) => s.merge)
  const q = useQuote(symbol || undefined)
  const [err, setErr] = useState<string | null>(null)
  const [panel, setPanel] = useState<'none' | 'watch' | 'alert'>('none')
  const [tab, setTab] = useState<Tab>('overview')

  useEffect(() => {
    if (!symbol) return
    setErr(null)
    setPanel('none')
    setTab('overview')
    if (isSeries(symbol)) return
    const load = () => api<{ quotes: Record<string, Quote>; missing: string[] }>(`/quotes?symbols=${encodeURIComponent(symbol)}`)
      .then((d) => {
        merge(Object.values(d.quotes))
        if (d.missing.length) setErr('Quote unavailable from the data provider for this symbol.')
      })
      .catch((e) => setErr(e.message))
    load()
    const id = setInterval(load, 20000)
    const onKey = (e: KeyboardEvent) => e.key === 'Escape' && close()
    window.addEventListener('keydown', onKey)
    return () => { clearInterval(id); window.removeEventListener('keydown', onKey) }
  }, [symbol, merge, close])

  if (!symbol) return null
  const series = isSeries(symbol)
  return (
    <div className="fixed inset-0 z-[60] flex justify-end bg-black/40 backdrop-blur-[2px]" onClick={close}>
      <div className="fade-in flex h-full w-[860px] max-w-[96vw] flex-col overflow-y-auto border-l border-line bg-panel shadow-2xl" onClick={(e) => e.stopPropagation()}>
        <div className="sticky top-0 z-10 border-b border-line bg-panel/95 px-5 py-3 backdrop-blur">
          <div className="flex items-start gap-3">
            <div className="min-w-0 flex-1">
              <div className="flex items-center gap-2">
                <h2 className="truncate text-base font-semibold">{q?.long_name || q?.name || name || symbol}</h2>
                {q?.status && <StatusBadge status={q.status} />}
                <MarketState q={q} />
              </div>
              <div className="mt-0.5 flex flex-wrap items-center gap-x-2 text-2xs text-faint">
                <span className="mono text-mute">{symbol}</span>
                {q?.exchange && <span>· {q.exchange}</span>}
                {q?.currency && <span>· {q.currency}</span>}
                {q?.unit && <span>· {q.unit}</span>}
                {q?.ts && <span>· Last update {fmtTime(q.ts, { seconds: true, date: 'always' })} ({ago(q.ts)})</span>}
                {q?.provider && <span>· {q.provider}</span>}
              </div>
            </div>
            {!series && (
              <div className="text-right">
                <div className="text-2xl font-semibold tracking-tight"><LivePrice symbol={symbol} /></div>
                <Change value={q?.change} pct={q?.change_pct} digits={q && (q.price ?? 0) < 20 ? 4 : 2} className="text-sm" />
              </div>
            )}
            <button onClick={close} className="ml-2 rounded-lg p-1 text-faint hover:bg-panel2 hover:text-ink"><X size={18} /></button>
          </div>
          <div className="mt-2.5 flex flex-wrap gap-2">
            <button className="btn" onClick={() => setPanel(panel === 'watch' ? 'none' : 'watch')}><Star size={13} /> Add to watchlist</button>
            {!series && <button className="btn" onClick={() => setPanel(panel === 'alert' ? 'none' : 'alert')}><Bell size={13} /> Create alert</button>}
            <CompareBtn symbol={symbol} />
          </div>
          {panel === 'watch' && <WatchPicker symbol={symbol} name={q?.name || name || symbol} assetClass={q?.asset_class} onDone={() => setPanel('none')} />}
          {panel === 'alert' && <AlertForm symbol={symbol} q={q} onDone={() => setPanel('none')} />}
        </div>
        <div className="space-y-4 p-5">
          {err && <Warning kind="error">{err}</Warning>}
          {q?.proxy_note && <Warning kind="info">{q.proxy_note}</Warning>}
          {q?.note && <div className="text-2xs text-faint">{q.note}</div>}
          <div className="flex flex-wrap gap-1 border-b border-line pb-2">
            {TABS.filter((t) => !(series && ['technicals', 'fundamentals', 'related'].includes(t.v))).map((t) => (
              <button key={t.v} onClick={() => setTab(t.v)} className={`rounded-md px-2.5 py-1 text-[11px] font-semibold tracking-wider ${tab === t.v ? 'bg-accent/15 text-accent' : 'text-mute hover:bg-panel2 hover:text-ink'}`}>{t.l}</button>
            ))}
          </div>
          {tab === 'overview' && (<>
            <PriceChart symbol={symbol} height={300} compact defaultRange={series ? '1y' : q?.asset_class === 'fx' || q?.asset_class === 'crypto' ? '1mo' : '1y'} quoteRef={q || undefined} />
          {!series && q && (
            <div className="grid grid-cols-2 gap-4 rounded-xl border border-line bg-panel2/60 p-4 md:grid-cols-4">
              <Stat label="Previous close" value={fmtPrice(q, q.prev_close)} />
              <Stat label="Open" value={fmtPrice(q, q.open)} />
              <Stat label="Day range" value={q.low != null ? `${fmtPrice(q, q.low)} – ${fmtPrice(q, q.high)}` : '—'} />
              <Stat label="52-week range" value={q.w52_low != null ? `${fmtPrice(q, q.w52_low)} – ${fmtPrice(q, q.w52_high)}` : '—'} sub={<RangeBar low={q.w52_low} high={q.w52_high} value={q.price} className="mt-1.5" />} />
              <Stat label="Volume" value={q.volume ? fmtBig(q.volume) : '—'} sub={q.avg_volume ? `3m avg ${fmtBig(q.avg_volume)}` : undefined} />
              {q.asset_class === 'fx' && <Stat label="Change (pips)" value={q.change_pips != null ? fmtNum(q.change_pips, 1) : '—'} />}
              <Stat label="Bid / Ask" value={q.bid && q.ask ? `${fmtPrice(q, q.bid)} / ${fmtPrice(q, q.ask)}` : 'n/a'} />
              {q.market_cap != null && <Stat label="Market cap" value={fmtBig(q.market_cap)} />}
              {q.pe != null && <Stat label="P/E (ttm)" value={fmtNum(q.pe, 1)} sub={q.forward_pe ? `fwd ${fmtNum(q.forward_pe, 1)}` : undefined} />}
              {q.eps != null && <Stat label="EPS (ttm)" value={fmtNum(q.eps, 2)} />}
              {q.div_yield != null && <Stat label="Dividend yield" value={`${fmtNum(q.div_yield, 2)}%`} />}
              {q.fifty_day_avg != null && <Stat label="50d / 200d avg" value={`${fmtPrice(q, q.fifty_day_avg)} / ${fmtPrice(q, q.two_hundred_day_avg)}`} />}
              {(q.pre_price || q.post_price) && (
                <Stat label={q.pre_price ? 'Pre-market' : 'After hours'} value={fmtPrice(q, q.pre_price || q.post_price)}
                  sub={<Change pct={q.pre_price ? q.pre_change_pct : q.post_change_pct} />} />
              )}
              <Stat label="Data status" value={q.status?.label || '—'} sub={q.status?.source_name || undefined} />
            </div>
          )}
          </>)}
          {tab === 'chart' && <PriceChart symbol={symbol} height={440} defaultRange={series ? '1y' : q?.asset_class === 'fx' || q?.asset_class === 'crypto' ? '1mo' : '1y'} quoteRef={q || undefined} />}
          {tab === 'valuation' && <ValuationTab symbol={symbol} />}
          {tab === 'technicals' && <TechnicalsTab symbol={symbol} digits={decimalsFor({ ...(q || {}), symbol }, q?.price ?? 0)} />}
          {tab === 'fundamentals' && <FundamentalsTab symbol={symbol} q={q} />}
          {tab === 'history' && (<>
            <PriceChart symbol={symbol} height={420} defaultRange="max" quoteRef={q || undefined} />
            <div className="text-2xs text-faint">Full available history from the provider, with major market events annotated. Series start when the source starts — nothing is extended backwards. Use the History page for long official series back to 1960.</div>
          </>)}
          {tab === 'related' && <RelatedTab symbol={symbol} />}
          <div className="text-2xs leading-relaxed text-faint">
            Prices from Yahoo Finance (unofficial endpoints, best-effort). Real-time / delayed status is taken from the provider's own metadata for each quote.
            Volume is unavailable for most indices and spot FX.
          </div>
        </div>
      </div>
    </div>
  )
}

function CompareBtn({ symbol }: { symbol: string }) {
  const nav = useNavigate()
  const compare = useUI((s) => s.compare)
  const setCompare = useUI((s) => s.setCompare)
  const close = useUI((s) => s.closeDrawer)
  return (
    <button className="btn" onClick={() => { if (!compare.includes(symbol)) setCompare([...compare, symbol].slice(-8)); close(); nav('/compare') }}>
      <LineIcon size={13} /> Compare
    </button>
  )
}

function WatchPicker({ symbol, name, assetClass, onDone }: { symbol: string; name: string; assetClass?: string; onDone: () => void }) {
  const [lists, setLists] = useState<{ id: number; name: string; items: { symbol: string }[] }[]>([])
  const [newName, setNewName] = useState('')
  const toast = useUI((s) => s.toast)
  useEffect(() => { api('/watchlists').then((d) => setLists(d.lists)) }, [])
  const add = async (id: number, lname: string) => {
    await post(`/watchlists/${id}/items`, { symbol, name, asset_class: assetClass })
    toast({ title: `Added to “${lname}”`, body: name, kind: 'success' })
    onDone()
  }
  const create = async () => {
    if (!newName.trim()) return
    const r = await post<{ id: number }>('/watchlists', { name: newName.trim() })
    await add(r.id, newName.trim())
  }
  return (
    <div className="mt-2 rounded-xl border border-line bg-panel2 p-3">
      <div className="mb-2 text-2xs uppercase tracking-wider text-faint">Add {symbol} to…</div>
      <div className="flex flex-wrap gap-1.5">
        {lists.map((l) => {
          const has = l.items.some((i) => i.symbol === symbol)
          return <button key={l.id} disabled={has} className={`btn ${has ? 'opacity-50' : ''}`} onClick={() => add(l.id, l.name)}>{has ? '✓ ' : ''}{l.name}</button>
        })}
      </div>
      <div className="mt-2 flex gap-2">
        <input className="input" placeholder="New watchlist name" value={newName} onChange={(e) => setNewName(e.target.value)} onKeyDown={(e) => e.key === 'Enter' && create()} />
        <button className="btn-primary" onClick={create}><Plus size={13} />Create & add</button>
      </div>
    </div>
  )
}

export function AlertForm({ symbol, q, onDone }: { symbol: string; q: Quote | null; onDone: () => void }) {
  const [op, setOp] = useState<'above' | 'below' | 'abs_pct_ge'>('above')
  const [value, setValue] = useState<string>(q?.price != null ? String(+q.price.toPrecision(6)) : '')
  const [repeat, setRepeat] = useState(false)
  const toast = useUI((s) => s.toast)
  const kind = q?.asset_class === 'fx' ? 'fx' : q?.asset_class === 'rate' ? 'yield' : op === 'abs_pct_ge' ? 'pct' : 'price'
  const save = async () => {
    const v = parseFloat(value)
    if (!Number.isFinite(v)) return
    await post('/alerts', { kind, symbol, label: q?.name || symbol, op, value: v, repeat })
    toast({ title: 'Alert created', body: `${q?.name || symbol} ${op === 'above' ? '≥' : op === 'below' ? '≤' : '|move| ≥'} ${v}${op === 'abs_pct_ge' ? '%' : ''}`, kind: 'success' })
    if ('Notification' in window && Notification.permission === 'default') Notification.requestPermission().catch(() => {})
    onDone()
  }
  return (
    <div className="mt-2 flex flex-wrap items-end gap-2 rounded-xl border border-line bg-panel2 p-3">
      <div>
        <div className="mb-1 text-2xs text-faint">Condition</div>
        <select className="input !w-auto" value={op} onChange={(e) => setOp(e.target.value as any)}>
          <option value="above">Price rises to / above</option>
          <option value="below">Price falls to / below</option>
          <option value="abs_pct_ge">Daily move of at least ±%</option>
        </select>
      </div>
      <div>
        <div className="mb-1 text-2xs text-faint">{op === 'abs_pct_ge' ? 'Threshold (%)' : `Level${q?.asset_class === 'rate' ? ' (yield %)' : ''}`}</div>
        <input className="input !w-32" value={value} onChange={(e) => setValue(e.target.value)} inputMode="decimal" />
      </div>
      <label className="flex items-center gap-1.5 pb-1.5 text-2xs text-mute"><input type="checkbox" checked={repeat} onChange={(e) => setRepeat(e.target.checked)} /> Re-arm after trigger</label>
      <button className="btn-primary" onClick={save}><Bell size={13} />Save alert</button>
    </div>
  )
}
