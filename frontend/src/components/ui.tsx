import { AlertTriangle, ExternalLink, Info, RefreshCw } from 'lucide-react'
import React from 'react'
import { ago, arrow, dirClass, fmtPct, fmtPrice, fmtSigned, fmtTime } from '../lib/format'
import type { Quote, QuoteStatus } from '../lib/types'
import { useFlash, useQuote } from '../store/quotes'

export function Panel({ title, right, children, className = '', footer, bodyClass = '', id }: {
  title?: React.ReactNode; right?: React.ReactNode; children: React.ReactNode; className?: string
  footer?: React.ReactNode; bodyClass?: string; id?: string
}) {
  return (
    <section id={id} className={`panel flex flex-col min-w-0 fade-in ${className}`}>
      {(title || right) && (
        <div className="panel-head">
          <div className="panel-title truncate">{title}</div>
          <div className="flex items-center gap-1.5 shrink-0">{right}</div>
        </div>
      )}
      <div className={`flex-1 min-h-0 ${bodyClass}`}>{children}</div>
      {footer && <div className="border-t border-line/70 px-3.5 py-1.5 text-2xs text-faint">{footer}</div>}
    </section>
  )
}

export function Change({ value, pct, digits = 2, className = '', showArrow = true, suffix = '' }: {
  value?: number | null; pct?: number | null; digits?: number; className?: string; showArrow?: boolean; suffix?: string
}) {
  const ref = pct ?? value
  return (
    <span className={`num ${dirClass(ref)} ${className}`}>
      {showArrow && <span className="mr-0.5 text-[9px] align-[1px]">{arrow(ref)}</span>}
      {value !== undefined && fmtSigned(value, digits, suffix)}
      {value !== undefined && pct !== undefined && ' '}
      {pct !== undefined && (value !== undefined ? <span className="opacity-90">({fmtPct(pct)})</span> : fmtPct(pct))}
    </span>
  )
}

export function Pct({ v, d = 2, arrowOn = true, className = '' }: { v: number | null | undefined; d?: number; arrowOn?: boolean; className?: string }) {
  return (
    <span className={`num ${dirClass(v)} ${className}`}>
      {arrowOn && <span className="mr-0.5 text-[9px] align-[1px]">{arrow(v)}</span>}
      {fmtPct(v, d)}
    </span>
  )
}

export function Bp({ v, d = 1, className = '' }: { v: number | null | undefined; d?: number; className?: string }) {
  return (
    <span className={`num ${dirClass(v)} ${className}`}>
      <span className="mr-0.5 text-[9px] align-[1px]">{arrow(v)}</span>
      {fmtSigned(v, d)} bp
    </span>
  )
}

/** Live price cell with flash on change. */
export function LivePrice({ symbol, fallback, className = '' }: { symbol: string; fallback?: Quote | null; className?: string }) {
  const q = useQuote(symbol, fallback)
  const flash = useFlash(symbol)
  return <span className={`num rounded px-0.5 ${flash} ${className}`}>{fmtPrice(q)}</span>
}

export function StatusBadge({ status, compact = false }: { status?: QuoteStatus | null; compact?: boolean }) {
  if (!status) return null
  const k = status.kind
  const color = k === 'realtime' ? 'text-accent border-accent/40' : k === 'delayed' ? 'text-warn border-warn/40' : 'text-flat border-line'
  const label = compact
    ? k === 'realtime' ? 'RT' : k === 'delayed' ? (status.delay_min ? `${status.delay_min}m` : 'DLY') : k === 'eod' ? 'EOD' : 'ND'
    : status.label
  return (
    <span title={`${status.label}${status.source_name ? ' · ' + status.source_name : ''}${status.market_state ? ' · market ' + status.market_state.toLowerCase() : ''}`}
      className={`inline-flex items-center gap-1 rounded border px-1 py-px text-[9px] font-semibold uppercase tracking-wide ${color}`}>
      {k === 'realtime' && <span className="live-dot inline-block h-1.5 w-1.5 rounded-full bg-accent" />}
      {label}
    </span>
  )
}

export function MarketState({ q }: { q?: Quote | null }) {
  const st = q?.status?.market_state
  if (!st) return null
  const open = st === 'REGULAR'
  const label = open ? 'Open' : st === 'PRE' ? 'Pre-mkt' : st === 'POST' || st === 'POSTPOST' ? 'Closed' : 'Closed'
  return (
    <span className={`inline-flex items-center gap-1 text-2xs ${open ? 'text-up' : 'text-flat'}`}>
      <span className={`h-1.5 w-1.5 rounded-full ${open ? 'bg-up' : 'bg-flat'}`} />{label}
    </span>
  )
}

export function SourceLine({ source, status, updated, url, extra }: { source?: string; status?: string; updated?: number | null; url?: string; extra?: React.ReactNode }) {
  return (
    <div className="flex flex-wrap items-center gap-x-2 gap-y-0.5">
      {source && (
        <span>
          Source:{' '}
          {url ? <a className="hover:text-accent underline decoration-dotted" href={url} target="_blank" rel="noreferrer">{source}</a> : source}
        </span>
      )}
      {status && <span>· {status}</span>}
      {updated != null && <span title={updated ? new Date(updated * 1000).toLocaleString() : ''}>· Updated {fmtTime(updated, { seconds: true })}</span>}
      {extra}
    </div>
  )
}

export function Warning({ children, kind = 'warn' }: { children: React.ReactNode; kind?: 'warn' | 'info' | 'error' }) {
  const cls = kind === 'error' ? 'border-down/40 bg-down/5 text-down' : kind === 'info' ? 'border-accent/30 bg-accent/5 text-mute' : 'border-warn/40 bg-warn/5 text-warn'
  return (
    <div className={`flex items-start gap-2 rounded-lg border px-2.5 py-1.5 text-2xs leading-relaxed ${cls}`}>
      {kind === 'info' ? <Info size={12} className="mt-0.5 shrink-0" /> : <AlertTriangle size={12} className="mt-0.5 shrink-0" />}
      <div>{children}</div>
    </div>
  )
}

export function StaleNotice({ env }: { env?: { stale?: boolean; error?: string | null; fetched_at?: number | null; data?: unknown } | null }) {
  if (!env) return null
  if (env.error && env.data == null) return <Warning kind="error">Data source unavailable: {env.error}. No value is shown rather than an estimate.</Warning>
  if (env.stale) return <Warning>Showing last good data from {ago(env.fetched_at)} — latest refresh failed ({env.error}).</Warning>
  return null
}

export function Skeleton({ rows = 6, className = '' }: { rows?: number; className?: string }) {
  return (
    <div className={`space-y-2 p-3.5 ${className}`}>
      {Array.from({ length: rows }).map((_, i) => <div key={i} className="skeleton h-4" style={{ width: `${70 + ((i * 37) % 30)}%` }} />)}
    </div>
  )
}

export function Seg<T extends string>({ value, options, onChange, size = 'sm' }: { value: T; options: { v: T; l: string }[] | T[]; onChange: (v: T) => void; size?: 'sm' | 'md' }) {
  const opts = (options as any[]).map((o) => (typeof o === 'string' ? { v: o, l: o } : o)) as { v: T; l: string }[]
  return (
    <div className="seg">
      {opts.map((o) => (
        <button key={o.v} data-active={o.v === value} onClick={() => onChange(o.v)} className={size === 'md' ? '!px-2.5 !py-1 !text-xs' : ''}>{o.l}</button>
      ))}
    </div>
  )
}

export function Spark({ data, width = 80, height = 24, color }: { data: number[]; width?: number; height?: number; color?: string }) {
  if (!data || data.length < 2) return <span className="inline-block" style={{ width, height }} />
  const min = Math.min(...data)
  const max = Math.max(...data)
  const rng = max - min || 1
  const pts = data.map((v, i) => `${(i / (data.length - 1)) * width},${height - 2 - ((v - min) / rng) * (height - 4)}`).join(' ')
  const up = data[data.length - 1] >= data[0]
  const c = color || (up ? 'rgb(var(--up))' : 'rgb(var(--down))')
  return (
    <svg width={width} height={height} className="inline-block align-middle" aria-hidden>
      <polyline points={pts} fill="none" stroke={c} strokeWidth={1.4} strokeLinejoin="round" strokeLinecap="round" />
    </svg>
  )
}

export function RangeBar({ low, high, value, className = '' }: { low?: number | null; high?: number | null; value?: number | null; className?: string }) {
  if (low == null || high == null || value == null || high <= low) return <span className="text-faint">—</span>
  const p = Math.min(100, Math.max(0, ((value - low) / (high - low)) * 100))
  return (
    <div className={`relative h-1.5 w-full min-w-[60px] rounded-full bg-line ${className}`} title={`${low} – ${high}`}>
      <div className="absolute top-1/2 h-2.5 w-[3px] -translate-y-1/2 rounded-full bg-accent" style={{ left: `calc(${p}% - 1px)` }} />
    </div>
  )
}

export function IconBtn({ onClick, title, children, active = false }: { onClick?: () => void; title: string; children: React.ReactNode; active?: boolean }) {
  return (
    <button onClick={onClick} title={title} aria-label={title}
      className={`inline-flex h-7 w-7 items-center justify-center rounded-lg border transition-colors ${active ? 'border-accent text-accent bg-accent/10' : 'border-line text-mute hover:text-ink hover:border-accent/50'}`}>
      {children}
    </button>
  )
}

export function RefreshBtn({ onClick, updated }: { onClick: () => void; updated?: number | null }) {
  return (
    <button onClick={onClick} className="inline-flex items-center gap-1 text-2xs text-faint hover:text-ink" title="Refresh now">
      <RefreshCw size={11} /> {updated ? fmtTime(updated, { seconds: true }) : ''}
    </button>
  )
}

export function ExtLink({ href, children }: { href: string; children: React.ReactNode }) {
  return (
    <a href={href} target="_blank" rel="noreferrer" className="inline-flex items-center gap-0.5 hover:text-accent">
      {children} <ExternalLink size={10} />
    </a>
  )
}

export function PageHeader({ title, subtitle, right }: { title: string; subtitle?: React.ReactNode; right?: React.ReactNode }) {
  return (
    <div className="mb-3 flex flex-wrap items-end justify-between gap-3">
      <div>
        <h1 className="text-lg font-semibold tracking-tight">{title}</h1>
        {subtitle && <div className="mt-0.5 text-xs text-mute">{subtitle}</div>}
      </div>
      {right && <div className="flex items-center gap-2">{right}</div>}
    </div>
  )
}

export function Stat({ label, value, sub, className = '' }: { label: string; value: React.ReactNode; sub?: React.ReactNode; className?: string }) {
  return (
    <div className={`min-w-0 ${className}`}>
      <div className="text-2xs uppercase tracking-wider text-faint">{label}</div>
      <div className="num mt-0.5 truncate text-sm font-medium">{value}</div>
      {sub && <div className="text-2xs text-mute">{sub}</div>}
    </div>
  )
}
