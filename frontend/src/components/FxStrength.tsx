import { useState } from 'react'
import { usePoll } from '../hooks/usePoll'
import { CCY_FLAG, fmtDate, fmtNum, fmtSigned } from '../lib/format'
import { useUI } from '../store/ui'
import { Panel, Seg, Skeleton, Warning } from './ui'
import { CCY_COLOR, TSChart, heat } from './Viz'

const HZ = [{ v: 'intraday', l: 'Intraday' }, { v: '1d', l: '1D' }, { v: '5d', l: '5D' }, { v: '1m', l: '1M' }, { v: '3m', l: '3M' }, { v: '6m', l: '6M' }, { v: '1y', l: '1Y' }]
const OPP_H = [{ v: '5d', l: '5D' }, { v: '1m', l: '1M' }, { v: '3m', l: '3M' }, { v: '6m', l: '6M' }]

export function FxStrengthSection() {
  const [h, setH] = useState('1m')
  const [mode, setMode] = useState<'pct' | 'norm'>('pct')
  const [oh, setOh] = useState('1m')
  const [hidden, setHidden] = useState<Record<string, boolean>>({})
  const st = usePoll<any>(`/fx/strength-lines?h=${h}`, h === 'intraday' || h === '1d' ? 120000 : 900000)
  const ov = usePoll<any>(`/fx/overview?h=${oh}`, 1800000)
  const openDrawer = useUI((s) => s.openDrawer)
  const d = st.data?.data
  const o = ov.data?.data
  const lines = d ? (mode === 'pct' ? d.lines : d.norm) : null
  const series = lines ? Object.keys(lines).filter((c) => lines[c] && !hidden[c]).map((c) => ({
    name: c, color: CCY_COLOR[c], width: 2, points: d.times.map((t: string, i: number) => [t, lines[c][i]] as [string, number | null]),
  })) : []
  const intraday = h === 'intraday' || h === '1d' || h === '5d' || h === '1m'
  return (
    <div className="space-y-3">
      <div className="grid grid-cols-12 gap-3">
        <Panel className="col-span-12 2xl:col-span-8" title="Relative currency strength — G8"
          right={<div className="flex flex-wrap items-center gap-1.5"><Seg value={mode} options={[{ v: 'pct', l: '% vs basket' }, { v: 'norm', l: 'Vol-normalised (σ)' }]} onChange={(v) => setMode(v as any)} /><Seg value={h} options={HZ} onChange={setH} /></div>}
          footer={<span>{d?.method || 'Calculated from the 28 G8 crosses.'} Source: {d?.source || 'Yahoo Finance'}{d?.as_of ? ` · last point ${d.as_of.replace('T', ' ')}${intraday ? ' UTC' : ''}` : ''}{d ? ` · ${d.pairs_available}/28 pairs` : ''}</span>}>
          <div className="px-3 pb-2">
            {st.data?.error && !d && <Warning kind="error">{st.data.error}</Warning>}
            {st.error && !d && <Warning kind="error">{st.error}</Warning>}
            <div className="mb-1.5 flex flex-wrap gap-1.5">
              {Object.keys(CCY_COLOR).map((c) => (
                <button key={c} onClick={() => setHidden((x) => ({ ...x, [c]: !x[c] }))}
                  className={`inline-flex items-center gap-1.5 rounded-md border px-2 py-0.5 text-2xs ${hidden[c] ? 'border-line text-faint' : 'border-accent/50 text-ink'}`}>
                  <span className="h-0.5 w-3.5 rounded" style={{ background: CCY_COLOR[c] }} />{CCY_FLAG[c]} {c}
                </button>
              ))}
            </div>
            {d ? <TSChart series={series} height={330} unit={mode === 'pct' ? '%' : 'σ'} digits={2} endLabels intraday={intraday}
              yLabel={mode === 'pct' ? 'strength vs basket (%)' : 'strength (σ of daily moves)'} hlines={[{ y: 0, color: 'rgb(var(--faint))' }]} legend={false} />
              : <Skeleton rows={8} />}
          </div>
        </Panel>
        <Panel className="col-span-12 2xl:col-span-4" title={`Ranking & momentum · ${d?.label || ''}`}
          footer="Momentum = change of the strength line over the last fifth of the window. Rank shift compares with the rank at that point.">
          {d ? (
            <table className="qt text-xs">
              <thead><tr><th>#</th><th>Currency</th><th>Strength</th><th>Momentum</th><th>Trend</th></tr></thead>
              <tbody>
                {d.table.map((r: any) => (
                  <tr key={r.ccy} className="!cursor-default">
                    <td className="num">{r.rank}{r.rank_prev !== r.rank && <span className={`ml-1 text-[9px] ${r.rank < r.rank_prev ? 'text-up' : 'text-down'}`}>{r.rank < r.rank_prev ? '▲' : '▼'}{Math.abs(r.rank_prev - r.rank)}</span>}</td>
                    <td><span className="mr-1">{CCY_FLAG[r.ccy]}</span><span className="font-medium" style={{ color: CCY_COLOR[r.ccy] }}>{r.ccy}</span></td>
                    <td className="num" style={heat(r.strength, 2)}>{fmtSigned(r.strength, 2)}%</td>
                    <td className={`num ${r.momentum > 0 ? 'text-up' : r.momentum < 0 ? 'text-down' : 'text-flat'}`}>{fmtSigned(r.momentum, 2)}</td>
                    <td className="text-2xs text-mute">{r.trend}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          ) : <Skeleton rows={8} />}
          {d && d.table.length >= 2 && (
            <div className="border-t border-line px-3.5 py-2 text-2xs text-mute">
              Strongest: <b className="text-up">{d.table[0].ccy}</b> · weakest: <b className="text-down">{d.table[d.table.length - 1].ccy}</b> ·
              widest pair: <b>{d.table[0].ccy}/{d.table[d.table.length - 1].ccy}</b> ({fmtSigned(d.table[0].strength - d.table[d.table.length - 1].strength, 2)} pts)
            </div>
          )}
        </Panel>
      </div>

      <div className="grid grid-cols-12 gap-3">
        <Panel className="col-span-12 xl:col-span-5" title="Currency strength heatmap — all horizons"
          footer="% move of each currency vs an equal-weighted basket of the other seven, same calculation as the chart. Green = strong, red = weak, grey = limited movement. Small number = rank.">
          {o ? (
            <div className="overflow-x-auto px-3 pb-3">
              <table className="w-full border-separate border-spacing-1 text-center text-xs">
                <thead><tr><th className="text-left text-2xs text-faint">Ccy</th>{o.heat_cols.map((c: string) => <th key={c} className="text-2xs font-semibold text-mute">{c}</th>)}</tr></thead>
                <tbody>
                  {o.heat.map((r: any) => (
                    <tr key={r.ccy}>
                      <td className="text-left text-2xs font-semibold">{CCY_FLAG[r.ccy]} {r.ccy}</td>
                      {o.heat_cols.map((c: string) => {
                        const sc = { '1D': 0.5, '5D': 1, '1M': 2, '3M': 3, '6M': 4, '1Y': 5 }[c] || 2
                        return <td key={c} className="num rounded py-1.5 text-[11px]" style={heat(r[c], sc)} title={`rank ${r.ranks?.[c]}`}>{fmtSigned(r[c], 2)}<sup className="ml-0.5 text-[8px] text-faint">{r.ranks?.[c]}</sup></td>
                      })}
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          ) : ov.data?.error ? <div className="p-3"><Warning kind="error">{ov.data.error}</Warning></div> : <Skeleton rows={8} />}
        </Panel>
        <Panel className="col-span-12 xl:col-span-7" title="Pair opportunities — strong vs weak currency"
          right={<Seg value={oh} options={OPP_H} onChange={setOh} />}
          footer={o?.opp_method || ''}>
          {o ? (o.opportunities.length ? (
            <div className="overflow-x-auto">
              <table className="qt text-xs">
                <thead><tr><th>Pair</th><th>Signal</th><th>Strong</th><th>Weak</th><th>Differential</th><th>Momentum 5d</th><th>5D confirms</th><th>Pair {OPP_H.find((x) => x.v === oh)?.l}</th><th>Technicals</th><th>Hist. hit rate</th></tr></thead>
                <tbody>
                  {o.opportunities.map((x: any) => (
                    <tr key={x.pair} onClick={() => openDrawer(x.symbol, x.pair)}>
                      <td className="font-medium">{CCY_FLAG[x.pair.slice(0, 3)]}{CCY_FLAG[x.pair.slice(4)]} {x.pair}</td>
                      <td><span className={`chip ${x.side === 'LONG' ? 'text-up border-up/40' : 'text-down border-down/40'}`}>{x.side}</span></td>
                      <td className="text-up">{x.strong}</td><td className="text-down">{x.weak}</td>
                      <td className="num font-medium">{fmtSigned(x.differential, 2)}</td>
                      <td className={`num ${x.momentum_ok ? 'text-up' : 'text-mute'}`}>{fmtSigned(x.momentum_5d, 2)}</td>
                      <td>{x.confirmed_short_term ? <span className="text-up">✓</span> : <span className="text-faint">✗</span>}</td>
                      <td className={`num ${x.ret_horizon > 0 ? 'text-up' : 'text-down'}`}>{fmtSigned(x.ret_horizon, 2)}%</td>
                      <td className="text-2xs" title={`price ${fmtNum(x.price, 4)} vs 50-day avg ${fmtNum(x.sma50, 4)}`}>{x.technical_ok ? <span className="text-up">confirmed</span> : <span className="text-faint">not confirmed</span>} · RSI {x.rsi14 != null ? x.rsi14.toFixed(0) : '—'}</td>
                      <td className="num text-2xs">{x.hist_hit_rate != null ? `${(x.hist_hit_rate * 100).toFixed(0)}% (${x.hist_signals}) vs ${(x.base_rate * 100).toFixed(0)}%` : <span className="text-faint">insufficient data</span>}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
              <div className="px-3.5 py-2"><Warning kind="info">Analytical signals derived from relative strength — not trading recommendations. A candidate only appears when the differential is in the top quartile of the last year; no signal is produced from insufficient data.</Warning></div>
            </div>
          ) : <div className="p-4 text-xs text-mute">No pair currently shows a strength differential in the top quartile of the last year.</div>) : <Skeleton rows={8} />}
        </Panel>
      </div>

      {o && (
        <div className="grid grid-cols-12 gap-3">
          <Panel className="col-span-12 xl:col-span-4" title="FX carry & interest-rate differentials"
            footer={`Policy rates: ${Object.entries(o.rates || {}).map(([c, r]: any) => `${c} ${fmtNum(r.rate, 2)}% (${r.source})`).join(' · ')}. Carry-to-vol = differential ÷ 1y realised vol.`}>
            <table className="qt text-xs">
              <thead><tr><th>Pair</th><th>Rate diff.</th><th>Vol 1y</th><th>Carry/vol</th><th>3M</th></tr></thead>
              <tbody>{o.carry.map((c: any) => (
                <tr key={c.pair} className="!cursor-default"><td className="font-medium">{c.pair}</td><td className={`num ${c.differential > 0 ? 'text-up' : 'text-down'}`}>{fmtSigned(c.differential, 2)} pp</td>
                  <td className="num">{fmtNum(c.vol_1y, 1)}%</td><td className="num font-medium">{fmtSigned(c.carry_to_vol, 2)}</td><td className={`num ${c.ret_3m > 0 ? 'text-up' : 'text-down'}`}>{fmtSigned(c.ret_3m, 2)}%</td></tr>
              ))}</tbody>
            </table>
          </Panel>
          <Panel className="col-span-12 xl:col-span-4" title="Valuation — BIS real effective exchange rates"
            footer="REER (BIS broad, monthly, via FRED). Deviation from the 10-year average is a PPP-style valuation gauge: + = expensive vs its own history. No free official bilateral PPP series is used.">
            <table className="qt text-xs">
              <thead><tr><th>Ccy</th><th>REER</th><th>vs 10Y avg</th><th>10Y pct.</th><th>As of</th></tr></thead>
              <tbody>{o.reer.map((r: any) => (
                <tr key={r.ccy} className="!cursor-default"><td className="font-medium">{CCY_FLAG[r.ccy]} {r.ccy}</td><td className="num">{fmtNum(r.last, 1)}</td>
                  <td className="num" style={heat(-r.dev_pct, 10)}>{fmtSigned(r.dev_pct, 1)}%</td><td className="num">{fmtNum(r.pct_10y, 0)}%</td><td className="text-2xs text-faint">{fmtDate(r.date, 'month')}</td></tr>
              ))}</tbody>
            </table>
          </Panel>
          <Panel className="col-span-12 xl:col-span-4" title="Realised volatility vs USD"
            footer="Annualised standard deviation of daily log returns of each currency against the dollar. Percentile vs the last 2 years of 20-day vol.">
            <table className="qt text-xs">
              <thead><tr><th>Ccy</th><th>Pair</th><th>Vol 20d</th><th>Vol 1y</th><th>2Y pct.</th></tr></thead>
              <tbody>{o.vol.map((v: any) => (
                <tr key={v.ccy} className="!cursor-default"><td className="font-medium">{CCY_FLAG[v.ccy]} {v.ccy}</td><td className="text-2xs text-mute">{v.pair}</td>
                  <td className="num">{fmtNum(v.hv20, 1)}%</td><td className="num">{fmtNum(v.hv1y, 1)}%</td><td className="num">{fmtNum(v.pct_2y, 0)}%</td></tr>
              ))}</tbody>
            </table>
          </Panel>
          <Panel className="col-span-12 xl:col-span-6" title={`Correlation of currencies vs USD (daily returns, ${o.corr.window} days)`}
            footer="Each currency expressed against the dollar (+ = currency appreciates vs USD). High correlation = moves driven by the dollar leg.">
            <div className="overflow-x-auto px-3 pb-3">
              <table className="w-full border-separate border-spacing-1 text-center text-xs">
                <thead><tr><th />{o.corr.ccys.map((c: string) => <th key={c} className="text-2xs text-mute">{c}</th>)}</tr></thead>
                <tbody>{o.corr.ccys.map((a: string, i: number) => (
                  <tr key={a}><td className="text-left text-2xs font-semibold">{a}</td>{o.corr.matrix[i].map((v: number, j: number) => <td key={j} className="num rounded py-1 text-[11px]" style={i === j ? { background: 'rgb(var(--line) / .5)' } : heat(v, 1)}>{fmtNum(v, 2)}</td>)}</tr>
                ))}</tbody>
              </table>
            </div>
          </Panel>
          <Panel className="col-span-12 xl:col-span-6" title="Central-bank calendar (relevant FX events)" footer="Official meeting calendars. Decisions move rate differentials, the main fundamental driver of currency strength.">
            <table className="qt text-xs">
              <thead><tr><th>Date</th><th>Central bank</th><th>Note</th></tr></thead>
              <tbody>{(o.meetings || []).map((m: any, i: number) => (
                <tr key={i} className="!cursor-default"><td>{fmtDate(m.date, 'long')}</td><td className="font-medium">{m.bank}</td><td className="text-2xs text-mute">{m.sep ? 'with projections' : ''}</td></tr>
              ))}</tbody>
            </table>
          </Panel>
        </div>
      )}
    </div>
  )
}
