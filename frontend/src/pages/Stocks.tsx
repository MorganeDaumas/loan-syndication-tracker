import { useMemo, useState } from 'react'
import { BarList, heatColor } from '../components/Charts'
import { QuoteTable } from '../components/QuoteTable'
import { PageHeader, Panel, Seg, Skeleton, SourceLine, Warning } from '../components/ui'
import { usePoll } from '../hooks/usePoll'
import { fmtBig, fmtPct } from '../lib/format'
import type { Quote } from '../lib/types'
import { useQuotes } from '../store/quotes'
import { useUI } from '../store/ui'

const REG = [{ v: 'ALL', l: 'All' }, { v: 'US', l: 'United States' }, { v: 'EU', l: 'Europe' }, { v: 'ASIA', l: 'Asia' }, { v: 'EM', l: 'Emerging' }]

export default function Stocks() {
  const { data, error, loading, updatedAt } = usePoll<any>('/stocks', 60000)
  const movers = usePoll<any>('/stocks/movers', 180000)
  const quotes = useQuotes((s) => s.quotes)
  const openDrawer = useUI((s) => s.openDrawer)
  const [region, setRegion] = useState('ALL')
  const [sector, setSector] = useState('ALL')
  const [q, setQ] = useState('')
  const [view, setView] = useState<'table' | 'heatmap'>('table')

  const rows = useMemo(() => {
    if (!data) return []
    const ql = q.toLowerCase()
    return data.rows
      .filter((r: any) => (region === 'ALL' || r.region === region) && (sector === 'ALL' || r.sector === sector))
      .filter((r: any) => !ql || r.symbol.toLowerCase().includes(ql) || r.name.toLowerCase().includes(ql))
      .map((r: any) => ({ symbol: r.symbol, name: r.name, sub: `${r.symbol} · ${r.region}`, quote: r.quote, extra: { sector: r.sector } }))
  }, [data, region, sector, q])

  if (loading && !data) return <Skeleton rows={14} />
  if (error && !data) return <Warning kind="error">{error}</Warning>
  const sectors: string[] = Array.from(new Set(data.rows.map((r: any) => r.sector))) as string[]
  const sectorPerf = sectors.map((s) => {
    const rs = data.rows.filter((r: any) => r.sector === s && (region === 'ALL' || r.region === region))
    const vals = rs.map((r: any) => (quotes[r.symbol] || r.quote)?.change_pct).filter((v: any) => v != null) as number[]
    return { key: s, label: s, value: vals.length ? vals.reduce((a, b) => a + b, 0) / vals.length : null }
  }).sort((a, b) => (b.value ?? -99) - (a.value ?? -99))

  return (
    <div className="space-y-3">
      <PageHeader title="Stocks & equities" subtitle={`${data.rows.length} large caps across the US, Europe, Asia and emerging markets · search any other ticker with ⌘K`} />
      <div className="grid grid-cols-12 gap-3">
        <Panel className="col-span-12 lg:col-span-4" title={`Sector performance — ${region === 'ALL' ? 'all regions' : region} (equal-weighted, calculated)`}>
          <div className="px-3 pb-3"><BarList items={sectorPerf} onClick={(k) => setSector(sector === k ? 'ALL' : k)} /></div>
        </Panel>
        <Panel className="col-span-12 lg:col-span-4" title="US market-wide top gainers" footer="Yahoo Finance predefined screener (US-listed, delayed)">
          <QuoteTable rows={(movers.data?.data?.gainers || []).slice(0, 8).map((x: Quote) => ({ symbol: x.symbol, name: x.name, sub: x.symbol }))} cols={['name', 'price', 'pct', 'volume']} dense empty={movers.error || 'Loading…'} />
        </Panel>
        <Panel className="col-span-12 lg:col-span-4" title="US market-wide top losers" footer="Yahoo Finance predefined screener (US-listed, delayed)">
          <QuoteTable rows={(movers.data?.data?.losers || []).slice(0, 8).map((x: Quote) => ({ symbol: x.symbol, name: x.name, sub: x.symbol }))} cols={['name', 'price', 'pct', 'volume']} dense empty={movers.error || 'Loading…'} />
        </Panel>
      </div>
      <Panel title="Stock screener"
        right={<div className="flex flex-wrap items-center gap-2">
          <input className="input !w-48" placeholder="Filter name / ticker" value={q} onChange={(e) => setQ(e.target.value)} />
          <Seg value={region} options={REG} onChange={setRegion} />
          <select className="input !w-auto" value={sector} onChange={(e) => setSector(e.target.value)}>
            <option value="ALL">All sectors</option>
            {data.sectors && sectors.map((s) => <option key={s} value={s}>{s}</option>)}
          </select>
          <Seg value={view} options={[{ v: 'table', l: 'Table' }, { v: 'heatmap', l: 'Heatmap' }]} onChange={setView} />
        </div>}
        footer={<SourceLine source="Yahoo Finance" status="US stocks: Nasdaq real-time last sale where flagged RT; other exchanges delayed 15–20 min" updated={data.ts || updatedAt} />}>
        {view === 'table' ? (
          <QuoteTable rows={rows} cols={['name', 'sector', 'price', 'ccy', 'pct', 'mcapusd', 'mcap', 'volume', 'pe', 'eps', 'div', 'w52bar', 'time', 'status']} dense maxHeight="70vh" defaultSort={{ key: 'mcapusd', desc: true }} />
        ) : (
          <div className="grid grid-cols-3 gap-1 p-3 sm:grid-cols-6 lg:grid-cols-10">
            {rows.map((r: any) => {
              const x = quotes[r.symbol] || r.quote
              return (
                <button key={r.symbol} onClick={() => openDrawer(r.symbol, r.name)} className="rounded-md px-1.5 py-1.5 text-left hover:ring-1 hover:ring-accent" style={{ background: heatColor(x?.change_pct, 3) }}>
                  <div className="truncate text-[10.5px] font-semibold">{r.name}</div>
                  <div className="flex justify-between text-[10px]"><span className="num">{x?.change_pct != null ? fmtPct(x.change_pct) : 'n/a'}</span><span className="text-faint">{x?.market_cap_usd != null ? '$' + fmtBig(x.market_cap_usd, 0) : ''}</span></div>
                </button>
              )
            })}
          </div>
        )}
      </Panel>
    </div>
  )
}
