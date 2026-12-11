import { useState } from 'react'
import { BarList, LineChart } from '../components/Charts'
import { QuoteTable } from '../components/QuoteTable'
import { PageHeader, Panel, Pct, Skeleton, SourceLine, StaleNotice, Warning } from '../components/ui'
import { usePoll } from '../hooks/usePoll'
import { fmtDate, fmtNum, fmtPrice } from '../lib/format'
import type { Quote } from '../lib/types'
import { useQuotes } from '../store/quotes'
import { useUI } from '../store/ui'
import { Compare } from './Compare'

const GROUPS = ['Energy', 'Precious Metals', 'Industrial Metals', 'Agriculture']

export default function Commodities() {
  const { data, error, loading, updatedAt } = usePoll<any>('/commodities', 30000)
  const quotes = useQuotes((s) => s.quotes)
  const openDrawer = useUI((s) => s.openDrawer)
  const [pair, setPair] = useState<string[]>(['BZ=F', 'CL=F'])
  if (loading && !data) return <Skeleton rows={14} />
  if (error && !data) return <Warning kind="error">{error}</Warning>
  const fut: Quote[] = data.futures
  return (
    <div className="space-y-3">
      <PageHeader title="Commodities" subtitle="Front-month futures (energy, metals, agriculture) with units and currencies · monthly LME benchmarks where no free daily feed exists" />
      <div className="grid grid-cols-12 gap-3">
        <Panel className="col-span-12 lg:col-span-4" title="Today's performance">
          <div className="px-3 pb-3">
            <BarList onClick={openDrawer} items={[...fut].sort((a, b) => ((quotes[b.symbol] || b).change_pct ?? -99) - ((quotes[a.symbol] || a).change_pct ?? -99)).map((q) => ({ key: q.symbol, label: q.name, value: (quotes[q.symbol] || q).change_pct }))} />
          </div>
        </Panel>
        <Panel className="col-span-12 lg:col-span-8" title="Comparison chart (normalised to 100)"
          right={<div className="flex gap-1">{[['BZ=F', 'CL=F', 'Brent vs WTI'], ['GC=F', 'SI=F', 'Gold vs Silver'], ['NG=F', 'TTF=F', 'HH vs TTF'], ['HG=F', 'ALI=F', 'Copper vs Alu'], ['ZW=F', 'ZC=F', 'Wheat vs Corn']].map(([a, b, l]) => (
            <button key={l} onClick={() => setPair([a, b])} className={`rounded-md border px-1.5 py-0.5 text-2xs ${pair[0] === a && pair[1] === b ? 'border-accent text-accent' : 'border-line text-mute'}`}>{l}</button>
          ))}</div>}>
          <div className="px-3.5 pb-3"><Compare symbols={pair} embedded height={300} /></div>
        </Panel>
      </div>
      {GROUPS.map((g) => (
        <Panel key={g} title={g} footer={<SourceLine source="Yahoo Finance (CME/NYMEX/COMEX/ICE futures)" status="Delayed ~10 min (exchange rules)" updated={updatedAt} />}>
          <QuoteTable rows={fut.filter((q) => q.group === g).map((q) => ({ symbol: q.symbol, name: q.name, sub: q.note }))}
            cols={['name', 'price', 'unit', 'ccy', 'change', 'pct', 'range', 'prev', 'w52', 'w52bar', 'volume', 'time', 'status']} dense />
          {g === 'Industrial Metals' && (
            <div className="border-t border-line/70 p-3">
              <div className="mb-1.5 text-2xs font-semibold uppercase tracking-wider text-faint">LME-based monthly benchmarks (no free daily feed)</div>
              <StaleNotice env={data.monthly} />
              <div className="grid grid-cols-1 gap-3 md:grid-cols-2">
                {(data.monthly?.data || []).map((m: any) => (
                  <div key={m.id} className="rounded-lg border border-line bg-panel2/50 p-2.5">
                    <div className="flex items-baseline justify-between">
                      <div><div className="text-xs font-medium">{m.name}</div><div className="text-2xs text-faint">{m.note}</div></div>
                      <div className="text-right"><div className="num font-semibold">{fmtNum(m.value, 0)} <span className="text-2xs text-faint">{m.unit}</span></div>
                        <div className="text-2xs">{m.prev ? <Pct v={(m.value / m.prev - 1) * 100} /> : null} <span className="text-faint">m/m · {fmtDate(m.date, 'month')}</span></div></div>
                    </div>
                    <LineChart height={80} digits={0} series={[{ name: m.name, color: 'var(--series-1)', points: m.series.slice(-60).map(([t, v]: any) => ({ t, v })), width: 1.5 }]} />
                  </div>
                ))}
              </div>
              <div className="mt-2.5">
                <Warning kind="info">
                  <b>Lithium:</b> {data.lithium?.note}{' '}
                  {data.lithium?.proxy && <>LIT ETF: <button className="underline" onClick={() => openDrawer('LIT', 'Global X Lithium & Battery Tech ETF')}>{fmtPrice(data.lithium.proxy)} USD</button> (<Pct v={data.lithium.proxy.change_pct} />) — equity proxy, not a lithium price.</>}
                </Warning>
              </div>
            </div>
          )}
        </Panel>
      ))}
    </div>
  )
}
