import { ColorType, CrosshairMode, LineSeries, createChart, type Time } from 'lightweight-charts'
import { Plus, X } from 'lucide-react'
import { useEffect, useMemo, useRef, useState } from 'react'
import { PageHeader, Panel, Seg, Warning } from '../components/ui'
import { api } from '../lib/api'
import { cssVar, fmtNum, fmtPct, fmtSigned, rgbVar } from '../lib/format'
import { useUI } from '../store/ui'

const RANGES = [{ v: '1mo', l: '1M' }, { v: '3mo', l: '3M' }, { v: '6mo', l: '6M' }, { v: 'ytd', l: 'YTD' }, { v: '1y', l: '1Y' }, { v: '2y', l: '2Y' }, { v: '5y', l: '5Y' }, { v: 'max', l: 'MAX' }]
const PRESETS: { l: string; s: string[] }[] = [
  { l: 'S&P 500 vs Nasdaq 100', s: ['^GSPC', '^NDX'] }, { l: 'Gold vs Silver', s: ['GC=F', 'SI=F'] }, { l: 'EUR/USD vs GBP/USD', s: ['EURUSD=X', 'GBPUSD=X'] },
  { l: 'Brent vs WTI', s: ['BZ=F', 'CL=F'] }, { l: 'US 10Y vs Bund 10Y', s: ['UST:10', 'BBK:10'] }, { l: 'CAC vs DAX vs SX5E', s: ['^FCHI', '^GDAXI', '^STOXX50E'] },
  { l: 'Nikkei vs USD/JPY', s: ['^N225', 'USDJPY=X'] }, { l: 'BTC vs Nasdaq', s: ['BTC-USD', '^IXIC'] },
]
const HEX = (i: number) => cssVar(`--series-${(i % 8) + 1}`) || '#338ced'

interface Loaded { id: string; name: string; pts: { t: string; v: number }[]; isYield: boolean; error?: string }

export function Compare({ symbols, embedded = false, height = 440 }: { symbols: string[]; embedded?: boolean; height?: number }) {
  const [range, setRange] = useState('1y')
  const [mode, setMode] = useState<'norm' | 'level' | 'chg'>('norm')
  const [data, setData] = useState<Loaded[]>([])
  const [loading, setLoading] = useState(false)
  const box = useRef<HTMLDivElement>(null)
  const theme = useUI((s) => s.theme)

  const [tick, setTick] = useState(0)
  useEffect(() => {
    const id = setInterval(() => document.visibilityState === 'visible' && setTick((t) => t + 1), 20000)
    return () => clearInterval(id)
  }, [])
  useEffect(() => {
    let alive = true
    if (tick === 0) setLoading(true)
    Promise.all(symbols.map(async (s): Promise<Loaded> => {
      try {
        const d: any = await api(`/history?symbol=${encodeURIComponent(s)}&range=${range}&daily=true`)
        if (d.kind === 'series') return { id: s, name: d.name || s, pts: d.points, isYield: d.unit === '%' }
        const tz = d.tz || 'UTC'
        const m = new Map<string, number>()
        for (const c of d.candles) m.set(new Date(c.t * 1000).toLocaleDateString('en-CA', { timeZone: tz }), c.c)
        const isYield = ['^TNX', '^FVX', '^TYX', '^IRX', '2YY=F'].includes(s)
        return { id: s, name: s, pts: [...m.entries()].sort().map(([t, v]) => ({ t, v })), isYield }
      } catch (e: any) {
        return { id: s, name: s, pts: [], isYield: false, error: e.message }
      }
    })).then((res) => {
      if (!alive) return
      setData(res)
      setLoading(false)
      // enrich names
      api(`/quotes?symbols=${encodeURIComponent(symbols.filter((s) => !s.includes(':')).join(','))}`).then((q) => {
        if (!alive) return
        setData((cur) => cur.map((x) => (q.quotes[x.id] ? { ...x, name: q.quotes[x.id].name } : x)))
      }).catch(() => {})
    })
    return () => { alive = false }
  }, [symbols.join('|'), range, tick])

  const allYields = data.length > 0 && data.every((d) => d.isYield)
  const effMode = mode === 'norm' && allYields ? 'chg' : mode

  const transformed = useMemo(() => {
    const valid = data.filter((d) => d.pts.length)
    if (!valid.length) return []
    // first date common to all series
    const sets = valid.map((d) => new Set(d.pts.map((p) => p.t)))
    const starts = valid.map((d) => d.pts[0].t).sort()
    const start = starts[starts.length - 1]
    return valid.map((d) => {
      const pts = d.pts.filter((p) => p.t >= start)
      const base = pts[0]?.v
      void sets
      return {
        ...d, out: pts.map((p) => ({
          t: p.t,
          v: effMode === 'level' ? p.v : effMode === 'chg' ? (d.isYield ? (p.v - base) * 100 : (p.v / base - 1) * 100) : (p.v / base) * 100,
        })),
      }
    })
  }, [data, effMode])

  useEffect(() => {
    if (!box.current || !transformed.length) return
    const chart = createChart(box.current, {
      height, autoSize: true,
      layout: { background: { type: ColorType.Solid, color: 'transparent' }, textColor: rgbVar('--mute'), fontSize: 11 },
      grid: { vertLines: { color: rgbVar('--line', 0.45) }, horzLines: { color: rgbVar('--line', 0.45) } },
      rightPriceScale: { borderColor: rgbVar('--line') }, leftPriceScale: { visible: false },
      timeScale: { borderColor: rgbVar('--line') }, crosshair: { mode: CrosshairMode.Normal },
    })
    transformed.forEach((d, i) => {
      const s = chart.addSeries(LineSeries, { color: HEX(i), lineWidth: 2, priceLineVisible: false, title: d.name.slice(0, 18), priceFormat: { type: 'price', precision: effMode === 'level' ? 3 : 2, minMove: 0.001 } })
      s.setData(d.out.map((p) => ({ time: p.t as Time, value: p.v })))
      if (i === 0 && effMode !== 'level') s.createPriceLine({ price: effMode === 'norm' ? 100 : 0, color: rgbVar('--faint'), lineWidth: 1, lineStyle: 2, axisLabelVisible: false, title: '' })
    })
    chart.timeScale().fitContent()
    return () => chart.remove()
  }, [transformed, height, theme, effMode])

  return (
    <div className="space-y-2">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <Seg value={range} options={RANGES} onChange={setRange} />
        <Seg value={mode} options={[{ v: 'norm', l: 'Normalised = 100' }, { v: 'chg', l: '% / bp change' }, { v: 'level', l: 'Levels' }]} onChange={setMode} />
      </div>
      {allYields && mode === 'norm' && <div className="text-2xs text-faint">Yields are compared as changes in basis points (normalising a yield to 100 is not meaningful).</div>}
      {mode === 'level' && transformed.length > 1 && !allYields && <Warning kind="info">Levels of instruments with different units share one axis — prefer “Normalised” to compare relative performance.</Warning>}
      {data.filter((d) => d.error).map((d) => <Warning key={d.id} kind="error">{d.id}: {d.error}</Warning>)}
      {loading && !transformed.length && <div className="skeleton w-full" style={{ height }} />}
      <div ref={box} className="w-full" style={{ height: transformed.length ? height : 0 }} />
      {transformed.length > 0 && (
        <div className="flex flex-wrap gap-x-5 gap-y-1">
          {transformed.map((d, i) => {
            const last = d.out[d.out.length - 1]?.v
            const perf = effMode === 'norm' ? last - 100 : effMode === 'chg' ? last : d.out.length ? (d.out[d.out.length - 1].v / d.out[0].v - 1) * 100 : null
            return (
              <div key={d.id} className="flex items-center gap-1.5 text-xs">
                <span className="h-0.5 w-4 rounded" style={{ background: HEX(i) }} />
                <span className="text-mute">{d.name}</span>
                <span className={`num font-medium ${perf != null && perf > 0 ? 'text-up' : perf != null && perf < 0 ? 'text-down' : 'text-flat'}`}>
                  {d.isYield && effMode !== 'norm' ? `${fmtSigned(effMode === 'level' ? (d.out[d.out.length - 1].v - d.out[0].v) * 100 : perf, 1)} bp` : fmtPct(perf)}
                </span>
                {effMode === 'level' && <span className="num text-faint">({fmtNum(last, 3)})</span>}
              </div>
            )
          })}
        </div>
      )}
      {!embedded && <div className="text-2xs text-faint">Daily closes aligned by date; normalisation starts at the first date common to all series. Sources: Yahoo Finance, US Treasury, Bundesbank, BoE, ECB, FRED.</div>}
    </div>
  )
}

export default function ComparePage() {
  const symbols = useUI((s) => s.compare)
  const setSymbols = useUI((s) => s.setCompare)
  const [q, setQ] = useState('')
  const [res, setRes] = useState<any[]>([])
  useEffect(() => {
    if (q.trim().length < 1) { setRes([]); return }
    const t = setTimeout(() => api(`/search?q=${encodeURIComponent(q)}`).then((d) => setRes(d.results.slice(0, 8))).catch(() => {}), 180)
    return () => clearTimeout(t)
  }, [q])
  const add = (s: string) => { if (!symbols.includes(s)) setSymbols([...symbols, s].slice(-8)); setQ(''); setRes([]) }
  return (
    <div className="space-y-3">
      <PageHeader title="Comparison mode" subtitle="Overlay up to 8 instruments — equities, indices, FX, commodities, crypto and official yields — normalised to 100" />
      <Panel title="Instruments">
        <div className="space-y-2 px-3.5 pb-3">
          <div className="flex flex-wrap items-center gap-1.5">
            {symbols.map((s, i) => (
              <span key={s} className="inline-flex items-center gap-1.5 rounded-lg border border-line bg-panel2 px-2 py-1 text-xs">
                <span className="h-2 w-2 rounded-full" style={{ background: `var(--series-${(i % 8) + 1})` }} />{s}
                <button onClick={() => setSymbols(symbols.filter((x) => x !== s))} className="text-faint hover:text-down"><X size={12} /></button>
              </span>
            ))}
            <div className="relative">
              <div className="flex items-center gap-1"><Plus size={13} className="text-faint" /><input className="input !w-64" placeholder="Add ticker, index, pair, UST:10, BBK:10…" value={q} onChange={(e) => setQ(e.target.value)} onKeyDown={(e) => e.key === 'Enter' && q.trim() && add(res[0]?.symbol || q.trim().toUpperCase())} /></div>
              {res.length > 0 && (
                <div className="absolute z-20 mt-1 w-[380px] rounded-lg border border-line bg-panel p-1 shadow-xl">
                  {res.map((r) => <button key={r.symbol} onClick={() => add(r.symbol)} className="flex w-full justify-between gap-2 rounded px-2 py-1 text-left text-xs hover:bg-panel2"><span className="mono font-medium">{r.symbol}</span><span className="truncate text-mute">{r.name}</span></button>)}
                </div>
              )}
            </div>
          </div>
          <div className="flex flex-wrap gap-1">
            {PRESETS.map((p) => <button key={p.l} onClick={() => setSymbols(p.s)} className="rounded-md border border-line px-2 py-0.5 text-2xs text-mute hover:border-accent hover:text-ink">{p.l}</button>)}
          </div>
        </div>
      </Panel>
      <Panel title="Chart"><div className="px-3.5 pb-3">{symbols.length ? <Compare symbols={symbols} /> : <div className="p-8 text-center text-faint">Add instruments to compare.</div>}</div></Panel>
    </div>
  )
}
