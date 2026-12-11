import { useEffect, useMemo, useState } from 'react'
import { LineStatsTable } from '../components/VolLab'
import { PageHeader, Panel, Seg, Skeleton, Warning } from '../components/ui'
import { BarChart, KPI, SER, TSChart, heat } from '../components/Viz'
import { usePoll } from '../hooks/usePoll'
import { api } from '../lib/api'
import { fmtDate, fmtNum, fmtPct, fmtSigned } from '../lib/format'

const ASSETS = [
  ['^GSPC', 'S&P 500'], ['^NDX', 'Nasdaq 100'], ['^DJI', 'Dow Jones'], ['^STOXX50E', 'Euro Stoxx 50'], ['^FCHI', 'CAC 40'], ['^GDAXI', 'DAX'],
  ['^FTSE', 'FTSE 100'], ['^SSMI', 'SMI'], ['^N225', 'Nikkei 225'], ['^HSI', 'Hang Seng'], ['EEM', 'MSCI Emerging Markets (EEM)'],
  ['GC=F', 'Gold'], ['SI=F', 'Silver'], ['CL=F', 'WTI crude'], ['BZ=F', 'Brent crude'], ['HG=F', 'Copper'], ['NG=F', 'Natural gas'],
  ['EURUSD=X', 'EUR/USD'], ['USDJPY=X', 'USD/JPY'], ['GBPUSD=X', 'GBP/USD'], ['USDCHF=X', 'USD/CHF'], ['DX-Y.NYB', 'Dollar index (DXY)'],
  ['BTC-USD', 'Bitcoin'], ['ETH-USD', 'Ethereum'], ['SOL-USD', 'Solana'], ['TLT', 'US Treasuries 20Y+ (TLT)'], ['^TNX', 'US 10Y yield'],
]
const NAME = Object.fromEntries(ASSETS)
const MONTH = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec']
const TABS = [{ v: 'deep', l: 'Asset deep-dive' }, { v: 'charts', l: 'Charts' }, { v: 'corr', l: 'Correlations & signals' }, { v: 'bt', l: 'Backtests' }]

function AssetPicker({ value, onChange }: { value: string; onChange: (s: string) => void }) {
  const [custom, setCustom] = useState('')
  return (
    <div className="flex flex-wrap items-center gap-2">
      <select className="input !w-auto" value={NAME[value] ? value : ''} onChange={(e) => e.target.value && onChange(e.target.value)}>
        {!NAME[value] && <option value="">{value}</option>}
        {ASSETS.map(([s, n]) => <option key={s} value={s}>{n} ({s})</option>)}
      </select>
      <input className="input !w-36" placeholder="Other ticker…" value={custom} onChange={(e) => setCustom(e.target.value.toUpperCase())}
        onKeyDown={(e) => { if (e.key === 'Enter' && custom.trim()) onChange(custom.trim()) }} />
    </div>
  )
}

export default function Lab() {
  const [tab, setTab] = useState(() => { try { return localStorage.getItem('lab.tab') || 'deep' } catch { return 'deep' } })
  useEffect(() => { try { localStorage.setItem('lab.tab', tab) } catch { /* ignore */ } }, [tab])
  return (
    <div className="space-y-3">
      <PageHeader title="Analysis & backtests" subtitle="Asset deep-dive (trend, cycles, seasonality, valuation, sentiment), charts with overlays, correlations, technical signals and historical backtests — calculated from provider data" right={<Seg value={tab} options={TABS} onChange={setTab} size="md" />} />
      {tab === 'deep' && <DeepDive />}
      {tab === 'charts' && <Charts />}
      {tab === 'corr' && <Correlations />}
      {tab === 'bt' && <Backtests />}
    </div>
  )
}

/* =========================================================================================== deep dive */

function DeepDive() {
  const [sym, setSym] = useState('^GSPC')
  const [since, setSince] = useState('all')
  const [years, setYears] = useState('15')
  const [cost, setCost] = useState('1')
  const { data, error, loading } = usePoll<any>(`/quant/deep?symbol=${encodeURIComponent(sym)}&since=${since}&years=${years}&cost=${cost}`, 0)
  const d = data?.data
  const name = NAME[sym] || sym
  return (
    <div className="space-y-3">
      <Panel>
        <div className="flex flex-wrap items-end gap-4 p-3">
          <div><div className="mb-1 text-2xs text-faint">Asset analysed</div><AssetPicker value={sym} onChange={setSym} /></div>
          <div><div className="mb-1 text-2xs text-faint" title="Proxy cost basis: long moving average used when no on-chain realised price exists">Cost basis (proxy) ⓘ</div><Seg value={cost} options={[{ v: '1', l: '1 year' }, { v: '2', l: '2 years' }, { v: '4', l: '4 years' }]} onChange={setCost} /></div>
          <div><div className="mb-1 text-2xs text-faint">Seasonality years</div><Seg value={years} options={['10', '15', '20']} onChange={setYears} /></div>
        </div>
      </Panel>
      {loading && !d ? <Skeleton rows={12} /> : !d ? <Warning kind="error">{data?.error || error || 'Unavailable'}</Warning> : (
        <>
          <View d={d} />
          <Valuation d={d} name={name} />
          <Seasonality d={d} name={name} />
          <Trend d={d} name={name} since={since} setSince={setSince} />
          <Episodes d={d} />
          <Cycles d={d} />
          {d.fear_greed && <Sentiment fg={d.fear_greed} />}
        </>
      )}
    </div>
  )
}

function View({ d }: { d: any }) {
  const v = d.view
  const tone = v.verdict.startsWith('STRONG BUY') || v.verdict.startsWith('BUY') ? 'text-up' : v.verdict.includes('SELL') ? 'text-down' : 'text-warn'
  return (
    <Panel title="Valuation, seasonality, sentiment — rule-based view" footer={v.rules}>
      <div className="grid grid-cols-12 gap-3 p-3">
        <div className="col-span-12 md:col-span-3">
          <div className={`text-2xl font-bold leading-tight ${tone}`}>{v.verdict}</div>
          <div className="text-2xs text-mute">score {fmtSigned(v.score, 1)} on ±5</div>
        </div>
        <div className="col-span-12 space-y-1 text-xs md:col-span-9">
          {Object.entries(v.notes).map(([k, t]: any) => <div key={k}><b className="mr-2 text-2xs uppercase tracking-wider text-warn">{k}</b>{t}</div>)}
          {!Object.keys(v.notes).length && <div className="text-faint">Not enough data for a view.</div>}
        </div>
      </div>
    </Panel>
  )
}

function Valuation({ d, name }: { d: any; name: string }) {
  const v = d.valuation
  if (!v) return null
  const zones = [
    ...(v.expensive != null ? [{ from: v.expensive, to: 1e9, color: 'rgb(var(--down) / .12)' }] : []),
    ...(v.cheap != null ? [{ from: -1e9, to: v.cheap, color: 'rgb(var(--up) / .12)' }] : []),
  ]
  return (
    <Panel title={`Valuation — ${v.method === 'on-chain' ? 'MVRV z-score on-chain (Coin Metrics)' : `price vs ${v.cost_years}-year cost-basis proxy`}`}
      footer={v.method === 'on-chain'
        ? 'MVRV = market value / realised value. The z-score measures how many standard deviations the market cap is above the realised cap (the value of each coin at the price it last moved on-chain): very high = holders sit on large gains and tend to sell (cycle tops); very low = holders at a loss, capitulation (troughs). Sources: Coin Metrics Community API, Yahoo (LIVE).'
        : `True MVRV exists only for crypto. For other assets the cost basis is approximated by the ${v.cost_years}-year moving average: same logic (distance of the price from an average purchase price), but an approximation. Zones = cheapest / most expensive 5% of history. Source: Yahoo Finance (LIVE).`}>
      <div className="grid grid-cols-2 gap-2 px-3 sm:grid-cols-5">
        <KPI label="Current z-score" value={fmtSigned(v.z, 2)} sub={`historical rank ${fmtNum(v.pct, 0)}%`} />
        <KPI label="Expensive zone" value={v.expensive != null ? `> ${fmtNum(v.expensive, 2)}` : '—'} sub={<span className="text-down">red zone</span>} />
        <KPI label="Cheap zone" value={v.cheap != null ? `< ${fmtNum(v.cheap, 2)}` : '—'} sub={<span className="text-up">green zone</span>} />
        <KPI label="Price vs cost basis" value={fmtPct(v.price_vs_cost, 0)} sub={v.method === 'on-chain' ? 'gap to the realised price' : 'gap to the moving average'} />
        <KPI label="Method" value={v.method} sub={`as of ${fmtDate(v.as_of)}`} />
      </div>
      <div className="px-3 pt-2">
        <TSChart height={240} log digits={0} yLabel="price (log scale)" series={[
          { name: `${name} price`, color: 'rgb(var(--ink))', width: 1.4, points: v.dates.map((t: string, i: number) => [t, v.price[i]]) },
          { name: v.method === 'on-chain' ? 'Realised price' : 'Cost basis (moving average)', color: 'var(--series-1)', width: 1.4, points: v.dates.map((t: string, i: number) => [t, v.cost[i]]) }]} />
      </div>
      <div className="px-3 pb-3">
        <TSChart height={170} digits={2} hzones={zones} hlines={[{ y: 0 }]} yLabel="z-score" legend={false}
          series={[{ name: 'Z-score', color: 'var(--series-4)', width: 1.3, points: v.dates.map((t: string, i: number) => [t, v.zs[i]]) }]} />
      </div>
    </Panel>
  )
}

function Seasonality({ d, name }: { d: any; name: string }) {
  const s = d.seasonality
  const doyDate = (i: number) => { const t = new Date(Date.UTC(2001, 0, 1) + i * 86400000); return t.toISOString().slice(0, 10) }
  const pts = (arr: (number | null)[]) => arr.map((v, i) => [doyDate(i), v] as [string, number | null])
  const today = s.today_doy - 1
  return (
    <>
      <div className="grid grid-cols-12 gap-3">
        <Panel className="col-span-12 xl:col-span-7" title={`Seasonality — ${name} · last ${s.years} years`}
          footer={`Average path of a typical year: each year is rebased to 0% on 1 January, then averaged day by day (${s.complete_years}). Shaded band: the next 30 days.`}>
          <div className="px-3 pb-3">
            <TSChart height={280} unit="%" digits={1} yLabel="performance since 1 Jan (%)" hlines={[{ y: 0 }]}
              regions={[{ start: doyDate(today), end: doyDate(Math.min(365, today + 30)), color: 'rgb(var(--warn) / .14)' }]}
              series={[{ name: `Average ${s.complete_years}`, color: 'var(--series-4)', points: pts(s.avg_path) },
                { name: 'Median', color: 'rgb(var(--mute))', dashed: true, points: pts(s.median_path) },
                { name: `Year ${s.current_year}`, color: 'var(--series-1)', points: pts(s.current_path) }]} />
          </div>
        </Panel>
        <Panel className="col-span-12 xl:col-span-5" title={`Next 30 days (${s.next30_stats.window}), year by year`}
          footer={`Average ${fmtSigned(s.next30_stats.avg, 1)}% · median ${fmtSigned(s.next30_stats.median, 1)}% · up in ${fmtNum(s.next30_stats.pos, 0)}% of years (${s.next30_stats.n} years)`}>
          <div className="px-3 pb-3"><BarChart height={280} digits={1} categories={s.next30.map((x: any) => String(x.year))} series={[{ name: 'Return', values: s.next30.map((x: any) => x.ret) }]} /></div>
        </Panel>
      </div>
      <div className="grid grid-cols-12 gap-3">
        <Panel className="col-span-12 xl:col-span-6" title="How much the asset rises or falls on average each month"
          footer="Bar height = average price change in the month, all years combined (green = on average up, red = down). Outlined: current month.">
          <div className="px-3 pb-3"><BarChart height={230} digits={1} highlight={s.current_month - 1} categories={MONTH} series={[{ name: 'Average', values: s.months.map((m: any) => m.avg) }]} /></div>
        </Panel>
        <Panel className="col-span-12 xl:col-span-6" title="Frequency: how many years the month was up or down"
          footer="Green upwards: share of years the month closed higher. Red downwards: share of years it closed lower. Dashed line at 50%: above it, the month is more often up than chance.">
          <div className="px-3 pb-3"><BarChart height={230} digits={0} stacked refLine={50} signColor={false} categories={MONTH} series={[
            { name: 'Up months', values: s.months.map((m: any) => m.pct_pos), color: 'rgb(var(--up))' },
            { name: 'Down months', values: s.months.map((m: any) => (m.pct_neg == null ? null : -m.pct_neg)), color: 'rgb(var(--down))' }]} /></div>
        </Panel>
        <Panel className="col-span-12" title="When the month rises, by how much? When it falls, by how much?">
          <div className="px-3 pb-3"><BarChart height={230} digits={1} stacked signColor={false} categories={MONTH} series={[
            { name: 'Average of positive years', values: s.months.map((m: any) => m.avg_pos), color: 'rgb(var(--up))' },
            { name: 'Average of negative years', values: s.months.map((m: any) => m.avg_neg), color: 'rgb(var(--down))' }]} /></div>
        </Panel>
      </div>
      <div className="grid grid-cols-12 gap-3">
        <Panel className="col-span-12 xl:col-span-7" title="Month by month"
          footer={`Monthly price returns, month-end to month-end, ${s.summary.from} to ${s.summary.to}; the incomplete current month is excluded. Highlighted: current month.`}>
          <table className="qt text-xs">
            <thead><tr><th>Month</th><th>Average</th><th>Avg if positive</th><th>Avg if negative</th><th>% up years</th><th>% down years</th><th>Years (+ / −)</th></tr></thead>
            <tbody>
              {s.months.map((m: any) => (
                <tr key={m.month} className={`!cursor-default ${m.month === s.current_month ? '!bg-warn/10' : ''}`}>
                  <td className="font-medium">{MONTH[m.month - 1]}</td><td className={`num ${m.avg > 0 ? 'text-up' : 'text-down'}`}>{fmtPct(m.avg)}</td>
                  <td className="num text-up">{fmtPct(m.avg_pos)}</td><td className="num text-down">{fmtPct(m.avg_neg)}</td>
                  <td className={`num ${m.pct_pos >= 65 ? 'text-up' : ''}`}>{fmtNum(m.pct_pos, 0)}%</td><td className={`num ${m.pct_neg >= 65 ? 'text-down' : ''}`}>{fmtNum(m.pct_neg, 0)}%</td>
                  <td className="num text-2xs">{m.n_pos} / {m.n_neg} of {m.n}</td>
                </tr>
              ))}
              <tr className="!cursor-default font-semibold"><td>Average</td><td className="num">{fmtPct(s.summary.avg)}</td><td className="num text-up">{fmtPct(s.summary.avg_pos)}</td><td className="num text-down">{fmtPct(s.summary.avg_neg)}</td><td className="num">{fmtNum(s.summary.pct_pos, 0)}%</td><td className="num">{fmtNum(100 - (s.summary.pct_pos || 0), 0)}%</td><td className="num text-2xs">{s.summary.n} months</td></tr>
            </tbody>
          </table>
        </Panel>
        <Panel className="col-span-12 xl:col-span-5" title="Most regular seasonal windows"
          footer="2- to 8-week windows where the asset rose (or fell) in at least 7 years out of 10. Caution: past seasonality is not a law; it is more credible when it has an economic explanation (dividends, year-end flows, driving season for gasoline, heating for gas).">
          <table className="qt text-xs">
            <thead><tr><th>Type</th><th>Window</th><th>Days</th><th>Avg return</th><th>% up years</th><th>Years</th></tr></thead>
            <tbody>{s.windows.map((w: any, i: number) => (
              <tr key={i} className="!cursor-default"><td className={w.type === 'Bullish' ? 'text-up' : 'text-down'}>{w.type}</td><td className="num">{w.window}</td><td className="num">{w.days}</td>
                <td className={`num ${w.avg > 0 ? 'text-up' : 'text-down'}`}>{fmtPct(w.avg, 1)}</td><td className="num">{fmtNum(w.pct_pos, 0)}%</td><td className="num">{w.years}</td></tr>
            ))}{!s.windows.length && <tr><td colSpan={6} className="text-faint">No window meets the 7-out-of-10 regularity threshold.</td></tr>}</tbody>
          </table>
        </Panel>
      </div>
    </>
  )
}

function Trend({ d, name, since, setSince }: { d: any; name: string; since: string; setSince: (s: string) => void }) {
  const t = d.trend
  return (
    <Panel title={`Long-term trend — ${name} vs its historical trajectory`} right={<Seg value={since} options={[{ v: 'all', l: 'All history' }, { v: '1930', l: 'Since 1930' }, { v: '1950', l: 'Since 1950' }, { v: '1990', l: 'Since 1990' }]} onChange={setSince} />}
      footer={t ? <span>{t.short_history && <b className="text-warn">⚠ Short history ({fmtNum(t.years, 0)} years). For an asset whose growth slows over time (Bitcoin for example), a straight-line trend is pulled up by the early explosive years: the asset then looks “below trend” even when it rises. Far more reliable on the S&P 500 (data since 1927). </b>}Black: the price. Blue: its trend = average log-linear growth ({fmtSigned(t.slope_pct, 2)}%/year). Bands = ±1σ and ±2σ of historical deviations. Below: how many standard deviations the asset is above or below its trend; beyond ±1.5σ the asset has rarely kept drifting for long. Source: Yahoo Finance, maximum history available (from {d.first}).</span> : 'At least 5 years of history are needed.'}>
      {!t ? <div className="p-4 text-xs text-faint">Not enough history for a long-term trend on this period.</div> : (
        <>
          <div className="grid grid-cols-2 gap-2 px-3 sm:grid-cols-4">
            <KPI label="Adjusted annual slope" value={fmtPct(t.slope_pct, 2)} sub={`since ${t.start.slice(0, 4)} · price ex-dividends`} />
            <KPI label="Deviation from trend" value={`${fmtSigned(t.deviation, 2)}σ`} sub={`${t.deviation >= 0 ? 'above' : 'below'} trend · ${fmtNum(t.pct_below, 0)}% of months were lower`} tone={t.deviation > 1.5 ? 'down' : t.deviation < -1.5 ? 'up' : 'flat'} />
            <KPI label="Record overvaluation" value={`${fmtSigned(t.record_over.sigma, 2)}σ`} sub={t.record_over.date} />
            <KPI label="Record undervaluation" value={`${fmtSigned(t.record_under.sigma, 2)}σ`} sub={t.record_under.date} />
          </div>
          <div className="px-3 pt-2">
            <TSChart height={300} log digits={0} endLabels yLabel="level (log scale)" legend={false}
              bands={[{ lower: t.dates.map((x: string, i: number) => [x, t.bands['-2'][i]]), upper: t.dates.map((x: string, i: number) => [x, t.bands['2'][i]]), color: 'var(--series-1)' as any },
                { lower: t.dates.map((x: string, i: number) => [x, t.bands['-1'][i]]), upper: t.dates.map((x: string, i: number) => [x, t.bands['1'][i]]), color: 'var(--series-1)' as any }].map((b) => ({ ...b, color: 'rgb(56 140 237 / .13)' }))}
              series={[{ name: 'Trend', color: 'var(--series-1)', width: 1.4, points: t.dates.map((x: string, i: number) => [x, t.trend[i]]) },
                { name: name, color: 'rgb(var(--ink))', width: 1.5, points: t.dates.map((x: string, i: number) => [x, t.price[i]]) }]} />
          </div>
          <div className="px-3 pb-3">
            <TSChart height={170} digits={2} yLabel="deviation (σ)" legend={false} hzones={[{ from: -1, to: 1, color: 'rgb(56 140 237 / .10)' }]} hlines={[{ y: 0, color: 'var(--series-1)' as any }]}
              series={[{ name: 'Deviation', color: 'rgb(var(--ink))', width: 1.3, points: t.dates.map((x: string, i: number) => [x, t.dev[i]]) }]} />
          </div>
        </>
      )}
    </Panel>
  )
}

function Episodes({ d }: { d: any }) {
  const bears = [...d.bears, ...(d.current_bear && !d.bears.find((b: any) => b.ongoing) ? [d.current_bear] : [])]
  const col = ['var(--series-1)', 'var(--series-3)', 'var(--series-4)', 'var(--series-8)']
  return (
    <div className="grid grid-cols-12 gap-3">
      <Panel className="col-span-12 xl:col-span-6" title="Major bear markets — path from the peak (base 100)"
        footer="The three worst bear markets (≥ 20% decline from a peak) and, if any, the current episode, rebased to 100 at the peak. In brackets: annualised return over the displayed decline.">
        <div className="px-3 pb-3">
          {bears.length ? <TSChart height={260} log xType="num" digits={1} xLabel="years since the peak" yLabel="base 100 at the peak" hlines={[{ y: 100 }]}
            series={bears.map((b: any, i: number) => ({ name: `${b.label} (${fmtNum(b.drawdown, 0)}%${b.ongoing ? ', ongoing' : ''})`, color: b.ongoing ? 'var(--series-8)' : col[i % 3], width: b.ongoing ? 2.2 : 1.4, points: b.path }))} />
            : <div className="p-4 text-xs text-faint">No decline of 20% or more in the available history.</div>}
        </div>
      </Panel>
      <Panel className="col-span-12 xl:col-span-6" title="Major bull markets — path from the trough (base 100)"
        footer="The three largest advances from a bear-market trough to the next peak, rebased to 100 at the trough. In brackets: annualised return over the period.">
        <div className="px-3 pb-3">
          {d.bulls.length ? <TSChart height={260} log xType="num" digits={0} xLabel="years since the trough" yLabel="base 100 at the trough" hlines={[{ y: 100 }]}
            series={d.bulls.map((b: any, i: number) => ({ name: `${b.label} (${fmtSigned(b.ann, 1)}%/yr)`, color: col[i % 3], width: 1.4, points: b.path }))} />
            : <div className="p-4 text-xs text-faint">No complete bull market in the available history.</div>}
        </div>
      </Panel>
    </div>
  )
}

function Cycles({ d }: { d: any }) {
  const c = d.cycles
  return (
    <div className="grid grid-cols-12 gap-3">
      <Panel className="col-span-12 xl:col-span-4" title="Decennial cycle — annual return by year of the decade" footer="Needs at least 30 years of history to mean anything. Pick the S&P 500 (data since 1927) or the Dow Jones.">
        <div className="px-3 pb-3">{c.enough ? <BarChart height={210} digits={1} highlight={c.current_digit} categories={c.decennial.map((x: any) => `…${x.digit}`)} series={[{ name: 'Average', values: c.decennial.map((x: any) => x.avg) }]} />
          : <div className="p-3 text-xs text-faint">History too short ({c.years} years; 30 minimum).</div>}</div>
      </Panel>
      <Panel className="col-span-12 xl:col-span-4" title="US presidential cycle" footer="Average calendar-year return by year of the presidential term. Outlined: current year.">
        <div className="px-3 pb-3">{c.enough ? <BarChart height={210} digits={1} highlight={c.current_pres - 1} categories={c.presidential.map((x: any) => x.label.replace(/ \(.+\)/, ''))} series={[{ name: 'Average', values: c.presidential.map((x: any) => x.avg) }]} />
          : <div className="p-3 text-xs text-faint">History too short (30 years minimum).</div>}</div>
      </Panel>
      <Panel className="col-span-12 xl:col-span-4" title="Benner cycle (1875) · historical curiosity"
        footer="Chart published in 1875 by Samuel Benner, an Ohio farmer, from agricultural prices. Widely circulated in 2026, a “B” year (sell). No sound economic or statistical basis: cite as a curiosity, never as an argument.">
        <table className="qt text-xs"><thead><tr><th>Phase</th><th>Next years</th></tr></thead><tbody>
          <tr className="!cursor-default"><td>A: panics</td><td className="num">{c.benner.A.join(', ')}</td></tr>
          <tr className="!cursor-default"><td>B: good times, sell</td><td className="num">{c.benner.B.join(', ')}</td></tr>
          <tr className="!cursor-default"><td>C: hard times, buy</td><td className="num">{c.benner.C.join(', ')}</td></tr>
        </tbody></table>
      </Panel>
    </div>
  )
}

function Sentiment({ fg }: { fg: any }) {
  return (
    <Panel title="Sentiment — what retail investors do" footer={`${fg.source}. 0 = extreme fear, 100 = extreme greed; used as a contrarian signal. Retail FX positioning (Myfxbook community outlook) requires a registered account, so it is not shown.`}>
      <div className="grid grid-cols-12 gap-3 p-3">
        <div className="col-span-12 md:col-span-3"><KPI label="Fear & Greed crypto" value={`${fg.value}/100`} sub={`${fg.label} · ${fmtSigned(fg.chg_1w, 0)} in 1 week`} tone={fg.value <= 25 ? 'down' : fg.value >= 75 ? 'up' : 'flat'} /></div>
        <div className="col-span-12 md:col-span-9"><TSChart height={180} digits={0} yMin={0} yMax={100} legend={false}
          hzones={[{ from: 75, to: 100, color: 'rgb(var(--up) / .12)' }, { from: 0, to: 25, color: 'rgb(var(--down) / .12)' }]}
          series={[{ name: 'Fear & Greed', color: 'var(--series-4)', points: fg.points }]} /></div>
      </div>
    </Panel>
  )
}

/* =========================================================================================== charts */

const RANGES = [{ v: '1m', l: '1M' }, { v: '3m', l: '3M' }, { v: '6m', l: '6M' }, { v: 'ytd', l: 'YTD' }, { v: '1y', l: '1Y' }, { v: '2y', l: '2Y' }, { v: '5y', l: '5Y' }]

function Charts() {
  const [sym, setSym] = useState('^GSPC')
  const [rng, setRng] = useState('1y')
  const [ov, setOv] = useState<Record<string, boolean>>({ '20': false, '50': true, '200': true })
  const { data, error } = usePoll<any>(`/quant/asset?symbol=${encodeURIComponent(sym)}&range=${rng}`, 300000)
  const d = data?.data
  return (
    <div className="space-y-3">
      <Panel>
        <div className="flex flex-wrap items-end gap-4 p-3">
          <div><div className="mb-1 text-2xs text-faint">Instrument</div><AssetPicker value={sym} onChange={setSym} /></div>
          <div><div className="mb-1 text-2xs text-faint">Period</div><Seg value={rng} options={RANGES} onChange={setRng} /></div>
          <div><div className="mb-1 text-2xs text-faint">Overlays</div><div className="flex gap-1">{['20', '50', '200'].map((k) => (
            <button key={k} onClick={() => setOv((x) => ({ ...x, [k]: !x[k] }))} className={`rounded-md border px-2 py-0.5 text-2xs ${ov[k] ? 'border-warn bg-warn/15 text-ink' : 'border-line text-faint'}`}>MA{k}</button>))}</div></div>
        </div>
      </Panel>
      {!d ? (data?.error || error ? <Warning kind="error">{data?.error || error}</Warning> : <Skeleton rows={8} />) : (
        <Panel title={`${NAME[sym] || sym} — price, moving averages and drawdown`} footer={`${d.source} · last close ${fmtDate(d.stats.as_of)}. Vol = annualised st. dev. of daily log returns; Sharpe with a 0% risk-free rate; drawdown = decline from the running peak within the period.`}>
          <div className="grid grid-cols-3 gap-2 px-3 md:grid-cols-6">
            <KPI label="Last" value={fmtNum(d.stats.last, d.stats.last < 10 ? 4 : 2)} sub={<span className={d.stats.chg_1d >= 0 ? 'text-up' : 'text-down'}>{fmtPct(d.stats.chg_1d)}</span>} />
            <KPI label={`Performance ${RANGES.find((r) => r.v === rng)?.l}`} value={fmtPct(d.stats.perf)} tone={d.stats.perf >= 0 ? 'up' : 'down'} />
            <KPI label="Annualised vol" value={`${fmtNum(d.stats.vol, 1)}%`} />
            <KPI label="Max drawdown" value={fmtPct(d.stats.max_dd, 1)} />
            <KPI label="Sharpe (rf = 0)" value={fmtNum(d.stats.sharpe, 2)} />
            <KPI label="RSI 14" value={fmtNum(d.stats.rsi14, 0)} sub={d.stats.rsi14 >= 70 ? 'Overbought' : d.stats.rsi14 <= 30 ? 'Oversold' : 'Neutral'} />
          </div>
          <div className="px-3 pt-2">
            <TSChart height={330} digits={2} series={[
              { name: 'Price', color: 'var(--series-4)', width: 2, points: d.dates.map((t: string, i: number) => [t, d.close[i]]) },
              ...['20', '50', '200'].filter((k) => ov[k]).map((k, i) => ({ name: `MA${k}`, color: ['var(--series-3)', 'var(--series-1)', 'var(--series-7)'][['20', '50', '200'].indexOf(k)], width: 1.3, points: d.dates.map((t: string, j: number) => [t, d.ma[k][j]] as [string, number | null]) }))]} />
          </div>
          <div className="px-3 pb-3">
            <TSChart height={140} unit="%" digits={1} yLabel="drawdown" legend={false} series={[{ name: 'Drawdown', color: 'rgb(var(--down))', area: true, width: 1.2, points: d.dates.map((t: string, i: number) => [t, d.drawdown[i]]) }]} />
          </div>
        </Panel>
      )}
      <CompareBase100 />
    </div>
  )
}

function CompareBase100() {
  const [syms, setSyms] = useState<string[]>(['^GSPC', 'DX-Y.NYB', 'CL=F', 'GC=F', 'BTC-USD'])
  const [rng, setRng] = useState('1y')
  const [mode, setMode] = useState<'b100' | 'pct'>('b100')
  const [res, setRes] = useState<Record<string, any>>({})
  const [add, setAdd] = useState('')
  useEffect(() => {
    let alive = true
    const load = () => Promise.all(syms.map((s) => api<any>(`/quant/asset?symbol=${encodeURIComponent(s)}&range=${rng}`).then((r) => [s, r.data] as const).catch(() => [s, null] as const)))
      .then((x) => alive && setRes(Object.fromEntries(x)))
    load()
    const id = setInterval(() => document.visibilityState === 'visible' && load(), 20000)
    return () => { alive = false; clearInterval(id) }
  }, [syms.join('|'), rng])
  const rows = useMemo(() => syms.filter((s) => res[s]).map((s, i) => {
    const d = res[s]
    const b = d.close[0]
    const vals = d.close.map((v: number) => (mode === 'b100' ? (v / b) * 100 : (v / b - 1) * 100))
    return { s, name: NAME[s] || s, color: SER(i), pts: d.dates.map((t: string, k: number) => [t, vals[k]] as [string, number]), last: (d.close[d.close.length - 1] / b) * 100, perf: d.stats.perf, vol: d.stats.vol, dd: d.stats.max_dd }
  }), [res, mode, syms])
  const best = [...rows].sort((a, b) => b.perf - a.perf)
  return (
    <Panel title="Compare assets (base 100)"
      footer="You cannot compare prices directly (S&P 500 ≈ thousands of points, gold ≈ thousands of dollars an ounce, Bitcoin tens of thousands). Base 100 brings every asset to 100 at the start date: an asset at 115 gained 15%, one at 92 lost 8%. Max drawdown = largest fall from a peak during the period. Vol = annualised daily variation.">
      <div className="flex flex-wrap items-end gap-3 px-3 pt-2">
        <div className="flex flex-wrap gap-1.5">{syms.map((s) => (
          <span key={s} className="inline-flex items-center gap-1 rounded-md border border-warn bg-warn/15 px-2 py-0.5 text-2xs">{NAME[s] || s}<button onClick={() => setSyms((x) => x.filter((y) => y !== s))} className="text-faint hover:text-ink">×</button></span>))}
          <select className="input !w-auto !py-0.5 !text-2xs" value={add} onChange={(e) => { if (e.target.value) { setSyms((x) => [...new Set([...x, e.target.value])].slice(0, 8)); setAdd('') } }}>
            <option value="">+ add</option>{ASSETS.filter(([s]) => !syms.includes(s)).map(([s, n]) => <option key={s} value={s}>{n}</option>)}
          </select>
        </div>
        <Seg value={rng} options={RANGES} onChange={setRng} />
        <Seg value={mode} options={[{ v: 'b100', l: 'Base 100' }, { v: 'pct', l: 'Performance %' }]} onChange={(v) => setMode(v as any)} />
      </div>
      <div className="grid grid-cols-12 gap-3 p-3">
        <div className="col-span-12 xl:col-span-8"><TSChart height={300} digits={1} unit={mode === 'pct' ? '%' : ''} hlines={[{ y: mode === 'b100' ? 100 : 0 }]} yLabel={mode === 'b100' ? 'base 100' : '% since start'}
          series={rows.map((r) => ({ name: r.name, color: r.color, width: 1.6, points: r.pts }))} /></div>
        <div className="col-span-12 xl:col-span-4">
          <table className="qt text-xs"><thead><tr><th>Instrument</th><th>Base 100 final</th><th>Performance</th><th>Vol (ann.)</th><th>Max DD</th></tr></thead>
            <tbody>{best.map((r) => <tr key={r.s} className="!cursor-default"><td><span className="mr-1.5 inline-block h-0.5 w-3 rounded align-middle" style={{ background: r.color }} />{r.name}</td><td className="num">{fmtNum(r.last, 1)}</td>
              <td className={`num ${r.perf >= 0 ? 'text-up' : 'text-down'}`}>{fmtPct(r.perf, 1)}</td><td className="num">{fmtNum(r.vol, 1)}%</td><td className="num text-down">{fmtPct(r.dd, 1)}</td></tr>)}</tbody></table>
          {best.length >= 2 && <div className="mt-2 rounded-lg border border-line px-2 py-1.5 text-2xs">Over the period, <b className="text-up">{best[0].name}</b> ends at {fmtNum(best[0].last, 0)} ({fmtPct(best[0].perf, 1)}) and <b className="text-down">{best[best.length - 1].name}</b> at {fmtNum(best[best.length - 1].last, 0)} ({fmtPct(best[best.length - 1].perf, 1)}).</div>}
        </div>
      </div>
    </Panel>
  )
}

/* =========================================================================================== correlations */

function Correlations() {
  const [w, setW] = useState('120')
  const [a, setA] = useState('^GSPC')
  const [b, setB] = useState('^TNX')
  const { data, error } = usePoll<any>(`/quant/correlation?window=${w}&a=${encodeURIComponent(a)}&b=${encodeURIComponent(b)}`, 1800000)
  const scr = usePoll<any>('/quant/screener', 900000)
  const d = data?.data
  const rows = scr.data?.data?.rows || []
  const flagged = rows.filter((r: any) => r.signals?.length)
  return (
    <div className="space-y-3">
      <div className="grid grid-cols-12 gap-3">
        <Panel className="col-span-12 xl:col-span-7" title={`Cross-asset correlation matrix — daily returns · ${w} days`} right={<Seg value={w} options={[{ v: '60', l: '60d' }, { v: '120', l: '120d' }, { v: '250', l: '250d' }]} onChange={setW} />}
          footer={d?.note || ''}>
          {!d ? (data?.error || error ? <div className="p-3"><Warning kind="error">{data?.error || error}</Warning></div> : <Skeleton rows={10} />) : (
            <div className="overflow-x-auto px-3 pb-3">
              <table className="border-separate border-spacing-0.5 text-center text-[10.5px]">
                <thead><tr><th />{d.names.map((n: string) => <th key={n} className="h-24 align-bottom"><div className="w-6 origin-bottom-left translate-x-3 -rotate-45 whitespace-nowrap text-left text-[10px] font-normal text-mute">{n}</div></th>)}</tr></thead>
                <tbody>{d.names.map((n: string, i: number) => (
                  <tr key={n}><td className="whitespace-nowrap pr-1 text-right text-[10.5px] text-mute">{n}</td>
                    {d.matrix[i].map((v: number | null, j: number) => <td key={j} className="num h-6 w-9 rounded-sm" style={i === j ? { background: 'rgb(var(--down) / .8)', color: 'white' } : heat(v == null ? null : -v, 1)} title={`${n} vs ${d.names[j]}: ${v}`}>{v == null ? '—' : fmtNum(v, 1)}</td>)}
                  </tr>))}</tbody>
              </table>
              <div className="mt-1 text-2xs text-faint">Red = positive correlation, green = negative (diversifying).</div>
            </div>
          )}
        </Panel>
        <Panel className="col-span-12 xl:col-span-5" title="Rolling 60-day correlation"
          footer={d?.stats ? `Last ${fmtSigned(d.stats.last, 2)} · 2-year mean ${fmtSigned(d.stats.mean, 2)} · min ${fmtSigned(d.stats.min, 2)} / max ${fmtSigned(d.stats.max, 2)}. Example: S&P 500 vs change in the 10Y — a negative correlation means rising yields weigh on equities (inflationary regime), so bonds hedge an equity portfolio poorly.` : ''}>
          <div className="flex flex-wrap gap-2 px-3">
            {[[a, setA, 'Asset A'], [b, setB, 'Asset B']].map(([v, set, l]: any) => (
              <label key={l} className="text-2xs text-faint">{l}<select className="input mt-0.5 block" value={v} onChange={(e) => set(e.target.value)}>
                {(d?.assets || []).map((x: any) => <option key={x.symbol} value={x.symbol}>{x.name} ({x.symbol})</option>)}</select></label>))}
          </div>
          <div className="px-3 pb-3 pt-2">{d && <TSChart height={250} digits={2} hlines={[{ y: 0 }]} yLabel="correlation" legend={false} series={[{ name: `ρ 60d ${d.a_name} / ${d.b_name}`, color: 'var(--series-4)', points: d.rolling }]} />}</div>
        </Panel>
      </div>
      <Panel title="Technical signal screener (RSI, z-score, 52-week highs/lows, ≥ 2σ shocks, MA crosses)"
        footer="RSI ≥ 70 / ≤ 30 · |z-score 50d| ≥ 2 · within 0.5% of the 52-week high/low · daily move ≥ 2σ of the last year · 50/200-day moving-average cross in the last 10 sessions. Source: Yahoo Finance daily closes.">
        {scr.data?.data ? (
          <>
            <div className="flex flex-wrap gap-1.5 px-3 pt-2">{flagged.length ? flagged.map((r: any) => (
              <span key={r.symbol} className="rounded-md border border-line px-2 py-0.5 text-2xs"><b>{r.name}</b>: {r.signals.join(' · ')}</span>)) : <span className="text-2xs text-faint">No active signal.</span>}</div>
            <div className="pt-2"><LineStatsTable rows={rows} /></div>
          </>
        ) : <Skeleton rows={8} />}
      </Panel>
    </div>
  )
}

/* =========================================================================================== backtests */

function Backtests() {
  const [since, setSince] = useState(2016)
  const [view, setView] = useState<'table' | 'rank'>('table')
  const { data, error } = usePoll<any>(`/quant/calendar?since=${since}`, 0)
  const d = data?.data
  const years = d ? Array.from({ length: d.current_year - since + 1 }, (_, i) => since + i) : []
  return (
    <Panel title="Asset-class returns by calendar year"
      right={<div className="flex items-center gap-3"><label className="flex items-center gap-2 text-2xs text-faint">Since <b className="text-warn">{since}</b>
        <input type="range" min={2000} max={(d?.current_year || 2026) - 1} value={since} onChange={(e) => setSince(Number(e.target.value))} /></label>
        <Seg value={view} options={[{ v: 'table', l: 'Table' }, { v: 'rank', l: 'Ranking by year' }]} onChange={(v) => setView(v as any)} /></div>}
      footer={d?.note || ''}>
      {!d ? (data?.error || error ? <div className="p-3"><Warning kind="error">{data?.error || error}</Warning></div> : <Skeleton rows={12} />) : view === 'table' ? (
        <div className="overflow-x-auto p-3">
          <table className="w-full border-separate border-spacing-0.5 text-center text-[11px]">
            <thead><tr><th className="text-left text-2xs text-faint">Asset class</th>{years.map((y) => <th key={y} className="rounded-sm bg-accent/20 px-1 py-1 text-2xs">{y === d.current_year ? `${y} YTD` : y}</th>)}<th className="rounded-sm bg-accent/30 px-1 text-2xs">Cum. {since}–{d.current_year}</th><th className="rounded-sm bg-accent/30 px-1 text-2xs">Annualised</th></tr></thead>
            <tbody>{d.rows.filter((r: any) => r.years).map((r: any) => (
              <tr key={r.symbol}>
                <td className="whitespace-nowrap pr-2 text-left"><div className="font-medium">{r.name}</div><div className="text-[9.5px] text-faint">{r.symbol} · {r.kind === 'tr' ? 'total return' : 'price'}</div></td>
                {years.map((y) => { const v = r.years[String(y)]; return <td key={y} className="num rounded-sm px-1 py-1.5" style={heat(v, 30)}>{v == null ? '' : fmtSigned(v, 1) + '%'}</td> })}
                <td className="num rounded-sm bg-accent/10 px-1 font-semibold">{fmtSigned(r.cum, 1)}%</td><td className="num rounded-sm bg-accent/10 px-1">{fmtSigned(r.ann, 1)}%</td>
              </tr>))}</tbody>
          </table>
        </div>
      ) : (
        <div className="overflow-x-auto p-3">
          <table className="border-separate border-spacing-0.5 text-center text-[10px]">
            <thead><tr>{years.map((y) => <th key={y} className="rounded-sm bg-accent/20 px-1 py-1 text-2xs">{y === d.current_year ? `${y} YTD` : y}</th>)}</tr></thead>
            <tbody>{d.rows.filter((r: any) => r.years).map((_: any, k: number) => (
              <tr key={k}>{years.map((y) => {
                const ranked = d.rows.filter((r: any) => r.years?.[String(y)] != null).sort((a: any, b: any) => b.years[String(y)] - a.years[String(y)])
                const r = ranked[k]
                return <td key={y} className="w-24 rounded-sm px-1 py-1" style={r ? heat(r.years[String(y)], 30) : {}}>{r ? <><div className="truncate font-medium">{r.name}</div><div className="num">{fmtSigned(r.years[String(y)], 1)}%</div></> : ''}</td>
              })}</tr>))}</tbody>
          </table>
        </div>
      )}
    </Panel>
  )
}
