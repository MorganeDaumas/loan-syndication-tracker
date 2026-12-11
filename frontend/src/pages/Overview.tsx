import { CalendarDays, Landmark, Newspaper } from 'lucide-react'
import { Link } from 'react-router-dom'
import { BarList } from '../components/Charts'
import { QuoteTable } from '../components/QuoteTable'
import { Bp, Change, LivePrice, Panel, Pct, Skeleton, SourceLine, StatusBadge, Warning } from '../components/ui'
import { usePoll } from '../hooks/usePoll'
import { CCY_FLAG, FLAG, arrow, dirClass, fmtNum, fmtPct, fmtPrice, fmtSigned, fmtTime } from '../lib/format'
import type { Quote } from '../lib/types'
import { useQuotes } from '../store/quotes'
import { useUI } from '../store/ui'

const COUNTRY: Record<string, string> = {
  '^GSPC': 'US', '^IXIC': 'US', '^NDX': 'US', '^DJI': 'US', '^RUT': 'US', '^STOXX': 'EU', '^STOXX50E': 'EU', '^FCHI': 'FR',
  '^GDAXI': 'DE', '^FTSE': 'GB', '^IBEX': 'ES', '^SSMI': 'CH', '^N225': 'JP', '1306.T': 'JP', '^HSI': 'HK', '000300.SS': 'CN',
  '^990100-USD-STRD': 'WORLD', '^891800-USD-STRD': 'EM',
}
const NAMES: Record<string, string> = {
  '^GSPC': 'S&P 500', '^IXIC': 'Nasdaq Composite', '^NDX': 'Nasdaq 100', '^DJI': 'Dow Jones', '^RUT': 'Russell 2000',
  '^STOXX': 'STOXX Europe 600', '^STOXX50E': 'EURO STOXX 50', '^FCHI': 'CAC 40', '^GDAXI': 'DAX', '^FTSE': 'FTSE 100',
  '^IBEX': 'IBEX 35', '^SSMI': 'SMI', '^N225': 'Nikkei 225', '1306.T': 'TOPIX (ETF proxy)', '^HSI': 'Hang Seng',
  '000300.SS': 'CSI 300', '^990100-USD-STRD': 'MSCI World', '^891800-USD-STRD': 'MSCI Emerging Markets',
}

export default function Overview() {
  const { data, error, loading, updatedAt } = usePoll<any>('/overview', 20000)
  const cal = usePoll<any>('/calendar', 300000)
  const news = usePoll<any>('/news', 180000)
  const cb = usePoll<any>('/centralbanks', 1800000)
  const spreads = usePoll<any>('/rates/spreads', 600000)
  const curves = usePoll<any>('/rates/curves', 1800000)
  const quotes = useQuotes((s) => s.quotes)
  const openDrawer = useUI((s) => s.openDrawer)

  if (loading && !data) return <Skeleton rows={14} />
  if (error && !data) return <Warning kind="error">Cannot reach the local data server: {error}</Warning>
  const q = (s: string): Quote | undefined => quotes[s] || data?.snapshot?.find((x: Quote) => x.symbol === s)

  const de = curves.data?.DE?.data?.snapshots?.current?.points as { tenor: number; yield: number }[] | undefined
  const dePrev = curves.data?.DE?.data?.snapshots?.prev_day?.points as { tenor: number; yield: number }[] | undefined
  const bund10 = de?.find((p) => p.tenor === 10)
  const bund10p = dePrev?.find((p) => p.tenor === 10)
  const bund2 = de?.find((p) => p.tenor === 2)
  const bund2p = dePrev?.find((p) => p.tenor === 2)

  return (
    <div className="space-y-3">
      <Briefing data={data} q={q} bund={bund10 ? { v: bund10.yield, chg: bund10p ? (bund10.yield - bund10p.yield) * 100 : null, date: curves.data?.DE?.data?.snapshots?.current?.date } : null} />

      <KpiStrip q={q} />

      <div className="grid grid-cols-12 gap-3">
        <Panel className="col-span-12 2xl:col-span-8" title="Global market snapshot"
          footer={<SourceLine source="Yahoo Finance" status="per-row data status shown (RT / delayed)" updated={updatedAt} />}>
          <QuoteTable
            rows={(data?.snapshot || []).map((x: Quote) => ({ symbol: x.symbol, name: NAMES[x.symbol] || x.name, country: COUNTRY[x.symbol], quote: x, sub: x.exchange || x.symbol }))}
            cols={['name', 'price', 'change', 'pct', 'prev', 'open', 'range', 'w52bar', 'volume', 'time', 'status']}
            dense
          />
        </Panel>
        <div className="col-span-12 grid grid-cols-1 gap-3 md:grid-cols-2 2xl:col-span-4 2xl:grid-cols-1">
          <Panel title="Best & worst indices (today)">
            <div className="px-3 pb-3">
              <BarList onClick={openDrawer} items={[...(data?.best_indices || []).slice(0, 5), ...(data?.worst_indices || []).slice(0, 5).reverse()].map((x: Quote) => ({ key: x.symbol, label: <span>{FLAG[(x as any).country || COUNTRY[x.symbol]] || ''} {x.name}</span>, value: quotes[x.symbol]?.change_pct ?? x.change_pct }))} />
            </div>
          </Panel>
          <RiskPanel risk={data?.risk} />
        </div>
      </div>

      <div className="grid grid-cols-12 gap-3">
        <Panel className="col-span-12 md:col-span-6 2xl:col-span-3" title="FX & USD strength" right={<Link to="/fx" className="text-2xs text-accent">FX desk →</Link>}>
          <QuoteTable rows={(data?.fx || []).map((x: Quote) => ({ symbol: x.symbol, name: x.name, sub: '' }))} cols={['name', 'price', 'pct', 'pips']} dense />
          <div className="px-3.5 py-2">
            <div className="mb-1 text-2xs uppercase tracking-wider text-faint">G8 strength today (calculated)</div>
            <div className="flex gap-1">
              {(data?.strength?.ranking || []).map((c: string) => {
                const v = data.strength.scores[c]
                return (
                  <div key={c} className="flex-1 rounded-md py-1 text-center" style={{ background: v >= 0 ? `rgb(var(--up) / ${0.12 + Math.min(Math.abs(v) / 0.8, 1) * 0.5})` : `rgb(var(--down) / ${0.12 + Math.min(Math.abs(v) / 0.8, 1) * 0.5})` }}>
                    <div className="text-[10px] font-semibold">{c}</div>
                    <div className="num text-[9px]">{fmtSigned(v, 2)}</div>
                  </div>
                )
              })}
            </div>
          </div>
        </Panel>
        <Panel className="col-span-12 md:col-span-6 2xl:col-span-3" title="Rates" right={<Link to="/rates" className="text-2xs text-accent">Fixed income →</Link>}
          footer="UST: Cboe yield indices / CME 2Y yield future (delayed) · Bund: Bundesbank (EOD)">
          <table className="qt text-xs">
            <thead><tr><th>Yield</th><th>Level</th><th>Chg (bp)</th><th>Data</th></tr></thead>
            <tbody>
              {(data?.rates || []).map((x: Quote) => {
                const lq = quotes[x.symbol] || x
                return (
                  <tr key={x.symbol} onClick={() => openDrawer(x.symbol, x.name)}>
                    <td>{FLAG.US} {x.name.replace(' Treasury yield', '').replace('US ', 'UST ').replace(' (CME micro yield future)', '*')}</td>
                    <td className="num font-medium">{fmtNum(lq.price, 3)}%</td>
                    <td><Bp v={lq.change != null ? lq.change * 100 : null} /></td>
                    <td><StatusBadge status={lq.status} compact /></td>
                  </tr>
                )
              })}
              {bund2 && <tr onClick={() => openDrawer('BBK:2', 'German Schatz 2Y')}><td>{FLAG.DE} Schatz 2Y</td><td className="num font-medium">{fmtNum(bund2.yield, 3)}%</td><td><Bp v={bund2p ? (bund2.yield - bund2p.yield) * 100 : null} /></td><td><span className="chip !py-0 !text-[9px]">EOD</span></td></tr>}
              {bund10 && <tr onClick={() => openDrawer('BBK:10', 'German Bund 10Y')}><td>{FLAG.DE} Bund 10Y</td><td className="num font-medium">{fmtNum(bund10.yield, 3)}%</td><td><Bp v={bund10p ? (bund10.yield - bund10p.yield) * 100 : null} /></td><td><span className="chip !py-0 !text-[9px]">EOD</span></td></tr>}
            </tbody>
          </table>
          <div className="space-y-1 px-3.5 py-2 text-2xs">
            {spreads.data?.intraday && <div className="flex justify-between"><span className="text-mute">US 2s10s (intraday, indicative)</span><span className={`num ${dirClass(spreads.data.intraday.bp)}`}>{fmtSigned(spreads.data.intraday.bp, 1)} bp</span></div>}
            {(spreads.data?.data || []).slice(0, 5).map((s: any) => (
              <div key={s.name} className="flex justify-between gap-2"><span className="truncate text-mute">{s.name}{s.frequency === 'Monthly' ? ' (m)' : ''}</span><span className="num">{fmtNum(s.bp, 1)} bp <Bp v={s.frequency === 'Monthly' ? s.chg_1m : s.chg_1d} className="text-[10px]" /></span></div>
            ))}
          </div>
        </Panel>
        <Panel className="col-span-12 md:col-span-6 2xl:col-span-3" title="Commodities" right={<Link to="/commodities" className="text-2xs text-accent">All →</Link>}>
          <QuoteTable rows={(data?.commodities || []).map((x: Quote) => ({ symbol: x.symbol, name: x.name, sub: x.unit }))} cols={['name', 'price', 'pct', 'status']} dense />
        </Panel>
        <Panel className="col-span-12 md:col-span-6 2xl:col-span-3" title="Volatility & crypto" right={<Link to="/volatility" className="text-2xs text-accent">Vol desk →</Link>}>
          <QuoteTable rows={(data?.vol || []).map((x: Quote) => ({ symbol: x.symbol, name: x.name.split('(')[0], sub: '' }))} cols={['name', 'price', 'pct']} dense />
          <div className="border-t border-line/60" />
          <QuoteTable rows={(data?.crypto || []).map((x: Quote) => ({ symbol: x.symbol, name: x.name, sub: '' }))} cols={['name', 'price', 'pct']} dense />
        </Panel>
      </div>

      <div className="grid grid-cols-12 gap-3">
        <Panel className="col-span-12 lg:col-span-4" title="Index futures & sessions">
          <QuoteTable rows={(data?.futures || []).map((x: Quote) => ({ symbol: x.symbol, name: x.name, sub: x.symbol }))} cols={['name', 'price', 'pct', 'time', 'status']} dense />
          <div className="grid grid-cols-3 gap-2 p-3">
            {(data?.sessions || []).map((s: any) => (
              <div key={s.label} className="rounded-lg border border-line bg-panel2/60 px-2 py-1.5">
                <div className="flex items-center gap-1.5 text-2xs"><span className={`h-1.5 w-1.5 rounded-full ${s.open ? 'bg-up' : 'bg-flat/60'}`} /><span className="truncate text-mute">{s.label}</span></div>
                <div className="num text-xs">{s.local_time} <span className="text-2xs text-faint">{s.open ? 'open' : 'closed'}</span></div>
              </div>
            ))}
          </div>
        </Panel>
        <Panel className="col-span-12 lg:col-span-4" title="Biggest movers (monitored stocks)" right={<Link to="/stocks" className="text-2xs text-accent">Screener →</Link>}>
          <div className="grid grid-cols-2 gap-0">
            <QuoteTable rows={(data?.gainers || []).slice(0, 7).map((x: Quote) => ({ symbol: x.symbol, name: x.name, sub: x.symbol }))} cols={['name', 'pct']} dense />
            <QuoteTable rows={(data?.losers || []).slice(0, 7).map((x: Quote) => ({ symbol: x.symbol, name: x.name, sub: x.symbol }))} cols={['name', 'pct']} dense />
          </div>
        </Panel>
        <Panel className="col-span-12 lg:col-span-4" title="US sector performance (SPDR ETFs)">
          <div className="px-3 pb-3">
            <BarList onClick={openDrawer} items={[...(data?.sectors || [])].sort((a: Quote, b: Quote) => (b.change_pct ?? 0) - (a.change_pct ?? 0)).map((x: Quote) => ({ key: x.symbol, label: x.sector || x.symbol, value: quotes[x.symbol]?.change_pct ?? x.change_pct }))} />
          </div>
        </Panel>
      </div>

      <div className="grid grid-cols-12 gap-3">
        <Panel className="col-span-12 lg:col-span-5" title={<span className="inline-flex items-center gap-1.5"><CalendarDays size={12} /> Economic releases — today & tomorrow</span>}
          right={<Link to="/calendar" className="text-2xs text-accent">Calendar →</Link>}>
          <TodayCalendar events={cal.data?.data?.events || []} />
        </Panel>
        <Panel className="col-span-12 lg:col-span-3" title={<span className="inline-flex items-center gap-1.5"><Landmark size={12} /> Central banks</span>}
          right={<Link to="/rates" className="text-2xs text-accent">Details →</Link>}>
          <div className="divide-y divide-line/60">
            {(cb.data?.banks || []).map((b: any) => (
              <div key={b.code} className="flex items-center gap-2 px-3.5 py-1.5 text-xs">
                <span>{FLAG[b.country]}</span>
                <span className="w-10 font-medium">{b.short}</span>
                <span className={`num w-14 font-semibold ${b.checks?.status === 'warning' ? 'text-warn' : ''}`} title={b.checks?.messages?.join(' ') || b.data_status}>{b.checks?.status === 'warning' ? '⚠ ' : ''}{b.rate != null ? `${fmtNum(b.lower != null ? b.lower : b.rate, 2)}${b.lower != null ? '–' + fmtNum(b.rate, 2) : ''}%` : '—'}</span>
                <span className="flex-1 truncate text-right text-2xs text-mute">
                  {b.next_meeting ? `next ${new Date(b.next_meeting.date + 'T12:00:00').toLocaleDateString('en-GB', { day: '2-digit', month: 'short' })}` : ''}
                </span>
              </div>
            ))}
          </div>
        </Panel>
        <Panel className="col-span-12 lg:col-span-4" title={<span className="inline-flex items-center gap-1.5"><Newspaper size={12} /> Top headlines</span>}
          right={<Link to="/news" className="text-2xs text-accent">News →</Link>}>
          <div className="max-h-[300px] divide-y divide-line/60 overflow-y-auto">
            {(news.data?.data?.items || []).filter((n: any) => n.importance !== 'low').slice(0, 14).map((n: any) => (
              <a key={n.id} href={n.link} target="_blank" rel="noreferrer" className="block px-3.5 py-1.5 hover:bg-panel2">
                <div className="line-clamp-2 text-xs leading-snug">{n.importance === 'high' && <span className="mr-1 rounded bg-down/15 px-1 text-[9px] font-semibold text-down">HIGH</span>}{n.title}</div>
                <div className="mt-0.5 text-2xs text-faint">{n.source} · {fmtTime(n.ts)}</div>
              </a>
            ))}
            {news.error && <div className="p-3"><Warning kind="error">News unavailable: {news.error}</Warning></div>}
          </div>
        </Panel>
      </div>
    </div>
  )
}

function KpiStrip({ q }: { q: (s: string) => Quote | undefined }) {
  const openDrawer = useUI((s) => s.openDrawer)
  const items = [
    ['^GSPC', 'S&P 500'], ['^STOXX50E', 'EURO STOXX 50'], ['^FCHI', 'CAC 40'], ['^N225', 'Nikkei 225'], ['EURUSD=X', 'EUR/USD'],
    ['USDJPY=X', 'USD/JPY'], ['^TNX', 'UST 10Y %'], ['GC=F', 'Gold'], ['BZ=F', 'Brent'], ['^VIX', 'VIX'], ['BTC-USD', 'Bitcoin'],
  ]
  return (
    <div className="grid grid-cols-2 gap-2 sm:grid-cols-4 lg:grid-cols-6 xl:grid-cols-11">
      {items.map(([s, l]) => {
        const x = q(s)
        return (
          <button key={s} onClick={() => openDrawer(s, l)} className="panel group px-3 py-2 text-left hover:border-accent/50">
            <div className="flex items-center justify-between text-2xs text-faint"><span>{l}</span><StatusBadge status={x?.status} compact /></div>
            <div className="mt-0.5 text-[15px] font-semibold tracking-tight"><LivePrice symbol={s} fallback={x} /></div>
            <Change pct={x?.change_pct} className="text-2xs" />
          </button>
        )
      })}
    </div>
  )
}

function Briefing({ data, q, bund }: { data: any; q: (s: string) => Quote | undefined; bund: { v: number; chg: number | null; date?: string } | null }) {
  const p = (s: string) => q(s)?.change_pct
  const line = (label: string, syms: [string, string][]) => (
    <div className="flex flex-wrap items-baseline gap-x-3 gap-y-0.5">
      <span className="w-[86px] shrink-0 text-2xs font-semibold uppercase tracking-wider text-faint">{label}</span>
      {syms.map(([s, n]) => {
        const x = q(s)
        if (!x || x.price == null) return null
        return (
          <span key={s} className="text-xs">
            <span className="text-mute">{n}</span> <span className="num">{fmtPrice(x)}</span>{' '}
            <span className={`num ${dirClass(x.change_pct)}`}>{arrow(x.change_pct)}{fmtPct(x.change_pct)}</span>
            {x.status?.closed && <span className="text-[9px] text-faint"> (close)</span>}
          </span>
        )
      })}
    </div>
  )
  const asia = [p('^N225'), p('^HSI'), p('000300.SS'), p('^KS11')].filter((v) => v != null) as number[]
  const avgAsia = asia.length ? asia.reduce((a, b) => a + b, 0) / asia.length : null
  const tnx = q('^TNX')
  return (
    <Panel title={<span>Morning briefing · {new Date().toLocaleDateString('en-GB', { weekday: 'long', day: 'numeric', month: 'long' })}</span>}
      right={data?.risk?.regime && <span className={`chip ${data.risk.score > 15 ? 'text-up border-up/40' : data.risk.score < -15 ? 'text-down border-down/40' : ''}`}>{data.risk.regime}</span>}>
      <div className="space-y-1.5 px-3.5 pb-3">
        {line('Asia', [['^N225', 'Nikkei'], ['^HSI', 'Hang Seng'], ['000300.SS', 'CSI 300'], ['^KS11', 'KOSPI'], ['^NSEI', 'Nifty'], ['^AXJO', 'ASX']])}
        {line('Europe', [['^STOXX50E', 'SX5E'], ['^STOXX', 'SXXP'], ['^FCHI', 'CAC'], ['^GDAXI', 'DAX'], ['^FTSE', 'FTSE'], ['^IBEX', 'IBEX'], ['FTSEMIB.MI', 'MIB'], ['^SSMI', 'SMI']])}
        {line('Wall Street', [['^GSPC', 'S&P'], ['^NDX', 'NDX'], ['^DJI', 'Dow'], ['^RUT', 'R2K'], ['ES=F', 'ES fut'], ['NQ=F', 'NQ fut']])}
        {line('FX', [['EURUSD=X', 'EUR/USD'], ['USDJPY=X', 'USD/JPY'], ['GBPUSD=X', 'GBP/USD'], ['EURCHF=X', 'EUR/CHF'], ['DX-Y.NYB', 'DXY']])}
        <div className="flex flex-wrap items-baseline gap-x-3 gap-y-0.5">
          <span className="w-[86px] shrink-0 text-2xs font-semibold uppercase tracking-wider text-faint">Rates</span>
          {tnx?.price != null && <span className="text-xs"><span className="text-mute">UST 10Y</span> <span className="num">{fmtNum(tnx.price, 3)}%</span> <Bp v={tnx.change != null ? tnx.change * 100 : null} /></span>}
          {q('2YY=F')?.price != null && <span className="text-xs"><span className="text-mute">UST 2Y*</span> <span className="num">{fmtNum(q('2YY=F')!.price, 3)}%</span> <Bp v={q('2YY=F')!.change != null ? q('2YY=F')!.change! * 100 : null} /></span>}
          {bund && <span className="text-xs"><span className="text-mute">Bund 10Y</span> <span className="num">{fmtNum(bund.v, 2)}%</span> <Bp v={bund.chg} /> <span className="text-[9px] text-faint">(EOD {bund.date?.slice(5)})</span></span>}
        </div>
        {line('Commodities', [['GC=F', 'Gold'], ['SI=F', 'Silver'], ['BZ=F', 'Brent'], ['CL=F', 'WTI'], ['NG=F', 'HH gas'], ['TTF=F', 'TTF'], ['HG=F', 'Copper']])}
        {line('Risk', [['^VIX', 'VIX'], ['^MOVE', 'MOVE'], ['BTC-USD', 'BTC']])}
        {avgAsia != null && (
          <div className="pt-1 text-2xs text-mute">
            Asia averaged <span className={dirClass(avgAsia)}>{fmtPct(avgAsia)}</span> ·
            {' '}EUR/USD <span className={dirClass(p('EURUSD=X'))}>{fmtPct(p('EURUSD=X'))}</span> ·
            {' '}USD/JPY <span className={dirClass(p('USDJPY=X'))}>{fmtPct(p('USDJPY=X'))}</span> ·
            {' '}Gold <span className={dirClass(p('GC=F'))}>{fmtPct(p('GC=F'))}</span> ·
            {' '}Brent <span className={dirClass(p('BZ=F'))}>{fmtPct(p('BZ=F'))}</span>
            {' '}— generated automatically from live data; “(close)” marks markets whose session has ended.
          </div>
        )}
      </div>
    </Panel>
  )
}

function RiskPanel({ risk }: { risk: any }) {
  if (!risk) return null
  const s = risk.score ?? 0
  return (
    <Panel title="Risk-on / risk-off gauge" footer={risk.method}>
      <div className="px-3.5 pb-2">
        <div className="flex items-baseline justify-between">
          <div className={`text-lg font-semibold ${s > 15 ? 'text-up' : s < -15 ? 'text-down' : 'text-flat'}`}>{risk.regime || '—'}</div>
          <div className="num text-xs text-mute">score {fmtSigned(risk.score, 0)}</div>
        </div>
        <div className="relative mt-1.5 h-2 rounded-full bg-gradient-to-r from-down/70 via-flat/40 to-up/70">
          <div className="absolute top-1/2 h-4 w-1.5 -translate-y-1/2 rounded-full border-2 border-panel bg-ink" style={{ left: `calc(${(s + 100) / 2}% - 3px)` }} />
        </div>
        <div className="mt-0.5 flex justify-between text-[9px] text-faint"><span>Risk-off</span><span>Neutral</span><span>Risk-on</span></div>
        <div className="mt-2 grid grid-cols-1 gap-0.5">
          {risk.signals.map((g: any) => (
            <div key={g.name} className="flex items-center gap-2 text-2xs" title={g.detail}>
              <span className={`w-3 text-center ${g.vote > 0 ? 'text-up' : g.vote < 0 ? 'text-down' : 'text-flat'}`}>{g.vote > 0 ? '▲' : g.vote < 0 ? '▼' : '■'}</span>
              <span className="flex-1 truncate text-mute">{g.name}</span>
              <span className="num">{fmtNum(g.value, 2)}</span>
            </div>
          ))}
        </div>
      </div>
    </Panel>
  )
}

function TodayCalendar({ events }: { events: any[] }) {
  const now = Date.now() / 1000
  const start = new Date()
  start.setHours(0, 0, 0, 0)
  const end = start.getTime() / 1000 + 2 * 86400
  const evs = events.filter((e) => e.ts >= start.getTime() / 1000 && e.ts < end && (e.impact === 'high' || e.impact === 'medium')).slice(0, 30)
  if (!evs.length) return <div className="p-4 text-xs text-faint">No medium/high-impact releases scheduled today or tomorrow.</div>
  return (
    <div className="max-h-[300px] overflow-y-auto">
      <table className="qt text-xs">
        <thead><tr><th>Time</th><th className="!text-left">Event</th><th>Act.</th><th>Cons.</th><th>Prev.</th></tr></thead>
        <tbody>
          {evs.map((e) => (
            <tr key={e.id} className={e.ts < now ? 'opacity-60' : ''}>
              <td className="num !text-left text-mute">{new Date(e.ts * 1000).toLocaleString('en-GB', { weekday: 'short', hour: '2-digit', minute: '2-digit' })}</td>
              <td className="!text-left">
                <span className={`mr-1.5 inline-block h-1.5 w-1.5 rounded-full ${e.impact === 'high' ? 'bg-down' : 'bg-warn'}`} />
                <span className="mr-1">{CCY_FLAG[e.currency] || ''}</span>{e.title}
              </td>
              <td className="num font-medium" title={e.actual_source || (e.actual ? 'Forex Factory feed' : '')}>{e.actual || '—'}{e.actual_source && <span className="ml-0.5 text-[8px] text-accent">●</span>}</td>
              <td className="num text-mute">{e.forecast || '—'}</td>
              <td className="num text-faint">{e.previous || '—'}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  )
}
