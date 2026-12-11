import { ArrowDown, ArrowUp } from 'lucide-react'
import React, { useMemo, useState } from 'react'
import { FLAG, dirClass, fmtBig, fmtNum, fmtPct, fmtPrice, fmtSigned, fmtTime } from '../lib/format'
import type { Quote } from '../lib/types'
import { useFlash, useQuotes } from '../store/quotes'
import { useUI } from '../store/ui'
import { RangeBar, StatusBadge } from './ui'

export type ColKey =
  | 'name' | 'symbol' | 'price' | 'change' | 'pct' | 'prev' | 'open' | 'high' | 'low' | 'range' | 'w52' | 'w52bar'
  | 'volume' | 'time' | 'status' | 'mcap' | 'mcapusd' | 'pe' | 'eps' | 'div' | 'sector' | 'pips' | 'bidask' | 'unit' | 'ccy' | 'state'

export interface Row { symbol: string; name?: string; country?: string; sub?: string; quote?: Quote | null; extra?: Record<string, any> }

const LABELS: Record<ColKey, string> = {
  name: 'Instrument', symbol: 'Ticker', price: 'Last', change: 'Chg', pct: 'Chg %', prev: 'Prev close', open: 'Open',
  high: 'High', low: 'Low', range: 'Day range', w52: '52w low – high', w52bar: '52w range', volume: 'Volume', time: 'Time',
  status: 'Data', mcap: 'Mkt cap (local)', mcapusd: 'Mkt cap ($)', pe: 'P/E', eps: 'EPS', div: 'Div yld', sector: 'Sector', pips: 'Pips', bidask: 'Bid / Ask',
  unit: 'Unit', ccy: 'Ccy', state: 'Mkt',
}

function sortVal(q: Quote | null | undefined, r: Row, k: ColKey): number | string {
  if (!q) return -Infinity
  switch (k) {
    case 'name': return (r.name || q.name || r.symbol).toLowerCase()
    case 'symbol': return r.symbol
    case 'price': return q.price ?? -Infinity
    case 'change': return q.change ?? -Infinity
    case 'pct': return q.change_pct ?? -Infinity
    case 'prev': return q.prev_close ?? -Infinity
    case 'volume': return q.volume ?? -Infinity
    case 'mcap': return q.market_cap ?? -Infinity
    case 'mcapusd': return q.market_cap_usd ?? -Infinity
    case 'pe': return q.pe ?? -Infinity
    case 'eps': return q.eps ?? -Infinity
    case 'div': return q.div_yield ?? -Infinity
    case 'pips': return q.change_pips ?? -Infinity
    case 'time': return q.ts ?? -Infinity
    case 'sector': return r.extra?.sector || q.sector || ''
    case 'w52bar': return q.w52_high && q.w52_low && q.price ? (q.price - q.w52_low) / (q.w52_high - q.w52_low) : -Infinity
    default: return 0
  }
}

export function QuoteTable({ rows, cols, dense = false, maxHeight, defaultSort, onRowClick, renderName, empty }: {
  rows: Row[]; cols: ColKey[]; dense?: boolean; maxHeight?: number | string; defaultSort?: { key: ColKey; desc: boolean }
  onRowClick?: (r: Row) => void; renderName?: (r: Row, q: Quote | null) => React.ReactNode; empty?: React.ReactNode
}) {
  const live = useQuotes((s) => s.quotes)
  const [sort, setSort] = useState<{ key: ColKey; desc: boolean } | null>(defaultSort || null)
  const openDrawer = useUI((s) => s.openDrawer)

  const sorted = useMemo(() => {
    if (!sort) return rows
    const arr = [...rows]
    arr.sort((a, b) => {
      const qa = live[a.symbol] || a.quote
      const qb = live[b.symbol] || b.quote
      const va = sortVal(qa, a, sort.key)
      const vb = sortVal(qb, b, sort.key)
      if (va === vb) return 0
      const r = va > vb ? 1 : -1
      return sort.desc ? -r : r
    })
    return arr
  }, [rows, sort, live])

  const head = (k: ColKey) => {
    const sortable = !['range', 'w52', 'status', 'bidask', 'unit', 'state', 'ccy'].includes(k)
    return (
      <th key={k} className={sortable ? 'sortable' : ''} onClick={() => sortable && setSort((s) => (s && s.key === k ? { key: k, desc: !s.desc } : { key: k, desc: k !== 'name' && k !== 'symbol' && k !== 'sector' }))}>
        <span className="inline-flex items-center gap-0.5">
          {LABELS[k]}
          {sort?.key === k && (sort.desc ? <ArrowDown size={10} /> : <ArrowUp size={10} />)}
        </span>
      </th>
    )
  }

  return (
    <div className="overflow-auto" style={{ maxHeight }}>
      <table className={`qt ${dense ? 'text-xs' : ''}`}>
        <thead><tr>{cols.map(head)}</tr></thead>
        <tbody>
          {sorted.map((r) => (
            <TRow key={r.symbol} r={r} cols={cols} q={live[r.symbol] || r.quote || null} renderName={renderName}
              onClick={() => (onRowClick ? onRowClick(r) : openDrawer(r.symbol, r.name))} />
          ))}
          {!sorted.length && (
            <tr><td colSpan={cols.length} className="!text-center text-faint py-6">{empty || 'No data'}</td></tr>
          )}
        </tbody>
      </table>
    </div>
  )
}

function TRow({ r, cols, q, onClick, renderName }: { r: Row; cols: ColKey[]; q: Quote | null; onClick: () => void; renderName?: (r: Row, q: Quote | null) => React.ReactNode }) {
  const flash = useFlash(r.symbol)
  const unavailable = !q || q.price == null
  return (
    <tr onClick={onClick}>
      {cols.map((k) => {
        switch (k) {
          case 'name':
            return (
              <td key={k} className="max-w-[260px]">
                {renderName ? renderName(r, q) : (
                  <div className="flex items-center gap-2 min-w-0">
                    {r.country && <span className="text-sm leading-none">{FLAG[r.country] || ''}</span>}
                    <div className="min-w-0">
                      <div className="truncate font-medium text-ink" title={q?.proxy_note || r.name || q?.name}>{r.name || q?.name || r.symbol}</div>
                      {r.sub !== '' && <div className="truncate text-2xs text-faint">{r.sub ?? r.symbol}</div>}
                    </div>
                  </div>
                )}
              </td>
            )
          case 'symbol': return <td key={k} className="mono text-mute">{r.symbol}</td>
          case 'price':
            return <td key={k}><span className={`num rounded px-1 font-medium ${flash}`}>{unavailable ? <span className="text-flat" title="Data unavailable">n/a</span> : fmtPrice(q)}</span></td>
          case 'change': return <td key={k} className={`num ${dirClass(q?.change_pct)}`}>{fmtSigned(q?.change, q ? Math.min(Math.max(2, (q.price ?? 0) < 20 ? 4 : 2), 5) : 2)}</td>
          case 'pct':
            return (
              <td key={k}>
                <span className={`num inline-block min-w-[64px] rounded px-1.5 py-px text-right font-medium ${dirClass(q?.change_pct)} ${q?.change_pct != null ? (q.change_pct > 0 ? 'bg-up/10' : q.change_pct < 0 ? 'bg-down/10' : 'bg-flat/10') : ''}`}>
                  {q?.change_pct != null ? (q.change_pct > 0 ? '▲ ' : q.change_pct < 0 ? '▼ ' : '') + fmtPct(q.change_pct) : '—'}
                </span>
              </td>
            )
          case 'prev': return <td key={k} className="num text-mute">{fmtPrice(q, q?.prev_close)}</td>
          case 'open': return <td key={k} className="num text-mute">{fmtPrice(q, q?.open)}</td>
          case 'high': return <td key={k} className="num text-mute">{fmtPrice(q, q?.high)}</td>
          case 'low': return <td key={k} className="num text-mute">{fmtPrice(q, q?.low)}</td>
          case 'range': return <td key={k} className="num text-mute">{q?.low != null && q?.high != null ? `${fmtPrice(q, q.low)} – ${fmtPrice(q, q.high)}` : '—'}</td>
          case 'w52': return <td key={k} className="num text-mute">{q?.w52_low != null ? `${fmtPrice(q, q.w52_low)} – ${fmtPrice(q, q.w52_high)}` : '—'}</td>
          case 'w52bar': return <td key={k} className="w-[90px]"><RangeBar low={q?.w52_low} high={q?.w52_high} value={q?.price} /></td>
          case 'volume': return <td key={k} className="num text-mute">{q?.volume ? fmtBig(q.volume) : '—'}</td>
          case 'time': return <td key={k} className="num text-2xs text-faint" title={q?.ts ? new Date(q.ts * 1000).toString() : ''}>{fmtTime(q?.ts)}</td>
          case 'status': return <td key={k}><StatusBadge status={q?.status} compact /></td>
          case 'mcap': return <td key={k} className="num text-mute" title={q?.currency || ''}>{fmtBig(q?.market_cap)}</td>
          case 'mcapusd': return <td key={k} className="num" title="Converted to USD at the live FX rate (calculated)">{q?.market_cap_usd != null ? '$' + fmtBig(q.market_cap_usd) : '—'}</td>
          case 'pe': return <td key={k} className="num text-mute">{q?.pe != null ? fmtNum(q.pe, 1) : '—'}</td>
          case 'eps': return <td key={k} className="num text-mute">{q?.eps != null ? fmtNum(q.eps, 2) : '—'}</td>
          case 'div': return <td key={k} className="num text-mute">{q?.div_yield != null ? `${fmtNum(q.div_yield, 2)}%` : '—'}</td>
          case 'sector': return <td key={k} className="text-mute text-2xs !text-left">{r.extra?.sector || q?.sector || '—'}</td>
          case 'pips': return <td key={k} className={`num ${dirClass(q?.change_pips)}`}>{q?.change_pips != null ? fmtSigned(q.change_pips, 1) : '—'}</td>
          case 'bidask': return <td key={k} className="num text-2xs text-mute">{q?.bid && q?.ask ? `${fmtPrice(q, q.bid)} / ${fmtPrice(q, q.ask)}` : '—'}</td>
          case 'unit': return <td key={k} className="text-2xs text-faint">{q?.unit || r.extra?.unit || '—'}</td>
          case 'ccy': return <td key={k} className="text-2xs text-faint">{q?.currency || '—'}</td>
          case 'state': {
            const st = q?.status?.market_state
            const open = st === 'REGULAR'
            return <td key={k}><span className={`inline-block h-1.5 w-1.5 rounded-full ${open ? 'bg-up' : 'bg-flat/60'}`} title={st || ''} /></td>
          }
          default: return <td key={k} />
        }
      })}
    </tr>
  )
}
