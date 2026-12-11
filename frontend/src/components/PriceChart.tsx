import {
  AreaSeries, CandlestickSeries, ColorType, CrosshairMode, HistogramSeries, LineSeries, LineStyle, createChart, createSeriesMarkers,
  type IChartApi, type ISeriesApi, type Time,
} from 'lightweight-charts'
import { useEffect, useMemo, useRef, useState } from 'react'
import { api } from '../lib/api'
import { bollinger, ema, macd, rsi, sma, zip } from '../lib/indicators'
import { decimalsFor, fmtNum, fmtPct, rgbVar } from '../lib/format'
import { useQuotes } from '../store/quotes'
import { useUI } from '../store/ui'
import { Seg, Warning } from './ui'

export const RANGES = [
  { v: 'intraday', l: 'Intraday' }, { v: '1d', l: '1D' }, { v: '5d', l: '5D' }, { v: '1mo', l: '1M' }, { v: '3mo', l: '3M' },
  { v: '6mo', l: '6M' }, { v: 'ytd', l: 'YTD' }, { v: '1y', l: '1Y' }, { v: '5y', l: '5Y' }, { v: '10y', l: '10Y' }, { v: 'max', l: 'MAX' },
]
const SERIES_RANGES = RANGES.filter((r) => !['intraday', '1d', '5d'].includes(r.v))
type Ind = 'sma20' | 'sma50' | 'sma200' | 'ema20' | 'bb' | 'vol' | 'rsi' | 'macd'
const IND_LABEL: Record<Ind, string> = { sma20: 'SMA 20', sma50: 'SMA 50', sma200: 'SMA 200', ema20: 'EMA 20', bb: 'Bollinger', vol: 'Volume', rsi: 'RSI 14', macd: 'MACD' }

interface Candle { t: number; o: number; h: number; l: number; c: number; v?: number | null }
interface Hist { kind: 'ohlc' | 'series'; candles?: Candle[]; points?: { t: string; v: number }[]; interval?: string; tz?: string; currency?: string; prev_close?: number; unit?: string; name?: string; source?: string; stale?: boolean }

export interface HistEvent { start: string; end?: string | null; label: string; desc: string; category: string }
let EVENTS_CACHE: Promise<HistEvent[]> | null = null
export function loadEvents(): Promise<HistEvent[]> {
  if (!EVENTS_CACHE) EVENTS_CACHE = api<{ events: HistEvent[] }>('/events').then((d) => d.events).catch(() => { EVENTS_CACHE = null; return [] })
  return EVENTS_CACHE
}
type Mode = 'price' | 'pct' | 'base100'
const LONG_RANGES = ['5y', '10y', 'max']

const isSeriesId = (s: string) => /^(FRED|UST|BBK|BOE|STOXX|IRS|MACRO):/.test(s)

function toTime(c: Candle, intraday: boolean, tz?: string): Time {
  if (intraday) {
    const off = -new Date(c.t * 1000).getTimezoneOffset() * 60
    return (c.t + off) as Time
  }
  return new Date(c.t * 1000).toLocaleDateString('en-CA', { timeZone: tz || 'UTC' }) as Time
}

export function PriceChart({ symbol, height = 380, defaultRange = '1y', compact = false, quoteRef }: {
  symbol: string; height?: number; defaultRange?: string; compact?: boolean; quoteRef?: { price_hint?: number | null; asset_class?: string; symbol?: string }
}) {
  const seriesMode = isSeriesId(symbol)
  const [range, setRange] = useState(seriesMode && ['intraday', '1d', '5d'].includes(defaultRange) ? '1y' : defaultRange)
  const [type, setType] = useState<'candle' | 'line' | 'area'>(compact || seriesMode ? 'area' : 'candle')
  const [inds, setInds] = useState<Set<Ind>>(() => {
    try {
      const s = JSON.parse(localStorage.getItem('mt-inds') || 'null')
      if (Array.isArray(s)) return new Set(s as Ind[])
    } catch {}
    return new Set<Ind>(['vol', 'sma50'])
  })
  const [mode, setMode] = useState<Mode>('price')
  const [showEvents, setShowEvents] = useState(true)
  const [events, setEvents] = useState<HistEvent[]>([])
  useEffect(() => { loadEvents().then(setEvents) }, [])
  const [data, setData] = useState<Hist | null>(null)
  const [err, setErr] = useState<string | null>(null)
  const [loading, setLoading] = useState(true)
  const [legend, setLegend] = useState<string>('')
  const box = useRef<HTMLDivElement>(null)
  const chartRef = useRef<IChartApi | null>(null)
  const mainRef = useRef<ISeriesApi<any> | null>(null)
  const lastBar = useRef<{ time: Time; o: number; h: number; l: number; c: number } | null>(null)
  const theme = useUI((s) => s.theme)

  useEffect(() => {
    let alive = true
    setLoading(true)
    setErr(null)
    api<Hist>(`/history?symbol=${encodeURIComponent(symbol)}&range=${range}`)
      .then((d) => alive && setData(d))
      .catch((e) => alive && setErr(e.message))
      .finally(() => alive && setLoading(false))
    // refresh every 20 s on every range (the latest bar keeps moving during the session)
    const id = setInterval(() => {
      if (document.visibilityState !== 'visible') return
      api<Hist>(`/history?symbol=${encodeURIComponent(symbol)}&range=${range}`).then((d) => alive && setData(d)).catch(() => {})
    }, 20000)
    return () => {
      alive = false
      clearInterval(id)
    }
  }, [symbol, range])

  const digits = useMemo(() => {
    const last = data?.candles?.length ? data.candles[data.candles.length - 1].c : data?.points?.length ? data.points[data.points.length - 1].v : 0
    if (mode !== 'price') return 2
    return seriesMode ? 3 : decimalsFor({ ...(quoteRef || {}), symbol }, last)
  }, [data, quoteRef, symbol, seriesMode, mode])
  const firstTime = data?.candles?.length ? new Date(data.candles[0].t * 1000).toISOString().slice(0, 10) : data?.points?.[0]?.t
  const visibleEvents = useMemo(() => (LONG_RANGES.includes(range) && showEvents && firstTime ? events.filter((e) => e.start >= firstTime) : []), [events, range, showEvents, firstTime])

  useEffect(() => {
    if (!box.current || !data) return
    const el = box.current
    const up = rgbVar('--up')
    const down = rgbVar('--down')
    const chart = createChart(el, {
      height,
      layout: { background: { type: ColorType.Solid, color: 'transparent' }, textColor: rgbVar('--mute'), fontSize: 11,
        fontFamily: '-apple-system, BlinkMacSystemFont, "SF Pro Text", Inter, sans-serif',
        panes: { separatorColor: rgbVar('--line'), separatorHoverColor: rgbVar('--accent', 0.3) } },
      grid: { vertLines: { color: rgbVar('--line', 0.45) }, horzLines: { color: rgbVar('--line', 0.45) } },
      rightPriceScale: { borderColor: rgbVar('--line') },
      timeScale: { borderColor: rgbVar('--line'), timeVisible: ['intraday', '1d', '5d', '1mo'].includes(range), secondsVisible: false, rightOffset: 3 },
      crosshair: { mode: CrosshairMode.Normal, vertLine: { color: rgbVar('--faint'), labelBackgroundColor: rgbVar('--panel2') }, horzLine: { color: rgbVar('--faint'), labelBackgroundColor: rgbVar('--panel2') } },
      localization: { priceFormatter: (p: number) => fmtNum(p, digits) },
      autoSize: true,
    })
    chartRef.current = chart
    const intraday = ['intraday', '1d', '5d', '1mo'].includes(range) && data.kind === 'ohlc' && data.interval !== '1d'
    let times: Time[] = []
    let closes: number[] = []
    const pf = { type: 'price' as const, precision: digits, minMove: Math.pow(10, -digits) }
    const baseV = data.kind === 'ohlc' ? data.candles?.[0]?.c : data.points?.[0]?.v
    const tf = (v: number | null) => (v == null || !baseV ? v : mode === 'pct' ? (v / baseV - 1) * 100 : mode === 'base100' ? (v / baseV) * 100 : v)
    const effType = mode === 'price' ? type : 'line'

    if (data.kind === 'ohlc' && data.candles?.length) {
      const cs = data.candles
      times = cs.map((c) => toTime(c, intraday, data.tz))
      // de-duplicate times (daily candles can repeat on partial days)
      const seen = new Map<string, number>()
      const idx: number[] = []
      times.forEach((t, i) => { seen.set(String(t), i) })
      seen.forEach((i) => idx.push(i))
      idx.sort((a, b) => a - b)
      const C = idx.map((i) => cs[i])
      times = idx.map((i) => times[i])
      closes = C.map((c) => c.c)
      if (effType === 'candle') {
        const s = chart.addSeries(CandlestickSeries, { upColor: up, downColor: down, borderVisible: false, wickUpColor: up, wickDownColor: down, priceFormat: pf })
        s.setData(C.map((c, i) => ({ time: times[i], open: c.o, high: c.h, low: c.l, close: c.c })))
        mainRef.current = s
      } else if (effType === 'line') {
        const s = chart.addSeries(LineSeries, { color: rgbVar('--accent'), lineWidth: 2, priceFormat: pf })
        s.setData(C.map((c, i) => ({ time: times[i], value: tf(c.c) as number })))
        mainRef.current = s
      } else {
        const isUp = closes[closes.length - 1] >= (data.prev_close && intraday ? data.prev_close : closes[0])
        const col = isUp ? up : down
        const s = chart.addSeries(AreaSeries, { lineColor: col, topColor: isUp ? rgbVar('--up', 0.28) : rgbVar('--down', 0.28), bottomColor: 'rgba(0,0,0,0)', lineWidth: 2, priceFormat: pf })
        s.setData(C.map((c, i) => ({ time: times[i], value: c.c })))
        mainRef.current = s
      }
      const last = C[C.length - 1]
      lastBar.current = { time: times[times.length - 1], o: last.o, h: last.h, l: last.l, c: last.c }
      if (mode === 'price' && intraday && data.prev_close && ['intraday', '1d'].includes(range)) {
        mainRef.current?.createPriceLine({ price: data.prev_close, color: rgbVar('--faint'), lineStyle: LineStyle.Dashed, lineWidth: 1, axisLabelVisible: true, title: 'prev' })
      }
      if (inds.has('vol') && !compact) {
        const v = chart.addSeries(HistogramSeries, { priceScaleId: 'vol', priceFormat: { type: 'volume' }, lastValueVisible: false, priceLineVisible: false })
        chart.priceScale('vol').applyOptions({ scaleMargins: { top: 0.82, bottom: 0 } })
        v.setData(C.map((c, i) => ({ time: times[i], value: c.v || 0, color: i > 0 && c.c < C[i - 1].c ? rgbVar('--down', 0.4) : rgbVar('--up', 0.4) })))
      }
    } else if (data.kind === 'series' && data.points?.length) {
      times = data.points.map((p) => p.t as Time)
      closes = data.points.map((p) => p.v)
      const isUp = closes[closes.length - 1] >= closes[0]
      const s = chart.addSeries(AreaSeries, { lineColor: rgbVar('--accent'), topColor: rgbVar('--accent', 0.22), bottomColor: 'rgba(0,0,0,0)', lineWidth: 2, priceFormat: pf })
      s.setData(data.points.map((p) => ({ time: p.t as Time, value: tf(p.v) as number })))
      mainRef.current = s
      void isUp
    }

    if (!compact && times.length && closes.length === times.length) {
      const tnum = times as any[]
      const overlay = (vals: (number | null)[], color: string, width = 1, style = LineStyle.Solid) => {
        const s = chart.addSeries(LineSeries, { color, lineWidth: width as any, lineStyle: style, priceLineVisible: false, lastValueVisible: false, crosshairMarkerVisible: false })
        s.setData(zip(tnum, vals.map(tf)) as any)
      }
      if (inds.has('sma20')) overlay(sma(closes, 20), '#d28e05', 1)
      if (inds.has('sma50')) overlay(sma(closes, 50), '#338ced', 1)
      if (inds.has('sma200')) overlay(sma(closes, 200), '#9887ef', 1)
      if (inds.has('ema20')) overlay(ema(closes, 20), '#e24d8b', 1)
      if (inds.has('bb')) {
        const b = bollinger(closes, 20, 2)
        overlay(b.upper, rgbVar('--faint'), 1, LineStyle.Dotted)
        overlay(b.mid, rgbVar('--faint'), 1, LineStyle.Dashed)
        overlay(b.lower, rgbVar('--faint'), 1, LineStyle.Dotted)
      }
      let pane = 1
      if (inds.has('rsi')) {
        const s = chart.addSeries(LineSeries, { color: '#9887ef', lineWidth: 1, priceLineVisible: false, lastValueVisible: true, priceFormat: { type: 'price', precision: 1, minMove: 0.1 } }, pane)
        s.setData(zip(tnum, rsi(closes, 14)) as any)
        s.createPriceLine({ price: 70, color: rgbVar('--down', 0.6), lineStyle: LineStyle.Dashed, lineWidth: 1, axisLabelVisible: false, title: '' })
        s.createPriceLine({ price: 30, color: rgbVar('--up', 0.6), lineStyle: LineStyle.Dashed, lineWidth: 1, axisLabelVisible: false, title: '' })
        chart.panes()[pane]?.setStretchFactor(0.25)
        pane++
      }
      if (inds.has('macd')) {
        const m = macd(closes)
        const h = chart.addSeries(HistogramSeries, { priceLineVisible: false, lastValueVisible: false }, pane)
        h.setData(times.map((t, i) => (m.hist[i] != null ? { time: t, value: m.hist[i] as number, color: (m.hist[i] as number) >= 0 ? rgbVar('--up', 0.55) : rgbVar('--down', 0.55) } : null)).filter(Boolean) as any)
        const l = chart.addSeries(LineSeries, { color: '#338ced', lineWidth: 1, priceLineVisible: false, lastValueVisible: false }, pane)
        l.setData(zip(tnum, m.line) as any)
        const sg = chart.addSeries(LineSeries, { color: '#e76624', lineWidth: 1, priceLineVisible: false, lastValueVisible: false }, pane)
        sg.setData(zip(tnum, m.signal) as any)
        chart.panes()[pane]?.setStretchFactor(0.25)
      }
      chart.panes()[0]?.setStretchFactor(1)
    }
    if (mode !== 'price' && mainRef.current) {
      mainRef.current.createPriceLine({ price: mode === 'pct' ? 0 : 100, color: rgbVar('--faint'), lineStyle: LineStyle.Dashed, lineWidth: 1, axisLabelVisible: false, title: '' })
    }
    if (visibleEvents.length && mainRef.current && times.length) {
      const ts = times.map(String)
      const marks = visibleEvents.map((e) => {
        const i = ts.findIndex((t) => (/^\d+$/.test(t) ? new Date(Number(t) * 1000).toISOString().slice(0, 10) : t) >= e.start)
        return i < 0 ? null : { time: times[i], position: 'aboveBar' as const, color: rgbVar('--warn'), shape: 'arrowDown' as const, text: e.label }
      }).filter(Boolean) as any[]
      if (marks.length) createSeriesMarkers(mainRef.current, marks)
    }
    chart.timeScale().fitContent()

    chart.subscribeCrosshairMove((p) => {
      const s = mainRef.current
      if (!p.time || !s) {
        setLegend('')
        return
      }
      const d: any = p.seriesData.get(s)
      if (!d) return
      if (d.open != null) {
        const chg = d.open ? ((d.close - d.open) / d.open) * 100 : 0
        setLegend(`O ${fmtNum(d.open, digits)}  H ${fmtNum(d.high, digits)}  L ${fmtNum(d.low, digits)}  C ${fmtNum(d.close, digits)}  ${fmtPct(chg)}`)
      } else if (d.value != null) setLegend(`${fmtNum(d.value, digits)}`)
    })
    return () => {
      chart.remove()
      chartRef.current = null
      mainRef.current = null
    }
  }, [data, type, inds, height, theme, digits, compact, range, mode, visibleEvents])

  // live last-bar updates from the quote stream on intraday views
  useEffect(() => {
    if (seriesMode || mode !== 'price' || !['intraday', '1d'].includes(range)) return
    return useQuotes.subscribe((s) => {
      const q = s.quotes[symbol]
      const lb = lastBar.current
      const ser = mainRef.current
      if (!q || q.price == null || !lb || !ser) return
      if (q.price === lb.c) return
      lb.c = q.price
      lb.h = Math.max(lb.h, q.price)
      lb.l = Math.min(lb.l, q.price)
      try {
        if (type === 'candle') ser.update({ time: lb.time, open: lb.o, high: lb.h, low: lb.l, close: lb.c } as any)
        else ser.update({ time: lb.time, value: lb.c } as any)
      } catch {
        /* ignore out-of-order */
      }
    })
  }, [symbol, range, type, seriesMode, mode])

  const toggle = (k: Ind) => setInds((s) => {
    const n = new Set(s)
    n.has(k) ? n.delete(k) : n.add(k)
    try { localStorage.setItem('mt-inds', JSON.stringify([...n])) } catch {}
    return n
  })

  return (
    <div className="flex flex-col gap-2">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <Seg value={range} options={seriesMode ? SERIES_RANGES : RANGES} onChange={setRange} />
        {!compact && (
          <div className="flex flex-wrap items-center gap-1.5">
            <Seg value={mode} options={[{ v: 'price', l: 'Price' }, { v: 'pct', l: '%' }, { v: 'base100', l: 'Base 100' }]} onChange={setMode} />
            {LONG_RANGES.includes(range) && <button onClick={() => setShowEvents(!showEvents)} className={`rounded-md border px-1.5 py-0.5 text-2xs ${showEvents ? 'border-warn text-warn bg-warn/10' : 'border-line text-mute'}`}>Events</button>}
            {!seriesMode && mode === 'price' && <Seg value={type} options={[{ v: 'candle', l: 'Candles' }, { v: 'line', l: 'Line' }, { v: 'area', l: 'Area' }]} onChange={setType} />}
            <div className="flex flex-wrap gap-1">
              {(Object.keys(IND_LABEL) as Ind[]).filter((k) => !(seriesMode && k === 'vol')).map((k) => (
                <button key={k} onClick={() => toggle(k)} className={`rounded-md border px-1.5 py-0.5 text-2xs ${inds.has(k) ? 'border-accent text-accent bg-accent/10' : 'border-line text-mute hover:text-ink'}`}>{IND_LABEL[k]}</button>
              ))}
            </div>
          </div>
        )}
      </div>
      <div className="relative">
        <div className="pointer-events-none absolute left-2 top-1 z-10 mono text-2xs text-mute">{legend}</div>
        {loading && !data && <div className="skeleton w-full" style={{ height }} />}
        {err && !data && <Warning kind="error">Chart unavailable: {err}</Warning>}
        {data && ((data.kind === 'ohlc' && !data.candles?.length) || (data.kind === 'series' && !data.points?.length)) && (
          <Warning>No historical data returned for this range.</Warning>
        )}
        <div ref={box} style={{ height: data ? height : 0 }} className="w-full" />
      </div>
      {data?.kind === 'ohlc' && !compact && (
        <div className="text-2xs text-faint">
          {data.interval} bars · {data.currency || ''} · times in your local timezone (intraday) / exchange dates (daily) · Source: Yahoo Finance{data.stale ? ' · showing cached data' : ''}
        </div>
      )}
      {data?.kind === 'series' && !compact && <div className="text-2xs text-faint">Source: {data.source} {data.unit ? `· unit ${data.unit}` : ''} · first observation in view {data.points?.[0]?.t || '—'}</div>}
      {visibleEvents.length > 0 && !compact && (
        <div className="flex flex-wrap gap-x-3 gap-y-1 text-2xs text-mute">
          {visibleEvents.map((e) => <span key={e.start + e.label} title={e.desc}><span className="text-warn">▼</span> {e.start.slice(0, 7)} {e.label}</span>)}
        </div>
      )}
    </div>
  )
}
