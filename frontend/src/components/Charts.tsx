import React, { useMemo, useRef, useState } from 'react'
import { fmtDate, fmtNum, fmtPct } from '../lib/format'

/* ------------------------------------------------------------------ generic time-series line chart (SVG) */

export interface LineSeriesDef { name: string; color: string; points: { t: string; v: number }[]; dashed?: boolean; width?: number }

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

export function LineChart({ series, height = 220, unit = '', digits = 2, zeroLine = false, bars = false, yLabel }: {
  series: LineSeriesDef[]; height?: number; unit?: string; digits?: number; zeroLine?: boolean; bars?: boolean; yLabel?: string
}) {
  const ref = useRef<SVGSVGElement>(null)
  const [hover, setHover] = useState<number | null>(null)
  const W = 800
  const H = height
  const pad = { l: 48, r: 14, t: 10, b: 22 }
  const all = series.flatMap((s) => s.points)
  const times = useMemo(() => Array.from(new Set(all.map((p) => p.t))).sort(), [series])
  const tIndex = useMemo(() => new Map(times.map((t, i) => [t, i])), [times])
  if (!all.length) return <div className="flex items-center justify-center text-2xs text-faint" style={{ height }}>No data</div>
  let min = Math.min(...all.map((p) => p.v))
  let max = Math.max(...all.map((p) => p.v))
  if (zeroLine || bars) { min = Math.min(min, 0); max = Math.max(max, 0) }
  const padY = (max - min) * 0.08 || 1
  min -= padY
  max += padY
  const x = (i: number) => pad.l + (times.length <= 1 ? 0 : (i / (times.length - 1)) * (W - pad.l - pad.r))
  const y = (v: number) => pad.t + (1 - (v - min) / (max - min)) * (H - pad.t - pad.b)
  const ticks = niceTicks(min, max, 4)
  const xt = [0, Math.floor(times.length / 3), Math.floor((2 * times.length) / 3), times.length - 1].filter((v, i, a) => a.indexOf(v) === i && v >= 0)
  const bw = Math.max(1, ((W - pad.l - pad.r) / Math.max(times.length, 1)) * 0.7)

  const onMove = (e: React.MouseEvent) => {
    const svg = ref.current
    if (!svg) return
    const r = svg.getBoundingClientRect()
    const px = ((e.clientX - r.left) / r.width) * W
    const i = Math.round(((px - pad.l) / (W - pad.l - pad.r)) * (times.length - 1))
    setHover(Math.max(0, Math.min(times.length - 1, i)))
  }
  const hv = hover != null ? times[hover] : null
  return (
    <div className="relative w-full">
      <svg ref={ref} viewBox={`0 0 ${W} ${H}`} className="w-full" style={{ height }} preserveAspectRatio="none" onMouseMove={onMove} onMouseLeave={() => setHover(null)}>
        {ticks.map((t) => (
          <g key={t}>
            <line x1={pad.l} x2={W - pad.r} y1={y(t)} y2={y(t)} stroke="rgb(var(--line))" strokeWidth={1} vectorEffect="non-scaling-stroke" />
            <text x={pad.l - 6} y={y(t) + 3} textAnchor="end" fontSize={10} fill="rgb(var(--faint))" style={{ fontVariantNumeric: 'tabular-nums' }}>{fmtNum(t, Math.abs(max - min) < 2 ? 2 : Math.abs(max - min) < 20 ? 1 : 0)}</text>
          </g>
        ))}
        {(zeroLine || bars) && min < 0 && max > 0 && <line x1={pad.l} x2={W - pad.r} y1={y(0)} y2={y(0)} stroke="rgb(var(--faint))" strokeWidth={1} vectorEffect="non-scaling-stroke" />}
        {xt.map((i) => (
          <text key={i} x={x(i)} y={H - 6} textAnchor={i === 0 ? 'start' : i === times.length - 1 ? 'end' : 'middle'} fontSize={10} fill="rgb(var(--faint))">{fmtDate(times[i])}</text>
        ))}
        {series.map((s, si) => {
          if (bars) {
            return s.points.map((p) => {
              const i = tIndex.get(p.t)!
              return <rect key={p.t} x={x(i) - bw / 2} y={Math.min(y(p.v), y(0))} width={bw} height={Math.abs(y(p.v) - y(0))} fill={p.v >= 0 ? 'rgb(var(--up) / .75)' : 'rgb(var(--down) / .75)'} />
            })
          }
          const d = s.points.map((p, k) => `${k ? 'L' : 'M'}${x(tIndex.get(p.t)!)},${y(p.v)}`).join('')
          return <path key={si} d={d} fill="none" stroke={s.color} strokeWidth={s.width ?? 2} strokeDasharray={s.dashed ? '4 3' : undefined} vectorEffect="non-scaling-stroke" strokeLinejoin="round" />
        })}
        {hover != null && <line x1={x(hover)} x2={x(hover)} y1={pad.t} y2={H - pad.b} stroke="rgb(var(--faint))" strokeDasharray="3 3" vectorEffect="non-scaling-stroke" />}
        {hover != null && series.map((s, si) => {
          const p = s.points.find((pp) => pp.t === hv)
          return p ? <circle key={si} cx={x(hover)} cy={y(p.v)} r={3.5} fill={s.color} stroke="rgb(var(--panel))" strokeWidth={2} vectorEffect="non-scaling-stroke" /> : null
        })}
      </svg>
      {hover != null && hv && (
        <div className="pointer-events-none absolute top-1 rounded-md border border-line bg-panel/95 px-2 py-1 text-2xs shadow-lg"
          style={{ left: `${Math.min(70, (x(hover) / W) * 100)}%` }}>
          <div className="text-faint">{fmtDate(hv, 'long')}</div>
          {series.map((s, si) => {
            const p = s.points.find((pp) => pp.t === hv)
            return p ? (
              <div key={si} className="flex items-center gap-1.5">
                <span className="h-0.5 w-3 rounded" style={{ background: s.color }} />
                <span className="text-mute">{s.name}</span>
                <span className="num ml-auto pl-2 font-medium text-ink">{fmtNum(p.v, digits)}{unit}</span>
              </div>
            ) : null
          })}
        </div>
      )}
      {series.length > 1 && (
        <div className="mt-1 flex flex-wrap gap-3 px-1 text-2xs text-mute">
          {series.map((s, i) => (
            <span key={i} className="inline-flex items-center gap-1.5"><span className="inline-block h-0.5 w-3.5 rounded" style={{ background: s.color, opacity: s.dashed ? 0.7 : 1 }} />{s.name}</span>
          ))}
        </div>
      )}
      {yLabel && <div className="absolute left-1 top-0 text-[9px] text-faint">{yLabel}</div>}
    </div>
  )
}

/* ------------------------------------------------------------------ yield curve chart */

export interface CurveDef { name: string; color: string; date?: string; points: { tenor: number; yield: number }[]; dashed?: boolean; width?: number }

export function tenorLabel(t: number): string {
  if (t < 1 / 12 - 1e-6) return `${Math.max(1, Math.round(t * 52))}W`
  if (t < 1) return `${Math.round(t * 12)}M`
  return `${+t.toFixed(1)}Y`.replace('.0Y', 'Y')
}

export function CurveChart({ curves, height = 260 }: { curves: CurveDef[]; height?: number }) {
  const ref = useRef<SVGSVGElement>(null)
  const [hover, setHover] = useState<number | null>(null)
  const W = 800
  const H = height
  const pad = { l: 44, r: 16, t: 12, b: 26 }
  const tenors = Array.from(new Set(curves.flatMap((c) => c.points.map((p) => p.tenor)))).sort((a, b) => a - b)
  const all = curves.flatMap((c) => c.points.map((p) => p.yield))
  if (!all.length) return <div className="flex items-center justify-center text-2xs text-faint" style={{ height }}>No data</div>
  let min = Math.min(...all)
  let max = Math.max(...all)
  const py = (max - min) * 0.12 || 0.25
  min -= py
  max += py
  const sx = (t: number) => Math.sqrt(t)
  const x0 = sx(tenors[0])
  const x1 = sx(tenors[tenors.length - 1])
  const x = (t: number) => pad.l + ((sx(t) - x0) / (x1 - x0 || 1)) * (W - pad.l - pad.r)
  const y = (v: number) => pad.t + (1 - (v - min) / (max - min)) * (H - pad.t - pad.b)
  const ticks = niceTicks(min, max, 4)
  const onMove = (e: React.MouseEvent) => {
    const r = ref.current!.getBoundingClientRect()
    const px = ((e.clientX - r.left) / r.width) * W
    let best = 0
    tenors.forEach((t, i) => { if (Math.abs(x(t) - px) < Math.abs(x(tenors[best]) - px)) best = i })
    setHover(best)
  }
  const ht = hover != null ? tenors[hover] : null
  return (
    <div className="relative w-full">
      <svg ref={ref} viewBox={`0 0 ${W} ${H}`} className="w-full" style={{ height }} preserveAspectRatio="none" onMouseMove={onMove} onMouseLeave={() => setHover(null)}>
        {ticks.map((t) => (
          <g key={t}>
            <line x1={pad.l} x2={W - pad.r} y1={y(t)} y2={y(t)} stroke="rgb(var(--line))" vectorEffect="non-scaling-stroke" />
            <text x={pad.l - 6} y={y(t) + 3} textAnchor="end" fontSize={10} fill="rgb(var(--faint))">{fmtNum(t, 2)}%</text>
          </g>
        ))}
        {tenors.filter((t) => shownTenor(t, tenors, x)).map((t) => (
          <text key={t} x={x(t)} y={H - 8} textAnchor="middle" fontSize={10} fill="rgb(var(--faint))">{tenorLabel(t)}</text>
        ))}
        {curves.map((c, ci) => {
          const pts = [...c.points].sort((a, b) => a.tenor - b.tenor)
          const d = pts.map((p, k) => `${k ? 'L' : 'M'}${x(p.tenor)},${y(p.yield)}`).join('')
          return (
            <g key={ci}>
              <path d={d} fill="none" stroke={c.color} strokeWidth={c.width ?? 2} strokeDasharray={c.dashed ? '5 4' : undefined} vectorEffect="non-scaling-stroke" strokeLinejoin="round" />
              {pts.map((p) => <circle key={p.tenor} cx={x(p.tenor)} cy={y(p.yield)} r={ci === 0 ? 3 : 2} fill={c.color} vectorEffect="non-scaling-stroke" />)}
            </g>
          )
        })}
        {ht != null && <line x1={x(ht)} x2={x(ht)} y1={pad.t} y2={H - pad.b} stroke="rgb(var(--faint))" strokeDasharray="3 3" vectorEffect="non-scaling-stroke" />}
      </svg>
      {ht != null && (
        <div className="pointer-events-none absolute top-1 rounded-md border border-line bg-panel/95 px-2 py-1 text-2xs shadow-lg" style={{ left: `${Math.min(68, (x(ht) / W) * 100)}%` }}>
          <div className="mb-0.5 font-medium text-ink">{tenorLabel(ht)}</div>
          {curves.map((c, i) => {
            const p = c.points.find((pp) => pp.tenor === ht)
            const cur = curves[0].points.find((pp) => pp.tenor === ht)
            return p ? (
              <div key={i} className="flex items-center gap-1.5">
                <span className="h-0.5 w-3 rounded" style={{ background: c.color }} />
                <span className="text-mute">{c.name}</span>
                <span className="num ml-auto pl-2 text-ink">{fmtNum(p.yield, 3)}%</span>
                {i > 0 && cur && <span className="num text-faint">({((cur.yield - p.yield) * 100 >= 0 ? '+' : '') + ((cur.yield - p.yield) * 100).toFixed(1)}bp)</span>}
              </div>
            ) : null
          })}
        </div>
      )}
      <div className="mt-1 flex flex-wrap gap-3 px-1 text-2xs text-mute">
        {curves.map((c, i) => (
          <span key={i} className="inline-flex items-center gap-1.5">
            <span className="inline-block h-0.5 w-3.5 rounded" style={{ background: c.color }} />{c.name}{c.date ? ` · ${fmtDate(c.date)}` : ''}
          </span>
        ))}
      </div>
    </div>
  )
}

function shownTenor(t: number, tenors: number[], x: (t: number) => number): boolean {
  // greedy left-to-right label placement: a label is shown if it is >= 30 units from the previous shown one
  let last = -Infinity
  for (const u of tenors) {
    const ok = x(u) - last >= 30
    if (ok) last = x(u)
    if (u === t) return ok
  }
  return false
}

/* ------------------------------------------------------------------ horizontal bar list (performance) */

export function BarList({ items, digits = 2, suffix = '%', onClick }: { items: { label: React.ReactNode; value: number | null; key: string; sub?: React.ReactNode }[]; digits?: number; suffix?: string; onClick?: (k: string) => void }) {
  const vals = items.map((i) => Math.abs(i.value ?? 0))
  const mx = Math.max(...vals, 0.0001)
  return (
    <div className="space-y-1">
      {items.map((it) => {
        const v = it.value ?? 0
        const w = (Math.abs(v) / mx) * 50
        return (
          <div key={it.key} className={`grid grid-cols-[minmax(90px,1.2fr)_2fr_64px] items-center gap-2 rounded px-1 py-0.5 text-xs ${onClick ? 'cursor-pointer hover:bg-panel2' : ''}`} onClick={() => onClick?.(it.key)}>
            <div className="truncate text-mute">{it.label}</div>
            <div className="relative h-3.5">
              <div className="absolute left-1/2 top-0 h-full w-px bg-line" />
              {it.value != null && (
                <div className={`absolute top-0.5 h-2.5 rounded-sm ${v >= 0 ? 'bg-up/80' : 'bg-down/80'}`}
                  style={v >= 0 ? { left: '50%', width: `${w}%` } : { right: '50%', width: `${w}%` }} />
              )}
            </div>
            <div className={`num text-right ${v > 0 ? 'text-up' : v < 0 ? 'text-down' : 'text-flat'}`}>{it.value == null ? '—' : (suffix === '%' ? fmtPct(v, digits) : `${v > 0 ? '+' : ''}${fmtNum(v, digits)}${suffix}`)}</div>
          </div>
        )
      })}
    </div>
  )
}

/* ------------------------------------------------------------------ heat cell colour */

export function heatColor(v: number | null | undefined, scale = 1): string {
  if (v == null || !Number.isFinite(v)) return 'rgb(var(--line) / .35)'
  const a = Math.min(1, Math.abs(v) / scale)
  const alpha = 0.12 + a * 0.68
  return v >= 0 ? `rgb(var(--up) / ${alpha.toFixed(2)})` : `rgb(var(--down) / ${alpha.toFixed(2)})`
}
