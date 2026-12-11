import { useEffect, useState } from 'react'
import { api } from '../lib/api'
import { fmtNum, fmtPct } from '../lib/format'
import { LineChart } from '../components/Charts'
import { PageHeader, Panel, Seg, Skeleton, StaleNotice, Warning } from '../components/ui'
import { useUI } from '../store/ui'

const cls = (v: number | null | undefined) => (v == null ? 'text-flat' : v > 0 ? 'text-up' : v < 0 ? 'text-down' : 'text-flat')
const corrBg = (v: number) => (v >= 0 ? `rgba(34,197,110,${Math.min(Math.abs(v), 1) * 0.55})` : `rgba(244,70,80,${Math.min(Math.abs(v), 1) * 0.55})`)
const FRED_LABEL: Record<string, string> = { DFII5: 'US 5Y real yield (TIPS)', DFII10: 'US 10Y real yield (TIPS)', DFII30: 'US 30Y real yield (TIPS)', T5YIE: '5Y breakeven inflation',
  T10YIE: '10Y breakeven inflation', T5YIFR: '5y5y forward inflation', DGS10: 'US 10Y nominal yield', NFCI: 'Chicago Fed financial conditions (NFCI)', STLFSI4: 'St. Louis Fed financial stress' }
const QUAD: Record<string, string> = { Leading: 'text-up', Improving: 'text-accent', Weakening: 'text-warn', Lagging: 'text-down' }

export default function Analytics() {
  const [d, setD] = useState<any>(null)
  const [err, setErr] = useState<string | null>(null)
  const [win, setWin] = useState<'60' | '250'>('60')
  const [real, setReal] = useState('^GSPC')
  const open = useUI((s) => s.openDrawer)
  useEffect(() => {
    const load = () => api('/analytics').then((x) => { setD(x); setErr(null) }).catch((e) => setErr(e.message))
    load()
    const id = setInterval(() => document.visibilityState === 'visible' && load(), 20000)
    return () => clearInterval(id)
  }, [])
  if (err && !d) return <Warning kind="error">{err}</Warning>
  if (!d) return <div className="space-y-2"><div className="text-xs text-faint">Computing cross-asset analytics (first load fetches several years of daily data)…</div><Skeleton rows={14} /></div>
  const a = d.data || {}
  const c = a.correlation?.[win]
  const rg = a.regime || {}
  const rp = a.real_prices?.series?.[real]
  return (
    <div className="space-y-3">
      <PageHeader title="Cross-asset analytics" subtitle="Correlations, regimes, carry, real yields, inflation-adjusted prices, volatility comparisons, sector rotation, relative performance and economic surprises — all calculated from provider data" />
      <StaleNotice env={d} />
      <div className="grid gap-2 md:grid-cols-3">
        {[['Macro regime (US)', rg.macro?.label, rg.macro?.method], ['Trend regime', rg.trend?.label, rg.trend ? `S&P 500 ${fmtNum(rg.trend.spx)} vs 200-day MA ${fmtNum(rg.trend.ma200)}` : ''],
          ['Volatility regime', rg.volatility?.label, rg.volatility ? `VIX ${fmtNum(rg.volatility.vix)} (thresholds 12/16/22/30/45)` : '']].map(([t, v, n]) => (
          <div key={t as string} className="panel p-3"><div className="text-2xs uppercase tracking-wider text-faint">{t}</div><div className="mt-1 text-sm font-semibold">{v || '—'}</div><div className="mt-1 text-2xs text-faint">{n}</div></div>
        ))}
      </div>
      <div className="grid gap-3 xl:grid-cols-12">
        <Panel title="Cross-asset correlation of daily returns" right={<Seg value={win} options={[{ v: '60', l: '60 days' }, { v: '250', l: '1 year' }]} onChange={setWin} />} className="xl:col-span-7">
          {c && (
            <div className="overflow-x-auto p-3">
              <table className="text-[10.5px]">
                <thead><tr><th />{c.names.map((n: string) => <th key={n} className="px-1 pb-1 align-bottom font-normal text-faint" style={{ writingMode: 'vertical-rl', transform: 'rotate(180deg)', height: 90 }}>{n}</th>)}</tr></thead>
                <tbody>{c.names.map((n: string, i: number) => (
                  <tr key={n}><td className="whitespace-nowrap pr-2 text-mute">{n}</td>{c.matrix[i].map((v: number, j: number) => <td key={j} className="num px-1.5 py-1 text-center" style={{ background: i === j ? 'transparent' : corrBg(v) }}>{i === j ? '' : v.toFixed(2)}</td>)}</tr>
                ))}</tbody>
              </table>
            </div>
          )}
        </Panel>
        <Panel title="Economic surprises this week" className="xl:col-span-5">
          <table className="qt text-xs">
            <thead><tr><th className="!text-left">Ccy</th><th>Beats</th><th>Misses</th><th>In line</th><th>Net</th></tr></thead>
            <tbody>{Object.entries(d.surprise?.by_currency || {}).map(([k, v]: any) => (
              <tr key={k} className="!cursor-default"><td className="!text-left font-semibold">{k}</td><td>{v.beats}</td><td>{v.misses}</td><td>{v.inline}</td><td className={cls(v.score)}>{v.score != null ? (v.score > 0 ? '+' : '') + v.score : '—'}</td></tr>
            ))}</tbody>
          </table>
          <div className="px-3.5 py-2 text-2xs text-faint">{d.surprise?.method}</div>
        </Panel>
      </div>
      <div className="grid gap-3 xl:grid-cols-12">
        <Panel title="FX carry & interest-rate differentials" className="xl:col-span-7">
          <table className="qt text-xs">
            <thead><tr><th className="!text-left">Pair</th><th>Base rate</th><th>Quote rate</th><th>Differential</th><th>1y vol</th><th>Carry / vol</th><th>3m return</th></tr></thead>
            <tbody>{(a.carry || []).map((r: any) => (
              <tr key={r.pair} onClick={() => open(r.pair)}><td className="!text-left font-medium">{r.base}/{r.quote}</td><td>{fmtNum(r.rate_base, 2)}%</td><td>{fmtNum(r.rate_quote, 2)}%</td>
                <td className={cls(r.differential)}>{r.differential != null ? fmtNum(r.differential, 2) + ' pp' : '—'}</td><td>{fmtNum(r.vol_1y, 1)}%</td>
                <td className={`font-semibold ${cls(r.carry_to_vol)}`}>{fmtNum(r.carry_to_vol, 2)}</td><td className={cls(r.ret_3m)}>{fmtPct(r.ret_3m)}</td></tr>
            ))}</tbody>
          </table>
          <div className="px-3.5 py-2 text-2xs text-faint">Policy rates from the central-bank monitor (official). Differential = base − quote; carry/vol = differential ÷ 1-year realised volatility (calculated). Currencies without a covered central bank show “—”.</div>
        </Panel>
        <Panel title="Real yields, inflation expectations & financial conditions" className="xl:col-span-5">
          <table className="qt text-xs">
            <thead><tr><th className="!text-left">Series</th><th>Latest</th><th>10y pct.</th><th>Date</th></tr></thead>
            <tbody>{Object.entries(a.real_rates || {}).map(([k, v]: any) => (
              <tr key={k} className="!cursor-default"><td className="!text-left">{FRED_LABEL[k] || k}</td><td className="font-semibold">{fmtNum(v.last, 2)}</td><td>{v.pct_10y != null ? v.pct_10y + '%' : '—'}</td><td className="text-2xs text-faint">{v.date}</td></tr>
            ))}</tbody>
          </table>
          <div className="p-3"><LineChart series={['DFII10', 'T10YIE'].filter((k) => a.real_rates?.[k]).map((k, i) => ({ name: FRED_LABEL[k], color: i ? '#e76624' : '#338ced', points: a.real_rates[k].series.map(([t, v]: any) => ({ t, v })) }))} height={170} unit="%" /></div>
          <div className="px-3.5 pb-2 text-2xs text-faint">Source: FRED (Federal Reserve, Chicago Fed, St. Louis Fed). Percentile over the last 10 years (calculated).</div>
        </Panel>
      </div>
      <div className="grid gap-3 xl:grid-cols-12">
        <Panel title={`Inflation-adjusted prices (constant ${a.real_prices?.base || ''} US dollars)`} right={<Seg value={real} options={Object.entries(a.real_prices?.series || {}).map(([k, v]: any) => ({ v: k, l: v.name }))} onChange={setReal} />} className="xl:col-span-7">
          <div className="p-3">
            {rp ? <LineChart series={[{ name: 'Real (CPI-deflated)', color: '#338ced', points: rp.points.map(([t, v]: any) => ({ t, v })) }, { name: 'Nominal', color: '#808a98', dashed: true, points: rp.nominal.map(([t, v]: any) => ({ t, v })) }]} height={240} /> : <div className="text-xs text-faint">Unavailable.</div>}
            <div className="mt-1 text-2xs text-faint">Monthly closes deflated by US CPI-U (FRED CPIAUCSL). First point: {rp?.points?.[0]?.[0] || '—'} (start of the provider's history).</div>
          </div>
        </Panel>
        <Panel title="Historical volatility comparison" className="xl:col-span-5">
          <table className="qt text-xs">
            <thead><tr><th className="!text-left">Asset</th><th>HV 20d</th><th>HV 60d</th><th>HV 1y</th><th>2y pct.</th></tr></thead>
            <tbody>{(a.hv || []).map((r: any) => (
              <tr key={r.symbol} onClick={() => open(r.symbol, r.name)}><td className="!text-left">{r.name}</td><td className="font-semibold">{fmtNum(r.hv20, 1)}%</td><td>{fmtNum(r.hv60, 1)}%</td><td>{fmtNum(r.hv250, 1)}%</td>
                <td className={r.pct_2y > 80 ? 'text-down' : r.pct_2y < 20 ? 'text-up' : ''}>{r.pct_2y != null ? r.pct_2y + '%' : '—'}</td></tr>
            ))}</tbody>
          </table>
          <div className="px-3.5 py-2 text-2xs text-faint">Annualised close-to-close volatility; percentile of today's 20-day vol within its own 2-year history (calculated).</div>
        </Panel>
      </div>
      <div className="grid gap-3 xl:grid-cols-12">
        <Panel title="US sector rotation (vs S&P 500, SPDR sector ETFs)" className="xl:col-span-7">
          <table className="qt text-xs">
            <thead><tr><th className="!text-left">Sector</th><th>Abs. 1m</th><th>Abs. 3m</th><th>Rel. 1m</th><th>Rel. 3m</th><th>Quadrant</th></tr></thead>
            <tbody>{[...(a.sectors || [])].sort((x: any, y: any) => y.rel_3m - x.rel_3m).map((r: any) => (
              <tr key={r.symbol} onClick={() => open(r.symbol, r.name)}><td className="!text-left">{r.name} <span className="text-faint">{r.symbol}</span></td><td className={cls(r.abs_1m)}>{fmtPct(r.abs_1m)}</td><td className={cls(r.abs_3m)}>{fmtPct(r.abs_3m)}</td>
                <td className={cls(r.rel_1m)}>{fmtPct(r.rel_1m)}</td><td className={cls(r.rel_3m)}>{fmtPct(r.rel_3m)}</td><td className={`font-semibold ${QUAD[r.quadrant]}`}>{r.quadrant}</td></tr>
            ))}</tbody>
          </table>
          <div className="px-3.5 py-2 text-2xs text-faint">Quadrants (RRG-style, calculated): Leading = outperforming over 3m and 1m; Weakening = 3m outperformance fading; Improving = 1m turning up; Lagging = underperforming on both.</div>
        </Panel>
        <Panel title="Relative performance by region (USD ETFs)" className="xl:col-span-5">
          <table className="qt text-xs">
            <thead><tr><th className="!text-left">Region</th><th>1m</th><th>3m</th><th>6m</th><th>1y</th></tr></thead>
            <tbody>{(a.regions || []).map((r: any) => (
              <tr key={r.symbol} onClick={() => open(r.symbol, r.name)}><td className="!text-left">{r.name} <span className="text-faint">{r.symbol}</span></td>{['r1m', 'r3m', 'r6m', 'r1y'].map((k) => <td key={k} className={cls(r[k])}>{fmtPct(r[k])}</td>)}</tr>
            ))}</tbody>
          </table>
          <div className="px-3.5 py-2 text-2xs text-faint">Total price return of USD-listed country/region ETFs (Yahoo Finance), comparable across regions in one currency.</div>
        </Panel>
      </div>
    </div>
  )
}
