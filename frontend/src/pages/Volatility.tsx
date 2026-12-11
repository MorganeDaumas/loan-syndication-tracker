import { LineChart } from '../components/Charts'
import { QuoteTable } from '../components/QuoteTable'
import { VolLabSection } from '../components/VolLab'
import { PageHeader, Panel, Pct, Skeleton, SourceLine, StaleNotice, Warning } from '../components/ui'
import { usePoll } from '../hooks/usePoll'
import { fmtDate, fmtNum, fmtSigned } from '../lib/format'
import type { Quote } from '../lib/types'
import { useQuotes } from '../store/quotes'
import { useUI } from '../store/ui'

export default function Volatility() {
  const { data, error, loading, updatedAt } = usePoll<any>('/vol', 60000)
  const quotes = useQuotes((s) => s.quotes)
  const openDrawer = useUI((s) => s.openDrawer)
  if (loading && !data) return <Skeleton rows={14} />
  if (error && !data) return <Warning kind="error">{error}</Warning>
  const term = data.vix_term as { symbol: string; days: number; value: number; prev: number }[]
  const contango = term.length >= 3 ? term[term.length - 1].value > term[1].value : null
  const pc = data.put_call?.data
  const rv = data.realized?.data || {}
  const spx = rv['^GSPC'] || {}
  const vix = quotes['^VIX'] || data.quotes.find((q: Quote) => q.symbol === '^VIX')
  const v2 = data.vstoxx
  return (
    <div className="space-y-3">
      <PageHeader title="Volatility & derivatives" subtitle="Implied volatility indices (market data) vs realised volatility and derived indicators (calculated — labelled as such)" />
      <div className="grid grid-cols-2 gap-2 md:grid-cols-3 xl:grid-cols-6">
        {['^VIX', '^VVIX', '^MOVE', '^SKEW', '^OVX', '^GVZ'].map((s) => {
          const q = quotes[s] || data.quotes.find((x: Quote) => x.symbol === s)
          return (
            <button key={s} onClick={() => openDrawer(s, q?.name)} className="panel px-3 py-2 text-left hover:border-accent/50">
              <div className="truncate text-2xs text-faint">{q?.name || s}</div>
              <div className="num text-lg font-semibold">{fmtNum(q?.price, 2)}</div>
              <Pct v={q?.change_pct} className="text-2xs" />
              <span className="ml-1 rounded bg-accent/10 px-1 text-[9px] text-accent">MARKET</span>
            </button>
          )
        })}
      </div>
      <div className="grid grid-cols-12 gap-3">
        <Panel className="col-span-12 lg:col-span-6" title="VIX term structure (Cboe indices)"
          right={contango != null && <span className={`chip ${contango ? 'text-up border-up/40' : 'text-down border-down/40'}`}>{contango ? 'Contango (calm)' : 'Backwardation (stress)'}</span>}
          footer="VIX9D, VIX, VIX3M, VIX6M, VIX1Y — official Cboe implied-vol indices of different horizons (delayed 15 min)">
          <div className="px-3.5 pb-3">
            <TermChart term={term} />
          </div>
        </Panel>
        <Panel className="col-span-12 lg:col-span-6" title="Implied vs realised volatility — S&P 500"
          footer={data.realized?.method + ' · VRP proxy = ' + data.vrp?.method}>
          <div className="grid grid-cols-4 gap-2 px-3.5">
            <div><div className="text-2xs text-faint">VIX (implied)</div><div className="num text-base font-semibold">{fmtNum(vix?.price, 2)}</div><span className="text-[9px] text-accent">MARKET</span></div>
            <div><div className="text-2xs text-faint">Realised 20d</div><div className="num text-base font-semibold">{fmtNum(spx.rv20, 2)}</div><span className="text-[9px] text-warn">CALCULATED</span></div>
            <div><div className="text-2xs text-faint">Realised 60d</div><div className="num text-base font-semibold">{fmtNum(spx.rv60, 2)}</div><span className="text-[9px] text-warn">CALCULATED</span></div>
            <div><div className="text-2xs text-faint">VIX − RV20</div><div className="num text-base font-semibold">{fmtSigned(data.vrp?.value, 2)}</div><span className="text-[9px] text-warn">CALCULATED</span></div>
          </div>
          <div className="px-3 pb-3 pt-2">
            {spx.series20?.length ? <LineChart height={190} digits={1} series={[{ name: 'S&P 500 realised vol 20d (calc.)', color: 'var(--series-2)', points: spx.series20.map(([t, v]: any) => ({ t: new Date(t * 1000).toISOString().slice(0, 10), v })) }]} /> : <Skeleton rows={4} />}
          </div>
        </Panel>
      </div>
      <div className="grid grid-cols-12 gap-3">
        <Panel className="col-span-12 lg:col-span-4" title="VSTOXX (EURO STOXX 50 implied vol)" footer={<SourceLine source={v2?.source} url="https://www.stoxx.com" status={`End of day · as of ${fmtDate(v2?.date)}`} />}>
          {v2?.error && !v2?.value && <div className="p-3"><Warning kind="error">VSTOXX unavailable: {v2.error}</Warning></div>}
          {v2?.value != null && (
            <div className="px-3.5 pb-3">
              <div className="flex items-baseline gap-2"><span className="num text-2xl font-semibold">{fmtNum(v2.value, 2)}</span>{v2.prev && <Pct v={(v2.value / v2.prev - 1) * 100} />}<span className="text-[9px] text-accent">MARKET · EOD</span></div>
              <LineChart height={150} digits={1} series={[{ name: 'VSTOXX', color: 'var(--series-1)', points: v2.series.slice(-260).map(([t, v]: any) => ({ t, v })) }]} />
            </div>
          )}
        </Panel>
        <Panel className="col-span-12 lg:col-span-4" title="Cboe put/call ratios" footer={<SourceLine source="Cboe daily market statistics" url="https://www.cboe.com/us/options/market_statistics/daily/" status={`End of day · ${pc?.date ? fmtDate(pc.date) : ''}`} />}>
          <StaleNotice env={data.put_call} />
          {pc && (
            <table className="qt text-xs">
              <thead><tr><th>Ratio</th><th>Value</th><th>Reading</th></tr></thead>
              <tbody>
                {['TOTAL PUT/CALL RATIO', 'EQUITY PUT/CALL RATIO', 'INDEX PUT/CALL RATIO', 'SPX + SPXW + SPXO PUT/CALL RATIO', 'SPX + SPXW PUT/CALL RATIO', 'CBOE VOLATILITY INDEX (VIX) PUT/CALL RATIO', 'EXCHANGE TRADED PRODUCTS PUT/CALL RATIO']
                  .filter((k) => pc.ratios[k] != null).map((k) => {
                    const v = pc.ratios[k]
                    const eq = k.startsWith('EQUITY')
                    const read = eq ? (v > 0.8 ? 'Defensive' : v < 0.5 ? 'Complacent' : 'Neutral') : ''
                    return <tr key={k} className="!cursor-default"><td className="capitalize">{k.replace(' PUT/CALL RATIO', '').toLowerCase()}</td><td className="num font-medium">{fmtNum(v, 2)}</td><td className="text-2xs text-mute">{read}</td></tr>
                  })}
              </tbody>
            </table>
          )}
        </Panel>
        <Panel className="col-span-12 lg:col-span-4" title="Skew & tail indicators">
          <div className="space-y-2 px-3.5 pb-3 text-xs">
            {(() => {
              const sk = quotes['^SKEW'] || data.quotes.find((q: Quote) => q.symbol === '^SKEW')
              const vv = quotes['^VVIX'] || data.quotes.find((q: Quote) => q.symbol === '^VVIX')
              return (
                <>
                  <div className="flex justify-between"><span className="text-mute">Cboe SKEW (tail-risk pricing)</span><span className="num font-medium">{fmtNum(sk?.price, 2)}</span></div>
                  <div className="text-2xs text-faint">100 = normal distribution; &gt;140 = elevated demand for OTM puts.</div>
                  <div className="flex justify-between"><span className="text-mute">VVIX / VIX ratio</span><span className="num font-medium">{vv?.price && vix?.price ? fmtNum(vv.price / vix.price, 2) : '—'}</span></div>
                  <div className="text-2xs text-faint">Calculated. High ratio = convexity of vol is expensive relative to vol itself.</div>
                  <div className="flex justify-between"><span className="text-mute">VIX3M / VIX (term ratio)</span><span className="num font-medium">{term.find((t) => t.days === 91) && vix?.price ? fmtNum(term.find((t) => t.days === 91)!.value / vix.price, 3) : '—'}</span></div>
                  <div className="text-2xs text-faint">Calculated. &lt;1 = inverted curve (near-term stress).</div>
                  <div className="flex justify-between"><span className="text-mute">MOVE (rates vol)</span><span className="num font-medium">{fmtNum((quotes['^MOVE'] || data.quotes.find((q: Quote) => q.symbol === '^MOVE'))?.price, 2)}</span></div>
                </>
              )
            })()}
          </div>
        </Panel>
      </div>
      <VolLabSection />
      <Panel title="All volatility indices" footer={<SourceLine source="Yahoo Finance (Cboe / ICE indices)" status="Delayed 15 min" updated={updatedAt} />}>
        <QuoteTable rows={data.quotes.map((q: Quote) => ({ symbol: q.symbol, name: q.name, sub: q.symbol }))} cols={['name', 'price', 'change', 'pct', 'range', 'prev', 'w52', 'w52bar', 'time', 'status']} dense />
      </Panel>
    </div>
  )
}

function TermChart({ term }: { term: { symbol: string; days: number; value: number; prev: number }[] }) {
  if (!term.length) return <Skeleton rows={5} />
  const W = 600
  const H = 200
  const pad = { l: 36, r: 12, t: 14, b: 26 }
  const vals = term.flatMap((t) => [t.value, t.prev].filter(Boolean))
  const min = Math.min(...vals) * 0.95
  const max = Math.max(...vals) * 1.05
  const x = (i: number) => pad.l + (i / (term.length - 1)) * (W - pad.l - pad.r)
  const y = (v: number) => pad.t + (1 - (v - min) / (max - min)) * (H - pad.t - pad.b)
  const lab = ['9D', '30D', '3M', '6M', '1Y']
  return (
    <svg viewBox={`0 0 ${W} ${H}`} className="w-full" style={{ height: 210 }}>
      {[0, 0.5, 1].map((f) => {
        const v = min + (max - min) * f
        return <g key={f}><line x1={pad.l} x2={W - pad.r} y1={y(v)} y2={y(v)} stroke="rgb(var(--line))" /><text x={pad.l - 5} y={y(v) + 3} fontSize={10} textAnchor="end" fill="rgb(var(--faint))">{v.toFixed(1)}</text></g>
      })}
      <path d={term.map((t, i) => `${i ? 'L' : 'M'}${x(i)},${y(t.prev)}`).join('')} fill="none" stroke="rgb(var(--faint))" strokeDasharray="4 3" strokeWidth={1.5} />
      <path d={term.map((t, i) => `${i ? 'L' : 'M'}${x(i)},${y(t.value)}`).join('')} fill="none" stroke="var(--series-1)" strokeWidth={2.5} />
      {term.map((t, i) => (
        <g key={t.symbol}>
          <circle cx={x(i)} cy={y(t.value)} r={4} fill="var(--series-1)" stroke="rgb(var(--panel))" strokeWidth={2} />
          <text x={x(i)} y={y(t.value) - 8} fontSize={10.5} textAnchor="middle" fill="rgb(var(--ink))">{t.value.toFixed(2)}</text>
          <text x={x(i)} y={H - 8} fontSize={10} textAnchor="middle" fill="rgb(var(--faint))">{lab[i] || t.days + 'd'}</text>
        </g>
      ))}
      <g fontSize={10} fill="rgb(var(--mute))"><line x1={W - 170} x2={W - 155} y1={12} y2={12} stroke="var(--series-1)" strokeWidth={2.5} /><text x={W - 150} y={15}>Latest</text><line x1={W - 100} x2={W - 85} y1={12} y2={12} stroke="rgb(var(--faint))" strokeDasharray="4 3" /><text x={W - 80} y={15}>Prev close</text></g>
    </svg>
  )
}
