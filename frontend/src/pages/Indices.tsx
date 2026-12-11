import { useState } from 'react'
import { heatColor } from '../components/Charts'
import { PriceChart } from '../components/PriceChart'
import { QuoteTable } from '../components/QuoteTable'
import { PageHeader, Panel, Skeleton, SourceLine, Warning } from '../components/ui'
import { usePoll } from '../hooks/usePoll'
import { FLAG, fmtPct } from '../lib/format'
import type { Quote } from '../lib/types'
import { useQuotes } from '../store/quotes'
import { useUI } from '../store/ui'

const REGIONS: [string, string][] = [['US', 'United States'], ['EU', 'Europe'], ['ASIA', 'Asia-Pacific'], ['EM', 'Emerging & other markets'], ['GLOBAL', 'Global benchmarks (MSCI)']]

export default function Indices() {
  const { data, error, loading, updatedAt } = usePoll<any>('/indices', 30000)
  const [sel, setSel] = useState<{ symbol: string; name: string }>({ symbol: '^GSPC', name: 'S&P 500' })
  const quotes = useQuotes((s) => s.quotes)
  const openDrawer = useUI((s) => s.openDrawer)
  if (loading && !data) return <Skeleton rows={12} />
  if (error && !data) return <Warning kind="error">{error}</Warning>
  const all: { meta: any; quote: Quote }[] = Object.values(data.groups).flat() as any
  return (
    <div className="space-y-3">
      <PageHeader title="Equity indices" subtitle="Global benchmarks by region · click any row for the full chart, stats, alerts and watchlist actions" />
      <Panel title="Performance heatmap (today)">
        <div className="grid grid-cols-3 gap-1.5 p-3 sm:grid-cols-6 lg:grid-cols-8 2xl:grid-cols-12">
          {all.filter((r) => r.meta.symbol !== '^VIX').map((r) => {
            const q = quotes[r.meta.symbol] || r.quote
            return (
              <button key={r.meta.symbol} onClick={() => setSel({ symbol: r.meta.symbol, name: r.meta.name })} onDoubleClick={() => openDrawer(r.meta.symbol, r.meta.name)}
                className={`rounded-lg px-2 py-2 text-left transition-transform hover:scale-[1.03] ${sel.symbol === r.meta.symbol ? 'ring-2 ring-accent' : ''}`}
                style={{ background: heatColor(q?.change_pct, 2) }} title="Click to chart · double-click for details">
                <div className="truncate text-[11px] font-semibold">{FLAG[r.meta.country] || ''} {r.meta.short}</div>
                <div className="num text-xs">{q?.change_pct != null ? fmtPct(q.change_pct) : 'n/a'}</div>
              </button>
            )
          })}
        </div>
      </Panel>
      <div className="grid grid-cols-12 gap-3">
        <Panel className="col-span-12 xl:col-span-7" title={`${sel.name} — chart`}>
          <div className="px-3.5 pb-3"><PriceChart key={sel.symbol} symbol={sel.symbol} height={360} defaultRange="1y" quoteRef={quotes[sel.symbol]} /></div>
        </Panel>
        <Panel className="col-span-12 xl:col-span-5" title="Equity index futures" footer="CME / CBOT front-month futures, delayed ~10 min — useful to gauge the US cash open">
          <QuoteTable rows={(data.futures || []).map((q: Quote) => ({ symbol: q.symbol, name: q.name, sub: q.symbol }))} cols={['name', 'price', 'change', 'pct', 'range', 'time', 'status']} dense />
          <div className="grid grid-cols-3 gap-2 p-3">
            {(data.sessions || []).map((s: any) => (
              <div key={s.label} className="rounded-lg border border-line bg-panel2/60 px-2.5 py-2 text-xs">
                <div className="flex items-center gap-1.5"><span className={`h-2 w-2 rounded-full ${s.open ? 'bg-up' : 'bg-flat/60'}`} />{s.label}</div>
                <div className="num text-2xs text-faint">{s.local_time} local · {s.hours}</div>
              </div>
            ))}
          </div>
        </Panel>
      </div>
      {REGIONS.map(([k, label]) => data.groups[k] && (
        <Panel key={k} title={label} footer={<SourceLine source="Yahoo Finance" status="RT/delayed per row" updated={updatedAt} />}>
          <QuoteTable
            rows={data.groups[k].map((r: any) => ({ symbol: r.meta.symbol, name: r.meta.name, country: r.meta.country, sub: `${r.meta.short} · ${r.quote?.exchange || r.meta.symbol}`, quote: r.quote }))}
            cols={['name', 'price', 'change', 'pct', 'prev', 'open', 'high', 'low', 'w52', 'w52bar', 'volume', 'ccy', 'state', 'time', 'status']}
            dense
          />
        </Panel>
      ))}
    </div>
  )
}
