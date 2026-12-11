export interface QuoteStatus {
  kind: 'realtime' | 'delayed' | 'closed' | 'unknown' | 'eod'
  label: string
  delay_min?: number | null
  source_name?: string | null
  market_state?: string | null
  market_open?: boolean
  closed?: boolean
}

export interface Quote {
  symbol: string
  name: string
  long_name?: string
  asset_class?: string
  quote_type?: string
  price: number | null
  change: number | null
  change_pct: number | null
  prev_close: number | null
  open?: number | null
  high?: number | null
  low?: number | null
  volume?: number | null
  avg_volume?: number | null
  w52_high?: number | null
  w52_low?: number | null
  bid?: number | null
  ask?: number | null
  market_cap?: number | null
  market_cap_usd?: number | null
  pe?: number | null
  forward_pe?: number | null
  eps?: number | null
  div_yield?: number | null
  currency?: string | null
  exchange?: string | null
  tz?: string | null
  tz_name?: string | null
  ts?: number | null
  price_hint?: number | null
  pre_price?: number | null
  pre_change_pct?: number | null
  post_price?: number | null
  post_change_pct?: number | null
  fifty_day_avg?: number | null
  two_hundred_day_avg?: number | null
  status?: QuoteStatus
  provider?: string
  sector?: string
  region?: string
  group?: string
  unit?: string
  note?: string
  pair?: string
  pip?: number
  change_pips?: number
  country?: string
  short?: string
  tenor?: number
  proxy_note?: string
  streamed?: boolean
}

export interface Envelope<T> {
  data: T | null
  fetched_at: number | null
  stale: boolean
  error: string | null
  source?: string
  source_url?: string
  frequency?: string
  status?: string
  note?: string
  [k: string]: unknown
}

export type Pt = [string, number]

export interface CurveSnap { date: string; points: { tenor: number; yield: number }[] }
export interface CurveData {
  snapshots: Record<'current' | 'prev_day' | 'prev_month' | 'prev_year', CurveSnap>
  series: Record<string, Pt[]>
}
