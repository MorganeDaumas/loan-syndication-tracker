import React, { useEffect, useMemo, useRef, useState } from 'react'
import { fmtNum } from '../lib/format'

/* Shared analytical charts (SVG, rendered at the real pixel width so text is never stretched).
   Colours come from the terminal's CSS variables so light/dark themes stay consistent. */

export const SER = (i: number) => `var(--series-${(i % 8) + 1})`
export const CCY_COLOR: Record<string, string> = {
  USD: 'var(--series-1)', EUR: 'var(--series-2)', GBP: 'var(--series-3)', JPY: 'var(--series-8)',
  CHF: 'var(--series-5)', AUD: 'var(--series-4)', CAD: 'var(--series-7)', NZD: 'var(--series-6)',
}

type X = string | number
export interface TSeries { name: string; color: string; points: [X, number | null][]; dashed?: boolean; width?: number; area?: boolean }
export interface Band { lower: [X, number][]; upper: [X, number][]; color: string }
export interface Region { start: X; end: X; color?: string }
export interface HLine { y: number; color?: string; dashed?: boolean; label?: string }
export interface HZone { from: number; to: number; color: string; label?: string }

function useWidth(): [React.RefObject<HTMLDivElement>, number] {
  const ref = useRef<HTMLDivElement>(null)
  const [w, setW] = useState(800)
  useEffect(() => {
    const el = ref.current
    if (!el) return
    const ro = new ResizeObserver((e) => { const cw = Math.round(e[0].contentRect.width); if (cw > 50) setW(cw) })
    ro.observe(el)
    return () => ro.disconnect()
  }, [])
  return [ref, w]
}

const toNum = (x: X): number => {
  if (typeof x === 'number') return x
  if (x.length === 7) return Date.parse(x + '-01T00:00:00Z')
  if (x.length === 10) return Date.parse(x + 'T00:00:00Z')
  return Date.parse(x.length === 16 ? x + ':00Z' : x)
}

function niceTicks(min: number, max: number, n = 5): number[] {
  if (!Number.isFinite(min) || !Number.isFinite(max)) return []
  if (min === max) { min -= 1; max += 1 }
  const span = max - min
  const step0 = span / n
  const mag = Math.pow(10, Math.floor(Math.log10(step0)))
  const step = [1, 2, 2.5, 5, 10].map((m) => m * mag).find((s) => span / s <= n + 1) || mag * 10
  const out: number[] = []
  for (let v = Math.ceil(min / step) * step; v <= max + 1e-9; v += step) out.push(+v.toFixed(10))
  return out
}

function logTicks(min: number, max: number): number[] {
  const out: number[] = []
  for (let e = Math.floor(Math.log10(min)); e <= Math.ceil(Math.log10(max)); e++) {
    for (const m of [1, 2, 5]) { const v = m * Math.pow(10, e); if (v >= min * 0.999 && v <= max * 1.001) out.push(v) }
  }
  return out.length > 9 ? out.filter((v) => /^1/.test(v.toExponential())) : out
}

const MONTHS = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec']

function dateTicks(min: number, max: number, width: number): { v: number; l: string }[] {
  const days = (max - min) / 86400000
  const maxTicks = Math.max(3, Math.floor(width / 85))
  const out: { v: number; l: string }[] = []
  const d0 = new Date(min)
  if (days <= 3) {
    const stepH = Math.max(1, Math.ceil((days * 24) / maxTicks))
    const t = new Date(Date.UTC(d0.getUTCFullYear(), d0.getUTCMonth(), d0.getUTCDate(), d0.getUTCHours()))
    for (let v = t.getTime(); v <= max; v += stepH * 3600000) if (v >= min) out.push({ v, l: `${String(new Date(v).getUTCHours()).padStart(2, '0')}:00` })
    return out
  }
  if (days <= 75) {
    const stepD = Math.max(1, Math.ceil(days / maxTicks))
    for (let v = Date.UTC(d0.getUTCFullYear(), d0.getUTCMonth(), d0.getUTCDate()); v <= max; v += stepD * 86400000)
      if (v >= min) { const d = new Date(v); out.push({ v, l: `${d.getUTCDate()} ${MONTHS[d.getUTCMonth()]}` }) }
    return out
  }
  if (days <= 900) {
    const months = days / 30.4
    const step = [1, 2, 3, 6].find((s) => months / s <= maxTicks) || 12
    for (let y = d0.getUTCFullYear(), m = d0.getUTCMonth() + 1; ; m++) {
      if (m > 11) { m = 0; y++ }
      const v = Date.UTC(y, m, 1)
      if (v > max) break
      if (m % step === 0) out.push({ v, l: m === 0 ? String(y) : `${MONTHS[m]} ${String(y).slice(2)}` })
    }
    return out
  }
  const yrs = days / 365.25
  const step = [1, 2, 5, 10, 20, 25, 50].find((s) => yrs / s <= maxTicks) || 100
  for (let y = Math.ceil(d0.getUTCFullYear() / step) * step; ; y += step) {
    const v = Date.UTC(y, 0, 1)
    if (v > max) break
    if (v >= min) out.push({ v, l: String(y) })
  }
  return out
}

function fmtX(v: number, xType: 'date' | 'num', intraday: boolean): string {
  if (xType === 'num') return fmtNum(v, 2)
  const d = new Date(v)
  const base = `${String(d.getUTCDate()).padStart(2, '0')} ${MONTHS[d.getUTCMonth()]} ${d.getUTCFullYear()}`
  return intraday ? `${base} ${String(d.getUTCHours()).padStart(2, '0')}:${String(d.getUTCMinutes()).padStart(2, '0')} UTC` : base
}

function nearest(xs: number[], x: number): number {
  let lo = 0, hi = xs.length - 1
  while (hi - lo > 1) { const m = (lo + hi) >> 1; if (xs[m] < x) lo = m; else hi = m }
  return Math.abs(xs[lo] - x) <= Math.abs(xs[hi] - x) ? lo : hi
}

export function TSChart({ series, bands = [], regions = [], hlines = [], hzones = [], height = 240, log = false, unit = '', digits = 2,
  xType = 'date', xLabel, yLabel, endLabels = false, legend = true, yMin, yMax, intraday = false }: {
  series: TSeries[]; bands?: Band[]; regions?: Region[]; hlines?: HLine[]; hzones?: HZone[]; height?: number; log?: boolean; unit?: string
  digits?: number; xType?: 'date' | 'num'; xLabel?: string; yLabel?: string; endLabels?: boolean; legend?: boolean; yMin?: number; yMax?: number; intraday?: boolean
}) {
  const [box, W] = useWidth()
  const [hx, setHx] = useState<number | null>(null)
  const H = height
  const pad = { l: yLabel ? 58 : 50, r: endLabels ? 92 : 14, t: 10, b: xLabel ? 34 : 22 }
  const prep = useMemo(() => series.map((s) => ({ ...s, pts: s.points.filter((p) => p[1] != null && Number.isFinite(p[1] as number) && (!log || (p[1] as number) > 0)).map((p) => [toNum(p[0]), p[1] as number] as [number, number]).sort((a, b) => a[0] - b[0]) })), [series, log])
  const bandP = useMemo(() => bands.map((b) => ({ ...b, lo: b.lower.map((p) => [toNum(p[0]), p[1]] as [number, number]), up: b.upper.map((p) => [toNum(p[0]), p[1]] as [number, number]) })), [bands])
  const all = prep.flatMap((s) => s.pts)
  if (!all.length) return <div ref={box} className="flex items-center justify-center text-2xs text-faint" style={{ height }}>No data</div>
  const xs = all.map((p) => p[0])
  let x0 = Math.min(...xs), x1 = Math.max(...xs)
  if (x0 === x1) x1 = x0 + 1
  const ys = [...all.map((p) => p[1]), ...bandP.flatMap((b) => [...b.lo, ...b.up].map((p) => p[1])), ...hlines.map((h) => h.y)].filter((v) => !log || v > 0)
  let y0 = yMin ?? Math.min(...ys), y1 = yMax ?? Math.max(...ys)
  if (log) { y0 = Math.max(y0, 1e-9); const r = Math.log10(y1 / y0) * 0.05; y0 /= Math.pow(10, r); y1 *= Math.pow(10, r) }
  else { const p = (y1 - y0) * 0.06 || 1; if (yMin == null) y0 -= p; if (yMax == null) y1 += p }
  const X = (v: number) => pad.l + ((v - x0) / (x1 - x0)) * (W - pad.l - pad.r)
  const Y = (v: number) => {
    const f = log ? (Math.log10(Math.max(v, 1e-12)) - Math.log10(y0)) / (Math.log10(y1) - Math.log10(y0)) : (v - y0) / (y1 - y0)
    return pad.t + (1 - f) * (H - pad.t - pad.b)
  }
  const yt = log ? logTicks(y0, y1) : niceTicks(y0, y1, Math.max(3, Math.floor(H / 50)))
  const xt = xType === 'date' ? dateTicks(x0, x1, W - pad.l - pad.r) : niceTicks(x0, x1, Math.max(3, Math.floor(W / 90))).map((v) => ({ v, l: fmtNum(v, Math.abs(x1 - x0) < 5 ? 1 : 0) }))
  const span = Math.abs(log ? Math.log10(y1 / y0) * 10 : y1 - y0)
  const yd = log ? 0 : span < 0.5 ? 3 : span < 5 ? 2 : span < 50 ? 1 : 0
  const ref = prep.reduce((a, b) => (b.pts.length > a.pts.length ? b : a), prep[0])
  const refX = ref.pts.map((p) => p[0])
  const onMove = (e: React.MouseEvent<SVGSVGElement>) => {
    const r = (e.currentTarget as SVGSVGElement).getBoundingClientRect()
    const px = e.clientX - r.left
    const v = x0 + ((px - pad.l) / (W - pad.l - pad.r)) * (x1 - x0)
    setHx(refX.length ? refX[nearest(refX, v)] : null)
  }
  const at = (pts: [number, number][], v: number) => { if (!pts.length) return null; const i = nearest(pts.map((p) => p[0]), v); return Math.abs(pts[i][0] - v) <= (x1 - x0) / 40 ? pts[i] : null }
  const fmtY = (v: number) => (log && v >= 1000 ? fmtNum(v, 0) : fmtNum(v, log ? (v < 10 ? 2 : 0) : yd))
  return (
    <div ref={box} className="relative w-full">
      <svg width={W} height={H} className="block" onMouseMove={onMove} onMouseLeave={() => setHx(null)}>
        {hzones.map((z, i) => <rect key={'z' + i} x={pad.l} width={W - pad.l - pad.r} y={Y(Math.min(z.to, log ? y1 : y1))} height={Math.max(0, Y(Math.max(z.from, log ? y0 : y0)) - Y(Math.min(z.to, y1)))} fill={z.color} />)}
        {regions.map((rg, i) => { const a = Math.max(x0, toNum(rg.start)), b = Math.min(x1, toNum(rg.end)); return b > a ? <rect key={'r' + i} x={X(a)} width={Math.max(1, X(b) - X(a))} y={pad.t} height={H - pad.t - pad.b} fill={rg.color || 'rgb(var(--faint) / .22)'} /> : null })}
        {yt.map((t) => (
          <g key={'y' + t}>
            <line x1={pad.l} x2={W - pad.r} y1={Y(t)} y2={Y(t)} stroke="rgb(var(--line))" />
            <text x={pad.l - 6} y={Y(t) + 3} textAnchor="end" fontSize={10} fill="rgb(var(--faint))" style={{ fontVariantNumeric: 'tabular-nums' }}>{fmtY(t)}</text>
          </g>
        ))}
        {xt.map((t) => <text key={'x' + t.v} x={X(t.v)} y={H - (xLabel ? 20 : 6)} textAnchor="middle" fontSize={10} fill="rgb(var(--faint))">{t.l}</text>)}
        {xLabel && <text x={(pad.l + W - pad.r) / 2} y={H - 4} textAnchor="middle" fontSize={10} fill="rgb(var(--faint))">{xLabel}</text>}
        {yLabel && <text transform={`translate(11 ${(pad.t + H - pad.b) / 2}) rotate(-90)`} textAnchor="middle" fontSize={10} fill="rgb(var(--faint))">{yLabel}</text>}
        {bandP.map((b, i) => {
          if (!b.lo.length || !b.up.length) return null
          const d = b.up.map((p, k) => `${k ? 'L' : 'M'}${X(p[0])},${Y(p[1])}`).join('') + [...b.lo].reverse().map((p) => `L${X(p[0])},${Y(p[1])}`).join('') + 'Z'
          return <path key={'b' + i} d={d} fill={b.color} stroke="none" />
        })}
        {hlines.map((h, i) => (
          <g key={'h' + i}>
            <line x1={pad.l} x2={W - pad.r} y1={Y(h.y)} y2={Y(h.y)} stroke={h.color || 'rgb(var(--faint))'} strokeDasharray={h.dashed === false ? undefined : '4 3'} />
            {h.label && <text x={W - pad.r - 4} y={Y(h.y) - 3} textAnchor="end" fontSize={9} fill={h.color || 'rgb(var(--faint))'}>{h.label}</text>}
          </g>
        ))}
        {prep.map((s, si) => {
          if (!s.pts.length) return null
          const d = s.pts.map((p, k) => `${k ? 'L' : 'M'}${X(p[0]).toFixed(1)},${Y(p[1]).toFixed(1)}`).join('')
          return (
            <g key={'s' + si}>
              {s.area && <path d={`${d}L${X(s.pts[s.pts.length - 1][0])},${Y(log ? y0 : Math.max(y0, Math.min(0, y1)))}L${X(s.pts[0][0])},${Y(log ? y0 : Math.max(y0, Math.min(0, y1)))}Z`} fill={s.color} opacity={0.18} />}
              <path d={d} fill="none" stroke={s.color} strokeWidth={s.width ?? 1.8} strokeDasharray={s.dashed ? '5 4' : undefined} strokeLinejoin="round" />
            </g>
          )
        })}
        {endLabels && prep.map((s, si) => {
          const p = s.pts[s.pts.length - 1]
          return p ? <text key={'e' + si} x={X(p[0]) + 5} y={Y(p[1]) + 3} fontSize={10} fontWeight={600} fill={s.color}>{s.name} {fmtNum(p[1], digits)}</text> : null
        })}
        {hx != null && <line x1={X(hx)} x2={X(hx)} y1={pad.t} y2={H - pad.b} stroke="rgb(var(--faint))" strokeDasharray="3 3" />}
        {hx != null && prep.map((s, si) => { const p = at(s.pts, hx); return p ? <circle key={'c' + si} cx={X(p[0])} cy={Y(p[1])} r={3.5} fill={s.color} stroke="rgb(var(--panel))" strokeWidth={2} /> : null })}
      </svg>
      {hx != null && (
        <div className="pointer-events-none absolute top-1 z-10 rounded-md border border-line bg-panel/95 px-2 py-1 text-2xs shadow-lg"
          style={{ left: Math.min(W - 190, Math.max(0, X(hx) + 12)) }}>
          <div className="text-faint">{fmtX(hx, xType, intraday)}</div>
          {prep.map((s, si) => { const p = at(s.pts, hx); return p ? (
            <div key={si} className="flex items-center gap-1.5">
              <span className="h-0.5 w-3 rounded" style={{ background: s.color }} />
              <span className="text-mute">{s.name}</span>
              <span className="num ml-auto pl-2 font-medium text-ink">{fmtNum(p[1], digits)}{unit}</span>
            </div>) : null })}
        </div>
      )}
      {legend && series.length > 1 && (
        <div className="mt-1 flex flex-wrap gap-3 px-1 text-2xs text-mute">
          {series.map((s, i) => <span key={i} className="inline-flex items-center gap-1.5"><span className="inline-block h-0.5 w-3.5 rounded" style={{ background: s.color }} />{s.name}</span>)}
        </div>
      )}
    </div>
  )
}

/* ------------------------------------------------------------------ vertical bar chart */

export interface BarSeries { name: string; values: (number | null)[]; color?: string }

export function BarChart({ categories, series, height = 220, unit = '%', digits = 1, signColor = true, labels = true, highlight, yLabel, stacked = false, refLine, invert = false }: {
  categories: string[]; series: BarSeries[]; height?: number; unit?: string; digits?: number; signColor?: boolean; labels?: boolean
  highlight?: number; yLabel?: string; stacked?: boolean; refLine?: number; invert?: boolean
}) {
  const [box, W] = useWidth()
  const [hv, setHv] = useState<number | null>(null)
  const H = height
  const pad = { l: yLabel ? 58 : 46, r: 10, t: labels ? 16 : 8, b: categories.some((c) => c.length > 4) && categories.length > 8 ? 38 : 22 }
  const vals = series.flatMap((s) => s.values).filter((v): v is number => v != null && Number.isFinite(v))
  if (!vals.length) return <div ref={box} className="flex items-center justify-center text-2xs text-faint" style={{ height }}>No data</div>
  let y0 = Math.min(0, ...vals), y1 = Math.max(0, ...vals, refLine ?? 0)
  const p = (y1 - y0) * 0.1 || 1
  y1 += p; if (y0 < 0) y0 -= p
  const Y = (v: number) => pad.t + (1 - (v - y0) / (y1 - y0)) * (H - pad.t - pad.b)
  const cw = (W - pad.l - pad.r) / categories.length
  const groups = stacked ? 1 : series.length
  const bw = Math.max(2, (cw * 0.78) / groups)
  const ticks = niceTicks(y0, y1, 4)
  const rot = pad.b > 30
  return (
    <div ref={box} className="relative w-full">
      <svg width={W} height={H} className="block" onMouseLeave={() => setHv(null)}>
        {ticks.map((t) => (
          <g key={t}>
            <line x1={pad.l} x2={W - pad.r} y1={Y(t)} y2={Y(t)} stroke="rgb(var(--line))" />
            <text x={pad.l - 6} y={Y(t) + 3} textAnchor="end" fontSize={10} fill="rgb(var(--faint))">{fmtNum(t, Math.abs(y1 - y0) < 5 ? 1 : 0)}{unit === '%' ? '%' : ''}</text>
          </g>
        ))}
        <line x1={pad.l} x2={W - pad.r} y1={Y(0)} y2={Y(0)} stroke="rgb(var(--faint))" />
        {refLine != null && <line x1={pad.l} x2={W - pad.r} y1={Y(refLine)} y2={Y(refLine)} stroke="rgb(var(--faint))" strokeDasharray="4 3" />}
        {yLabel && <text transform={`translate(11 ${(pad.t + H - pad.b) / 2}) rotate(-90)`} textAnchor="middle" fontSize={10} fill="rgb(var(--faint))">{yLabel}</text>}
        {categories.map((c, i) => (
          <g key={c + i} onMouseEnter={() => setHv(i)}>
            <rect x={pad.l + i * cw} y={pad.t} width={cw} height={H - pad.t - pad.b} fill={hv === i ? 'rgb(var(--line) / .35)' : 'transparent'} />
            {series.map((s, si) => {
              const v = s.values[i]
              if (v == null) return null
              const x = pad.l + i * cw + (cw - bw * groups) / 2 + (stacked ? 0 : si * bw)
              const col = s.color || (signColor ? ((v >= 0) !== invert ? 'rgb(var(--up))' : 'rgb(var(--down))') : SER(si))
              return (
                <g key={si}>
                  <rect x={x} y={Math.min(Y(v), Y(0))} width={bw - 1} height={Math.max(1, Math.abs(Y(v) - Y(0)))} fill={col} opacity={0.85} rx={2}
                    stroke={highlight === i ? 'rgb(var(--warn))' : 'none'} strokeWidth={highlight === i ? 2 : 0} />
                  {labels && <text x={x + bw / 2} y={v >= 0 ? Y(v) - 3 : Y(v) + 10} textAnchor="middle" fontSize={9} fill="rgb(var(--mute))">{(v > 0 ? '+' : '') + fmtNum(v, digits)}{unit}</text>}
                </g>
              )
            })}
            <text x={pad.l + i * cw + cw / 2} y={H - (rot ? 22 : 6)} textAnchor={rot ? 'end' : 'middle'} fontSize={10} fill="rgb(var(--faint))"
              transform={rot ? `rotate(-45 ${pad.l + i * cw + cw / 2} ${H - 22})` : undefined}>{c}</text>
          </g>
        ))}
      </svg>
      {hv != null && (
        <div className="pointer-events-none absolute top-1 z-10 rounded-md border border-line bg-panel/95 px-2 py-1 text-2xs shadow-lg" style={{ left: Math.min(W - 170, pad.l + hv * cw + cw) }}>
          <div className="font-medium text-ink">{categories[hv]}</div>
          {series.map((s, si) => <div key={si} className="flex gap-2"><span className="text-mute">{s.name}</span><span className="num ml-auto">{s.values[hv] == null ? '—' : fmtNum(s.values[hv] as number, digits) + unit}</span></div>)}
        </div>
      )}
      {series.length > 1 && (
        <div className="mt-1 flex flex-wrap gap-3 px-1 text-2xs text-mute">
          {series.map((s, i) => <span key={i} className="inline-flex items-center gap-1.5"><span className="inline-block h-2 w-2.5 rounded-sm" style={{ background: s.color || SER(i) }} />{s.name}</span>)}
        </div>
      )}
    </div>
  )
}

/* ------------------------------------------------------------------ heat colour (green / red, neutral grey near zero) */

export function heat(v: number | null | undefined, scale = 1): React.CSSProperties {
  if (v == null || !Number.isFinite(v)) return { background: 'rgb(var(--line) / .35)' }
  const a = Math.min(1, Math.abs(v) / scale)
  if (a < 0.08) return { background: 'rgb(var(--line) / .45)' }
  return { background: v >= 0 ? `rgb(var(--up) / ${(0.14 + a * 0.66).toFixed(2)})` : `rgb(var(--down) / ${(0.14 + a * 0.66).toFixed(2)})` }
}

/* ------------------------------------------------------------------ business-cycle clock */

export const PHASE_COLOR: Record<string, string> = {
  Recovery: 'rgb(56 189 248)', Expansion: 'rgb(34 197 110)', 'Late cycle': 'rgb(234 179 8)', Contraction: 'rgb(244 70 80)',
}

export function CycleClock({ points, height = 320 }: { points: { m: string; x: number; y: number; phase: string }[]; height?: number }) {
  const [box, W] = useWidth()
  const H = height
  const pad = { l: 50, r: 14, t: 12, b: 34 }
  if (!points.length) return <div ref={box} className="text-2xs text-faint">No data</div>
  const lim = Math.max(1.5, ...points.map((p) => Math.max(Math.abs(p.x), Math.abs(p.y)))) * 1.08
  const X = (v: number) => pad.l + ((v + lim) / (2 * lim)) * (W - pad.l - pad.r)
  const Y = (v: number) => pad.t + (1 - (v + lim) / (2 * lim)) * (H - pad.t - pad.b)
  const ticks = niceTicks(-lim, lim, 6)
  const q = [
    { n: 'RECOVERY', x: -lim, y: lim, c: 'rgb(56 189 248 / .10)' }, { n: 'EXPANSION', x: 0, y: lim, c: 'rgb(34 197 110 / .10)' },
    { n: 'CONTRACTION', x: -lim, y: 0, c: 'rgb(244 70 80 / .10)' }, { n: 'LATE CYCLE', x: 0, y: 0, c: 'rgb(234 179 8 / .10)' },
  ]
  const last = points[points.length - 1]
  return (
    <div ref={box} className="w-full">
      <svg width={W} height={H} className="block">
        {q.map((z) => <rect key={z.n} x={X(z.x)} y={Y(z.y)} width={X(z.x + lim) - X(z.x)} height={Y(z.y - lim) - Y(z.y)} fill={z.c} />)}
        {q.map((z) => <text key={z.n + 't'} x={X(z.x + lim / 2)} y={z.y > 0 ? Y(z.y) + 16 : Y(z.y - lim) - 8} textAnchor="middle" fontSize={11} fontWeight={700} fill="rgb(var(--mute))">{z.n}</text>)}
        {ticks.map((t) => (
          <g key={t}>
            <line x1={X(t)} x2={X(t)} y1={pad.t} y2={H - pad.b} stroke="rgb(var(--line))" />
            <line x1={pad.l} x2={W - pad.r} y1={Y(t)} y2={Y(t)} stroke="rgb(var(--line))" />
            <text x={X(t)} y={H - pad.b + 13} textAnchor="middle" fontSize={9} fill="rgb(var(--faint))">{fmtNum(t, 1)}</text>
            <text x={pad.l - 5} y={Y(t) + 3} textAnchor="end" fontSize={9} fill="rgb(var(--faint))">{fmtNum(t, 1)}</text>
          </g>
        ))}
        <line x1={X(0)} x2={X(0)} y1={pad.t} y2={H - pad.b} stroke="rgb(var(--faint))" />
        <line x1={pad.l} x2={W - pad.r} y1={Y(0)} y2={Y(0)} stroke="rgb(var(--faint))" />
        <text x={(pad.l + W - pad.r) / 2} y={H - 4} textAnchor="middle" fontSize={10} fill="rgb(var(--faint))">activity level vs trend (σ, coincident composite) →</text>
        <text transform={`translate(11 ${(pad.t + H - pad.b) / 2}) rotate(-90)`} textAnchor="middle" fontSize={10} fill="rgb(var(--faint))">momentum (leading composite, σ) →</text>
        <path d={points.map((p, i) => `${i ? 'L' : 'M'}${X(p.x)},${Y(p.y)}`).join('')} fill="none" stroke="rgb(var(--mute))" strokeWidth={1.2} />
        {points.map((p, i) => <circle key={p.m} cx={X(p.x)} cy={Y(p.y)} r={i === points.length - 1 ? 0 : 3} fill={PHASE_COLOR[p.phase]}><title>{p.m} · {p.phase} · x {p.x.toFixed(2)} · y {p.y.toFixed(2)}</title></circle>)}
        <rect x={X(last.x) - 6} y={Y(last.y) - 6} width={12} height={12} transform={`rotate(45 ${X(last.x)} ${Y(last.y)})`} fill="white" stroke="rgb(var(--ink))" />
        <text x={X(last.x) + 10} y={Y(last.y) + 4} fontSize={11} fontWeight={700} fill="rgb(var(--ink))">{last.m.slice(5)}/{last.m.slice(0, 4)}</text>
      </svg>
    </div>
  )
}

export function PhaseStrip({ items, height = 18 }: { items: { m: string; phase: string }[]; height?: number }) {
  const [box, W] = useWidth()
  if (!items.length) return <div ref={box} />
  const w = (W - 58 - 14) / items.length
  return (
    <div ref={box} className="w-full">
      <svg width={W} height={height} className="block">
        {items.map((it, i) => <rect key={it.m} x={58 + i * w} y={0} width={Math.max(w, 0.6) + 0.4} height={height} fill={PHASE_COLOR[it.phase]}><title>{it.m} · {it.phase}</title></rect>)}
      </svg>
    </div>
  )
}

export function Legend({ items }: { items: { label: string; color: string; kind?: 'line' | 'box' }[] }) {
  return (
    <div className="flex flex-wrap gap-3 text-2xs text-mute">
      {items.map((i) => <span key={i.label} className="inline-flex items-center gap-1.5"><span className={i.kind === 'line' ? 'inline-block h-0.5 w-3.5 rounded' : 'inline-block h-2.5 w-2.5 rounded-sm'} style={{ background: i.color }} />{i.label}</span>)}
    </div>
  )
}

export function KPI({ label, value, sub, tone }: { label: string; value: React.ReactNode; sub?: React.ReactNode; tone?: 'up' | 'down' | 'warn' | 'flat' }) {
  const c = tone === 'up' ? 'text-up' : tone === 'down' ? 'text-down' : tone === 'warn' ? 'text-warn' : 'text-mute'
  return (
    <div className="panel min-w-0 px-3 py-2">
      <div className="truncate text-2xs uppercase tracking-wider text-faint">{label}</div>
      <div className="num mt-0.5 truncate text-[15px] font-semibold">{value}</div>
      {sub && <div className={`text-2xs ${c}`}>{sub}</div>}
    </div>
  )
}

/** Keep points on or after a cut-off date. */
export function since<T extends [X, any]>(pts: T[], years: number | null): T[] {
  if (!years) return pts
  const cut = Date.now() - years * 365.25 * 86400000
  return pts.filter((p) => toNum(p[0]) >= cut)
}
