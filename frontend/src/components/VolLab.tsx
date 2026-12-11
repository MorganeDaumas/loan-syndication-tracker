import { useState } from 'react'
import { usePoll } from '../hooks/usePoll'
import { fmtDate, fmtNum, fmtPct, fmtSigned } from '../lib/format'
import { useUI } from '../store/ui'
import { Panel, Seg, Skeleton, Spark, Warning } from './ui'
import { TSChart, since } from './Viz'

const R = [{ v: '0.25', l: '3M' }, { v: '0.5', l: '6M' }, { v: '1', l: '1Y' }, { v: '2', l: '2Y' }, { v: '5', l: '5Y' }]

export function LineStatsTable({ rows, inverted = false }: { rows: any[]; inverted?: boolean }) {
  const openDrawer = useUI((s) => s.openDrawer)
  const c = (v: number | null | undefined) => {
    if (v == null) return 'text-flat'
    const good = inverted ? v < 0 : v > 0
    return good ? 'text-up' : 'text-down'
  }
  return (
    <div className="overflow-x-auto">
      <table className="qt text-xs">
        <thead><tr><th>Name</th><th>Ticker</th><th>Last</th><th>1D</th><th>1W</th><th>1M</th><th>3M</th><th>YTD</th><th>1Y</th><th>σ 1D</th><th>Vol 1M</th><th>RSI</th><th>Z 50d</th><th>52w range</th><th>Trend</th><th>1M</th></tr></thead>
        <tbody>{rows.filter((r) => !r.error).map((r) => (
          <tr key={r.symbol} onClick={() => !r.symbol.startsWith('BAML') && openDrawer(r.symbol, r.name)}>
            <td className="font-medium">{r.name}</td><td className="text-2xs text-faint">{r.symbol}</td><td className="num font-medium">{fmtNum(r.last, 2)}</td>
            {['r1d', 'r1w', 'r1m', 'r3m', 'ytd', 'r1y'].map((k) => <td key={k} className={`num ${c(r[k])}`}>{fmtPct(r[k])}</td>)}
            <td className={`num ${Math.abs(r.sigma_1d || 0) >= 2 ? 'font-semibold text-warn' : ''}`}>{fmtSigned(r.sigma_1d, 1)}</td>
            <td className="num">{fmtNum(r.vol_1m, 1)}%</td><td className="num">{fmtNum(r.rsi14, 0)}</td><td className="num">{fmtSigned(r.z50, 1)}</td>
            <td><div className="flex items-center gap-1.5"><div className="h-1.5 w-16 rounded-full bg-line"><div className="h-1.5 rounded-full bg-warn" style={{ width: `${r.range_pos ?? 0}%` }} /></div><span className="num text-2xs">{fmtNum(r.range_pos, 0)}%</span></div></td>
            <td className={`text-2xs ${r.trend === 'Uptrend' ? 'text-up' : r.trend === 'Downtrend' ? 'text-down' : 'text-mute'}`}>{r.trend || '—'}</td>
            <td><Spark data={r.spark || []} width={60} height={18} /></td>
          </tr>
        ))}</tbody>
      </table>
    </div>
  )
}

export function VolLabSection() {
  const { data, error } = usePoll<any>('/vol/history', 1800000)
  const [r, setR] = useState('1')
  const d = data?.data
  if (!d) return data?.error ? <Warning kind="error">{data.error}</Warning> : error ? <Warning kind="error">{error}</Warning> : <Skeleton rows={6} />
  const y = Number(r)
  const S = d.series
  return (
    <div className="space-y-3">
      <div className="flex items-center justify-between">
        <div className="text-2xs text-faint">Credit & volatility history · inverted colours: a fall in vol or spreads is shown in green (favourable to risk).</div>
        <Seg value={r} options={R} onChange={setR} />
      </div>
      <div className="grid grid-cols-12 gap-3">
        <Panel className="col-span-12 xl:col-span-6" title="Implied vol (VIX) vs 21-day realised vol of the S&P 500"
          footer="VIX: Cboe 30-day implied vol (Yahoo). Realised: annualised st. dev. of the last 21 daily S&P 500 log returns (calculated). Gap = variance risk premium.">
          <div className="px-3 pb-3"><TSChart height={240} unit="%" digits={1} yLabel="vol (%)" series={[
            { name: 'VIX', color: 'var(--series-4)', points: since(S.vix || [], y) },
            { name: 'Realised vol 21d', color: 'var(--series-1)', points: since(S.rv21 || [], y) }]} /></div>
        </Panel>
        <Panel className="col-span-12 xl:col-span-6" title="OAS credit spreads (bp) · ICE BofA via FRED" footer="Option-adjusted spreads over Treasuries/Bunds, daily with a one-day lag.">
          <div className="px-3 pb-3"><TSChart height={240} unit=" bp" digits={0} yLabel="bp" series={Object.values(d.oas || {}).map((o: any, i) => ({
            name: o.name, color: ['var(--series-1)', 'var(--series-3)', 'var(--series-4)'][i % 3], points: since(o.points, y) }))} /></div>
        </Panel>
        <Panel className="col-span-12 xl:col-span-6" title="VIX / VIX3M term structure (> 0 = stress)" footer="Ratio − 1. Above zero the curve is inverted (backwardation): near-term fear exceeds 3-month expectations, typical of stress episodes.">
          <div className="px-3 pb-3"><TSChart height={200} digits={2} hlines={[{ y: 0, color: 'rgb(var(--down))' }]} hzones={[{ from: 0, to: 10, color: 'rgb(var(--down) / .08)' }]} yLabel="VIX/VIX3M − 1"
            series={[{ name: 'VIX/VIX3M − 1', color: 'var(--series-4)', points: since(S.vix_vix3m || [], y) }]} /></div>
        </Panel>
        <Panel className="col-span-12 xl:col-span-6" title="Volatility of other asset classes (MOVE, OVX, GVZ)" footer="MOVE: ICE BofA Treasury option vol · OVX: crude-oil implied vol · GVZ: gold implied vol (Cboe).">
          <div className="px-3 pb-3"><TSChart height={200} digits={1} series={[
            { name: 'GVZ (gold vol)', color: 'var(--series-4)', points: since(S['^GVZ'] || [], y) },
            { name: 'MOVE (rates vol)', color: 'var(--series-1)', points: since(S['^MOVE'] || [], y) },
            { name: 'OVX (oil vol)', color: 'var(--series-3)', points: since(S['^OVX'] || [], y) }]} /></div>
        </Panel>
      </div>
      <Panel title="Credit & vol lines" footer={`Returns over each horizon; σ 1D = today's move in standard deviations of the last year; Z 50d = distance to the 50-day mean in st. devs; RSI 14 (Wilder). Updated ${fmtDate(new Date(d.ts * 1000).toISOString().slice(0, 10))}.`}>
        <LineStatsTable rows={d.lines || []} inverted />
      </Panel>
    </div>
  )
}
