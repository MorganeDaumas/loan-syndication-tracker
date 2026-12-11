import type { Quote } from './types'

export function decimalsFor(q: Partial<Quote> | null | undefined, value?: number | null): number {
  const v = Math.abs(value ?? q?.price ?? 0)
  const ac = q?.asset_class
  const sym = q?.symbol || ''
  if (ac === 'fx' || sym.endsWith('=X')) {
    if (sym.startsWith('DX-')) return 3
    return v >= 20 ? 3 : 5
  }
  if (ac === 'rate' || ['^TNX', '^FVX', '^TYX', '^IRX', '2YY=F'].includes(sym)) return 3
  if (ac === 'crypto') return v >= 1000 ? 2 : v >= 1 ? 3 : v >= 0.01 ? 5 : 7
  if (q?.price_hint != null && q.price_hint >= 0 && q.price_hint <= 6) return Math.max(q.price_hint, v < 10 ? 3 : 2)
  if (v >= 1000) return 2
  if (v >= 1) return 2
  return 4
}

const nfCache = new Map<number, Intl.NumberFormat>()
function nf(d: number) {
  let f = nfCache.get(d)
  if (!f) {
    f = new Intl.NumberFormat('en-US', { minimumFractionDigits: d, maximumFractionDigits: d })
    nfCache.set(d, f)
  }
  return f
}

export function fmtNum(v: number | null | undefined, d = 2): string {
  if (v == null || !Number.isFinite(v)) return '—'
  return nf(d).format(v)
}

export function fmtPrice(q: Partial<Quote> | null | undefined, v?: number | null): string {
  const val = v === undefined ? q?.price : v
  if (val == null || !Number.isFinite(val)) return '—'
  return fmtNum(val, decimalsFor(q, val))
}

export function fmtSigned(v: number | null | undefined, d = 2, suffix = ''): string {
  if (v == null || !Number.isFinite(v)) return '—'
  const s = nf(d).format(Math.abs(v))
  if (Math.abs(v) < Math.pow(10, -d) / 2) return `0${d ? '.' + '0'.repeat(d) : ''}${suffix}`
  return `${v > 0 ? '+' : '−'}${s}${suffix}`
}

export function fmtPct(v: number | null | undefined, d = 2) {
  return fmtSigned(v, d, '%')
}

export function fmtBig(v: number | null | undefined, d = 2): string {
  if (v == null || !Number.isFinite(v)) return '—'
  const a = Math.abs(v)
  if (a >= 1e12) return `${(v / 1e12).toFixed(d)}T`
  if (a >= 1e9) return `${(v / 1e9).toFixed(d)}B`
  if (a >= 1e6) return `${(v / 1e6).toFixed(d)}M`
  if (a >= 1e3) return `${(v / 1e3).toFixed(1)}K`
  return v.toFixed(0)
}

export function dir(v: number | null | undefined): 'up' | 'down' | 'flat' {
  if (v == null || !Number.isFinite(v) || Math.abs(v) < 1e-9) return 'flat'
  return v > 0 ? 'up' : 'down'
}

export function dirClass(v: number | null | undefined): string {
  const d = dir(v)
  return d === 'up' ? 'text-up' : d === 'down' ? 'text-down' : 'text-flat'
}

export function arrow(v: number | null | undefined): string {
  const d = dir(v)
  return d === 'up' ? '▲' : d === 'down' ? '▼' : '■'
}

const tzLocal = Intl.DateTimeFormat().resolvedOptions().timeZone

export function fmtTime(ts: number | null | undefined, opts: { seconds?: boolean; date?: 'auto' | 'always' | 'never' } = {}): string {
  if (!ts) return '—'
  const d = new Date(ts * 1000)
  const now = new Date()
  const sameDay = d.toDateString() === now.toDateString()
  const time = d.toLocaleTimeString('en-GB', { hour: '2-digit', minute: '2-digit', second: opts.seconds ? '2-digit' : undefined })
  const showDate = opts.date === 'always' || (opts.date !== 'never' && !sameDay)
  if (!showDate) return time
  const date = d.toLocaleDateString('en-GB', { day: '2-digit', month: 'short' })
  return `${date} ${time}`
}

export function fmtDate(s: string | number | null | undefined, style: 'short' | 'long' | 'month' = 'short'): string {
  if (s == null) return '—'
  const d = typeof s === 'number' ? new Date(s * 1000) : new Date(s.length === 10 ? s + 'T12:00:00' : s)
  if (isNaN(d.getTime())) return String(s)
  if (style === 'month') return d.toLocaleDateString('en-GB', { month: 'short', year: 'numeric' })
  if (style === 'long') return d.toLocaleDateString('en-GB', { weekday: 'short', day: '2-digit', month: 'short', year: 'numeric' })
  return d.toLocaleDateString('en-GB', { day: '2-digit', month: 'short', year: '2-digit' })
}

export function ago(ts: number | null | undefined): string {
  if (!ts) return 'never'
  const s = Math.max(0, Date.now() / 1000 - ts)
  if (s < 60) return `${Math.round(s)}s ago`
  if (s < 3600) return `${Math.round(s / 60)}m ago`
  if (s < 86400) return `${Math.round(s / 3600)}h ago`
  return `${Math.round(s / 86400)}d ago`
}

export function localTz() {
  return tzLocal
}

export function periodLabel(dateStr: string, freq: string): string {
  if (!dateStr) return '—'
  const d = new Date(dateStr + 'T12:00:00')
  if (freq === 'Quarterly') return `Q${Math.floor(d.getMonth() / 3) + 1} ${d.getFullYear()}`
  if (freq === 'Monthly') return d.toLocaleDateString('en-GB', { month: 'short', year: 'numeric' })
  return d.toLocaleDateString('en-GB', { day: '2-digit', month: 'short', year: 'numeric' })
}

export const FLAG: Record<string, string> = {
  US: '🇺🇸', EU: '🇪🇺', EA: '🇪🇺', FR: '🇫🇷', DE: '🇩🇪', GB: '🇬🇧', ES: '🇪🇸', IT: '🇮🇹', CH: '🇨🇭', NL: '🇳🇱',
  JP: '🇯🇵', HK: '🇭🇰', CN: '🇨🇳', KR: '🇰🇷', IN: '🇮🇳', AU: '🇦🇺', TW: '🇹🇼', BR: '🇧🇷', MX: '🇲🇽', TR: '🇹🇷',
  ID: '🇮🇩', AR: '🇦🇷', SA: '🇸🇦', WORLD: '🌐', EM: '🌏', CA: '🇨🇦', NZ: '🇳🇿', Global: '🌐', All: '🌐',
  BE: '🇧🇪', AT: '🇦🇹', PT: '🇵🇹', GR: '🇬🇷', IE: '🇮🇪', FI: '🇫🇮', ZA: '🇿🇦', PL: '🇵🇱',
}

export const CCY_FLAG: Record<string, string> = {
  USD: '🇺🇸', EUR: '🇪🇺', GBP: '🇬🇧', JPY: '🇯🇵', CHF: '🇨🇭', AUD: '🇦🇺', CAD: '🇨🇦', NZD: '🇳🇿', CNY: '🇨🇳',
  CNH: '🇨🇳', INR: '🇮🇳', BRL: '🇧🇷', MXN: '🇲🇽', ZAR: '🇿🇦', TRY: '🇹🇷', PLN: '🇵🇱', HUF: '🇭🇺', CZK: '🇨🇿',
  NOK: '🇳🇴', SEK: '🇸🇪', KRW: '🇰🇷', SGD: '🇸🇬', HKD: '🇭🇰', All: '🌐',
}

export function seriesColor(i: number): string {
  return `var(--series-${(i % 8) + 1})`
}

export function cssVar(name: string): string {
  return getComputedStyle(document.documentElement).getPropertyValue(name).trim()
}

export function rgbVar(name: string, alpha = 1): string {
  const v = cssVar(name)
  return alpha === 1 ? `rgb(${v.split(' ').join(',')})` : `rgba(${v.split(' ').join(',')},${alpha})`
}
