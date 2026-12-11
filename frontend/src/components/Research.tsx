import { useEffect, useState } from 'react'
import { api } from '../lib/api'
import { fmtBig, fmtNum, fmtPct } from '../lib/format'
import { useUI } from '../store/ui'
import { LineChart } from './Charts'
import { loadEvents, type HistEvent } from './PriceChart'
import { Skeleton, Warning } from './ui'

interface VRow { label: string; value: number | string | null; unit: string; note: string; kind: string; source: string }
interface VSection { title: string; rows: VRow[]; curve?: { contract: string; month: string; price: number }[] }
interface Valuation { asset_class: string; sections: VSection[]; charts: { name: string; points: [string, number][]; events?: boolean }[]; notes: string[] }

export function useFetch<T>(path: string | null) {
  const [data, setData] = useState<T | null>(null)
  const [err, setErr] = useState<string | null>(null)
  useEffect(() => {
    if (!path) return
    let alive = true
    setData(null)
    setErr(null)
    const load = () => api<T>(path).then((d) => { if (alive) { setData(d); setErr(null) } }).catch((e) => alive && setErr(e.message))
    load()
    const id = setInterval(() => document.visibilityState === 'visible' && load(), 20000)
    return () => { alive = false; clearInterval(id) }
  }, [path])
  return { data, err }
}

const KIND: Record<string, string> = { market: 'text-accent border-accent/40', calc: 'text-warn border-warn/40', official: 'text-up border-up/40' }

function fmtVal(r: VRow) {
  if (r.value == null || r.value === '') return '—'
  if (typeof r.value === 'string') return r.value
  if (r.unit === 'USD') return '$' + fmtBig(r.value)
  const d = Math.abs(r.value) >= 1000 ? 0 : Math.abs(r.value) >= 10 ? 2 : 3
  return `${fmtNum(r.value, d)}${r.unit === '%' ? '%' : r.unit === 'x' ? '×' : r.unit ? ' ' + r.unit : ''}`
}

export function SectionTable({ s }: { s: VSection }) {
  return (
    <div className="rounded-xl border border-line bg-panel2/40">
      <div className="border-b border-line px-3 py-2 text-2xs font-semibold uppercase tracking-wider text-mute">{s.title}</div>
      <table className="qt text-xs">
        <tbody>
          {s.rows.map((r) => (
            <tr key={r.label} className="!cursor-default">
              <td className="!text-left w-[42%]">{r.label}</td>
              <td className="num font-semibold">{fmtVal(r)}</td>
              <td className="!text-left text-2xs text-faint">{r.note}{r.source ? ` · ${r.source}` : ''}</td>
              <td className="w-16"><span className={`rounded border px-1 text-[9px] uppercase ${KIND[r.kind] || 'text-mute border-line'}`}>{r.kind}</span></td>
            </tr>
          ))}
        </tbody>
      </table>
      {s.curve && s.curve.length > 1 && (
        <div className="px-3 pb-3">
          <LineChart series={[{ name: 'Futures curve', color: '#338ced', points: s.curve.map((c, i) => ({ t: String(i).padStart(2, '0'), v: c.price })) }]} height={150} />
          <div className="mt-1 flex flex-wrap gap-x-3 text-[10px] text-faint">{s.curve.map((c) => <span key={c.contract}>{c.month}: {fmtNum(c.price, 2)}</span>)}</div>
        </div>
      )}
    </div>
  )
}

function eventsIn(points: [string, number][], events: HistEvent[]) {
  if (!points.length) return []
  const first = points[0][0]
  return events.filter((e) => e.start >= first)
}

export function ValuationTab({ symbol }: { symbol: string }) {
  const { data, err } = useFetch<Valuation>(`/valuation?symbol=${encodeURIComponent(symbol)}`)
  const [events, setEvents] = useState<HistEvent[]>([])
  useEffect(() => { loadEvents().then(setEvents) }, [])
  if (err) return <Warning kind="error">Valuation unavailable: {err}</Warning>
  if (!data) return <Skeleton rows={8} />
  return (
    <div className="space-y-3">
      <div className="text-2xs text-faint">Asset class detected: <b className="text-ink">{data.asset_class}</b> · metrics adapted to the asset class ·
        <span className="ml-1 rounded border border-accent/40 px-1 text-accent">MARKET</span> provider data ·
        <span className="ml-1 rounded border border-up/40 px-1 text-up">OFFICIAL</span> official statistics ·
        <span className="ml-1 rounded border border-warn/40 px-1 text-warn">CALC</span> computed from provider data</div>
      {data.sections.map((s) => <SectionTable key={s.title} s={s} />)}
      {data.charts.map((c) => {
        const ev = c.events ? eventsIn(c.points, events) : []
        return (
          <div key={c.name} className="rounded-xl border border-line p-3">
            <div className="mb-1 text-2xs font-semibold uppercase tracking-wider text-mute">{c.name}</div>
            <LineChart series={[{ name: c.name, color: '#338ced', points: c.points.map(([t, v]) => ({ t, v })) }]} height={190} />
            <div className="mt-1 text-[10px] text-faint">First observation: {c.points[0]?.[0] || '—'} · {c.points.length} points</div>
            {ev.length > 0 && <div className="mt-1 flex flex-wrap gap-x-3 text-[10px] text-mute">{ev.map((e) => <span key={e.start} title={e.desc}><span className="text-warn">▼</span> {e.start.slice(0, 7)} {e.label}</span>)}</div>}
          </div>
        )
      })}
      {data.notes.map((n, i) => <div key={i} className="text-2xs text-faint">ⓘ {n}</div>)}
    </div>
  )
}

export function FundamentalsTab({ symbol, q }: { symbol: string; q: any }) {
  const { data, err } = useFetch<Valuation>(`/valuation?symbol=${encodeURIComponent(symbol)}`)
  if (err) return <Warning kind="error">{err}</Warning>
  if (!data) return <Skeleton rows={6} />
  if (data.asset_class !== 'equity') {
    return <Warning kind="info">Company fundamentals apply to individual equities. For this {data.asset_class}, the relevant drivers are in the VALUATION and HISTORY tabs.</Warning>
  }
  const rows: VRow[] = [
    { label: 'Market capitalisation', value: q?.market_cap ?? null, unit: q?.currency || '', note: q?.market_cap_usd ? `≈ $${fmtBig(q.market_cap_usd)}` : '', kind: 'market', source: 'Yahoo Finance' },
    { label: 'EPS (trailing 12m)', value: q?.eps ?? null, unit: q?.currency || '', note: '', kind: 'market', source: 'Yahoo Finance' },
    { label: 'Shares / float', value: null, unit: '', note: 'see company filings', kind: 'market', source: '' },
  ].filter((r) => r.value != null || r.label !== 'Shares / float')
  return (
    <div className="space-y-3">
      <SectionTable s={{ title: 'Company data', rows: rows.map((r) => ({ ...r, value: typeof r.value === 'number' && r.label.startsWith('Market') ? fmtBig(r.value) : r.value })) }} />
      {data.sections.filter((s) => s.title !== 'Historical price positioning').map((s) => <SectionTable key={s.title} s={s} />)}
      <div className="text-2xs text-faint">Fundamentals from Yahoo Finance (company filings aggregated by the provider). Figures refer to the latest reported period.</div>
    </div>
  )
}

interface Tech {
  last: number; date: string; sma: Record<string, number | null>; ema20: number; rsi14: number | null; macd: number; macd_signal: number
  bollinger: { upper: number; middle: number; lower: number }; atr14: number; hv20: number | null; hv60: number | null
  high_52w: number; low_52w: number; high_1m: number; low_1m: number; supports: number[]; resistances: number[]
  signals: { name: string; value: string; vote: number }[]; score: number; trend: string; method: string
}

export function TechnicalsTab({ symbol, digits }: { symbol: string; digits: number }) {
  const { data, err } = useFetch<Tech>(`/technicals?symbol=${encodeURIComponent(symbol)}`)
  if (err) return <Warning kind="error">Technical analysis unavailable: {err}</Warning>
  if (!data) return <Skeleton rows={8} />
  const f = (v: number | null | undefined) => fmtNum(v, digits)
  const dist = (v: number | null | undefined) => (v ? fmtPct((data.last / v - 1) * 100) : '—')
  const col = data.score >= 2 ? 'text-up' : data.score <= -2 ? 'text-down' : 'text-flat'
  return (
    <div className="space-y-3">
      <div className="grid grid-cols-2 gap-2 md:grid-cols-4">
        <div className="rounded-xl border border-line p-3"><div className="text-2xs text-faint">Trend</div><div className={`text-lg font-semibold ${col}`}>{data.trend}</div><div className="text-2xs text-faint">score {data.score > 0 ? '+' : ''}{data.score}</div></div>
        <div className="rounded-xl border border-line p-3"><div className="text-2xs text-faint">RSI 14</div><div className="text-lg font-semibold">{fmtNum(data.rsi14, 1)}</div><div className="text-2xs text-faint">{(data.rsi14 ?? 50) > 70 ? 'overbought' : (data.rsi14 ?? 50) < 30 ? 'oversold' : 'neutral'}</div></div>
        <div className="rounded-xl border border-line p-3"><div className="text-2xs text-faint">MACD / signal</div><div className="text-lg font-semibold">{fmtNum(data.macd, digits)}</div><div className="text-2xs text-faint">signal {fmtNum(data.macd_signal, digits)}</div></div>
        <div className="rounded-xl border border-line p-3"><div className="text-2xs text-faint">Historical vol 20d / 60d</div><div className="text-lg font-semibold">{fmtNum(data.hv20, 1)}%</div><div className="text-2xs text-faint">60d {fmtNum(data.hv60, 1)}% · ATR {f(data.atr14)}</div></div>
      </div>
      <div className="grid gap-3 md:grid-cols-2">
        <div className="rounded-xl border border-line">
          <div className="border-b border-line px-3 py-2 text-2xs font-semibold uppercase tracking-wider text-mute">Key levels</div>
          <table className="qt text-xs"><tbody>
            {[...data.resistances].reverse().map((r, i) => <tr key={'r' + i} className="!cursor-default"><td className="!text-left text-down">Resistance R{data.resistances.length - i}</td><td className="num">{f(r)}</td><td className="num text-faint">{dist(r)}</td></tr>)}
            <tr className="!cursor-default bg-accent/5"><td className="!text-left font-semibold">Last ({data.date})</td><td className="num font-semibold">{f(data.last)}</td><td /></tr>
            {data.supports.map((s, i) => <tr key={'s' + i} className="!cursor-default"><td className="!text-left text-up">Support S{i + 1}</td><td className="num">{f(s)}</td><td className="num text-faint">{dist(s)}</td></tr>)}
            <tr className="!cursor-default"><td className="!text-left">52-week high / low</td><td className="num">{f(data.high_52w)} / {f(data.low_52w)}</td><td /></tr>
            <tr className="!cursor-default"><td className="!text-left">1-month high / low</td><td className="num">{f(data.high_1m)} / {f(data.low_1m)}</td><td /></tr>
          </tbody></table>
        </div>
        <div className="rounded-xl border border-line">
          <div className="border-b border-line px-3 py-2 text-2xs font-semibold uppercase tracking-wider text-mute">Moving averages & bands</div>
          <table className="qt text-xs"><tbody>
            {(['20', '50', '100', '200'] as const).map((n) => <tr key={n} className="!cursor-default"><td className="!text-left">SMA {n}</td><td className="num">{f(data.sma[n])}</td><td className="num text-faint">price {dist(data.sma[n])}</td></tr>)}
            <tr className="!cursor-default"><td className="!text-left">EMA 20</td><td className="num">{f(data.ema20)}</td><td className="num text-faint">{dist(data.ema20)}</td></tr>
            <tr className="!cursor-default"><td className="!text-left">Bollinger upper / lower</td><td className="num">{f(data.bollinger.upper)} / {f(data.bollinger.lower)}</td><td /></tr>
          </tbody></table>
        </div>
      </div>
      <div className="rounded-xl border border-line p-3">
        <div className="mb-1 text-2xs font-semibold uppercase tracking-wider text-mute">Signals</div>
        {data.signals.map((s) => <div key={s.name} className="flex justify-between text-xs"><span className="text-mute">{s.name}</span><span className={s.vote > 0 ? 'text-up' : s.vote < 0 ? 'text-down' : 'text-flat'}>{s.value}</span></div>)}
      </div>
      <div className="text-2xs text-faint">{data.method} Technical levels are computed, not forecasts.</div>
    </div>
  )
}

export function RelatedTab({ symbol }: { symbol: string }) {
  const { data, err } = useFetch<any>(`/related?symbol=${encodeURIComponent(symbol)}`)
  const open = useUI((s) => s.openDrawer)
  if (err) return <Warning kind="error">{err}</Warning>
  if (!data) return <Skeleton rows={8} />
  return (
    <div className="space-y-2">
      <table className="qt text-xs">
        <thead><tr><th className="!text-left">Instrument</th><th>Last</th><th>Chg %</th><th>1y correlation</th><th>Data</th></tr></thead>
        <tbody>
          {data.related.map((q: any) => (
            <tr key={q.symbol} onClick={() => open(q.symbol, q.name)}>
              <td className="!text-left"><div className="font-medium">{q.name}</div><div className="text-2xs text-faint">{q.symbol}</div></td>
              <td className="num">{fmtNum(q.price, (q.price ?? 0) < 20 ? 4 : 2)}</td>
              <td className={`num ${(q.change_pct ?? 0) > 0 ? 'text-up' : (q.change_pct ?? 0) < 0 ? 'text-down' : 'text-flat'}`}>{fmtPct(q.change_pct)}</td>
              <td className="num">{q.corr_1y != null ? fmtNum(q.corr_1y, 2) : '—'}</td>
              <td className="text-2xs text-faint">{q.status?.label || ''}</td>
            </tr>
          ))}
        </tbody>
      </table>
      <div className="text-2xs text-faint">{data.note} Click a row to open it.</div>
    </div>
  )
}
