import { useState } from 'react'
import { BarList, heatColor } from '../components/Charts'
import { FxStrengthSection } from '../components/FxStrength'
import { PriceChart } from '../components/PriceChart'
import { QuoteTable } from '../components/QuoteTable'
import { Change, LivePrice, PageHeader, Panel, Seg, Skeleton, SourceLine, Warning } from '../components/ui'
import { usePoll } from '../hooks/usePoll'
import { CCY_FLAG, fmtSigned } from '../lib/format'
import type { Quote } from '../lib/types'
import { useQuotes } from '../store/quotes'
import { useUI } from '../store/ui'

const rowsOf = (list: Quote[]) => list.map((q) => ({
  symbol: q.symbol, name: q.name, sub: '', quote: q,
}))
const COLS = ['name', 'price', 'change', 'pips', 'pct', 'bidask', 'range', 'prev', 'w52', 'w52bar', 'time', 'status'] as const

export default function FX() {
  const { data, error, loading, updatedAt } = usePoll<any>('/fx', 20000)
  const [period, setPeriod] = useState<'1d' | '1w' | '1m' | '3m' | 'ytd'>('1d')
  const strength = usePoll<any>(`/fx/strength?period=${period}`, period === '1d' ? 20000 : 600000)
  const [sel, setSel] = useState('EURUSD=X')
  const quotes = useQuotes((s) => s.quotes)
  const openDrawer = useUI((s) => s.openDrawer)
  if (loading && !data) return <Skeleton rows={14} />
  if (error && !data) return <Warning kind="error">{error}</Warning>
  const st = strength.data || data.strength
  const scale = period === '1d' ? 1 : period === '1w' ? 2 : 4
  const nameRender = (r: any, q: Quote | null) => {
    const pair = (q?.pair || r.symbol.replace('=X', '')) as string
    return (
      <div className="flex items-center gap-2">
        <span className="text-sm leading-none">{CCY_FLAG[pair.slice(0, 3)]}{CCY_FLAG[pair.slice(3, 6)]}</span>
        <span className="font-medium">{pair.slice(0, 3)}/{pair.slice(3, 6)}</span>
      </div>
    )
  }
  const sq = quotes[sel]
  return (
    <div className="space-y-3">
      <PageHeader title="Foreign exchange" subtitle="Majors, crosses and EM currencies · pips, ranges and a calculated G8 currency-strength monitor"
        right={data.dxy && (
          <button onClick={() => openDrawer('DX-Y.NYB', 'US Dollar Index')} className="panel px-3 py-1.5 text-left">
            <div className="text-2xs text-faint">US Dollar Index (DXY)</div>
            <div className="flex items-baseline gap-2"><span className="text-base font-semibold"><LivePrice symbol="DX-Y.NYB" fallback={data.dxy} /></span><Change pct={(quotes['DX-Y.NYB'] || data.dxy).change_pct} className="text-xs" /></div>
          </button>
        )} />
      <div className="grid grid-cols-12 gap-3">
        <Panel className="col-span-12 xl:col-span-7" title="Currency strength matrix"
          right={<Seg value={period} options={[{ v: '1d', l: '1D' }, { v: '1w', l: '1W' }, { v: '1m', l: '1M' }, { v: '3m', l: '3M' }, { v: 'ytd', l: 'YTD' }]} onChange={setPeriod} />}
          footer={st?.method + ' Row currency vs column currency, % change. Calculated indicator.'}>
          {st ? (
            <div className="overflow-x-auto px-3 pb-3">
              <table className="w-full border-separate border-spacing-1 text-center text-xs">
                <thead>
                  <tr>
                    <th className="text-2xs text-faint">vs →</th>
                    {st.currencies.map((c: string) => <th key={c} className="text-2xs font-semibold text-mute">{CCY_FLAG[c]} {c}</th>)}
                    <th className="text-2xs font-semibold text-mute">Score</th>
                  </tr>
                </thead>
                <tbody>
                  {[...st.currencies].sort((a: string, b: string) => (st.scores[b] ?? -99) - (st.scores[a] ?? -99)).map((a: string) => (
                    <tr key={a}>
                      <td className="text-left text-2xs font-semibold">{CCY_FLAG[a]} {a}</td>
                      {st.currencies.map((b: string) => {
                        const v = st.matrix[a][b]
                        return a === b ? <td key={b} className="rounded bg-line/30" /> : (
                          <td key={b} className="num rounded py-1.5 text-[11px]" style={{ background: heatColor(v, scale) }} title={`${a} vs ${b}: ${v?.toFixed(3)}%`}>{v != null ? fmtSigned(v, 2) : '—'}</td>
                        )
                      })}
                      <td className="num rounded py-1.5 font-semibold" style={{ background: heatColor(st.scores[a], scale * 0.6) }}>{fmtSigned(st.scores[a], 2)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          ) : <Skeleton rows={8} />}
          {strength.error && <div className="px-3 pb-2"><Warning>{strength.error}</Warning></div>}
        </Panel>
        <Panel className="col-span-12 xl:col-span-5" title="Strength ranking">
          <div className="px-3 pb-3">
            <BarList items={(st?.ranking || []).map((c: string) => ({ key: c, label: <span>{CCY_FLAG[c]} {c}</span>, value: st.scores[c] }))} />
          </div>
          <div className="border-t border-line px-3.5 pt-2.5">
            <div className="mb-2 flex items-baseline justify-between">
              <select className="input !w-auto" value={sel} onChange={(e) => setSel(e.target.value)}>
                {[...data.majors, ...data.crosses, ...data.em].map((q: Quote) => <option key={q.symbol} value={q.symbol}>{q.name}</option>)}
              </select>
              {sq && <span className="text-sm"><LivePrice symbol={sel} className="font-semibold" /> <Change pct={sq.change_pct} className="text-xs" /></span>}
            </div>
            <PriceChart key={sel} symbol={sel} height={230} defaultRange="1mo" compact quoteRef={sq} />
          </div>
        </Panel>
      </div>
      <FxStrengthSection />
      <Panel title="Major pairs" footer={<SourceLine source="Yahoo Finance" status="Real-time indicative (FX is OTC; no consolidated tape). Pips: 0.0001, 0.01 for JPY/HUF/KRW/INR quotes" updated={updatedAt} />}>
        <QuoteTable rows={rowsOf(data.majors)} cols={[...COLS]} renderName={nameRender} />
      </Panel>
      <div className="grid grid-cols-12 gap-3">
        <Panel className="col-span-12 2xl:col-span-6" title="Crosses">
          <QuoteTable rows={rowsOf(data.crosses)} cols={['name', 'price', 'pips', 'pct', 'range', 'w52bar', 'time']} renderName={nameRender} dense />
        </Panel>
        <Panel className="col-span-12 2xl:col-span-6" title="Emerging-market currencies" footer="USD/CNY is onshore (PBoC-managed band); USD/CNH is offshore">
          <QuoteTable rows={rowsOf(data.em)} cols={['name', 'price', 'pips', 'pct', 'range', 'w52bar', 'time']} renderName={nameRender} dense />
        </Panel>
      </div>
    </div>
  )
}
