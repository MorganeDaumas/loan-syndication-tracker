import { ExternalLink } from 'lucide-react'
import type { ReactNode } from 'react'
import { NavLink } from 'react-router-dom'
import { Bp, LivePrice, PageHeader, Panel, Pct, Skeleton, StatusBadge, Warning } from '../components/ui'
import { usePoll } from '../hooks/usePoll'
import { FLAG, ago, fmtDate, fmtNum } from '../lib/format'
import { useQuotes } from '../store/quotes'
import { useUI } from '../store/ui'

/** Desk Overview: the first screen of the morning – cost of money, appetite for credit, headlines, agenda. */

function Tile({ label, value, sub, title }: { label: ReactNode; value: ReactNode; sub?: ReactNode; title?: string }) {
  return (
    <div className="panel px-3 py-2" title={title}>
      <div className="truncate text-2xs text-faint">{label}</div>
      <div className="num text-[15px] font-semibold">{value}</div>
      <div className="truncate text-2xs text-mute">{sub ?? ' '}</div>
    </div>
  )
}

const UNAVAILABLE = <span className="text-faint">unavailable</span>

export default function Desk() {
  const { data, loading, error } = usePoll<any>('/ls/desk', 20000)
  const quotes = useQuotes((s) => s.quotes)
  const openDrawer = useUI((s) => s.openDrawer)
  if (loading && !data) return <Skeleton rows={18} />
  if (error && !data) return <Warning kind="error">Desk data unavailable: {error}</Warning>

  const b = data?.benchmarks || {}
  const eur = (b.euribor?.data?.tenors || []) as any[]
  const e3m = eur.find((t) => t.code === '3M')
  const rfr = ((b.rfr || []) as any[]).map((x) => ({ env: x, row: x?.data }))
  const byCode = (c: string) => rfr.find((x) => x.row?.code === c)
  const banks = (b.central_banks?.banks || []) as any[]
  const bank = (c: string) => banks.find((x) => x.code === c)
  const tnx = quotes['^TNX'] || (data?.markets || []).find((q: any) => q.symbol === '^TNX')

  const rateTile = (label: ReactNode, row: any, src: string) => (
    <Tile label={label} title={src}
      value={row?.value != null ? `${fmtNum(row.value, 3)}%` : UNAVAILABLE}
      sub={row?.value != null ? <><Bp v={row.chg_1d_bp} className="text-2xs" /> · {fmtDate(row.date)}</> : undefined} />
  )
  const cbTile = (code: string, label: string) => {
    const x = bank(code)
    const val = x?.rate != null ? (x.lower != null ? `${fmtNum(x.lower, 2)}–${fmtNum(x.rate, 2)}%` : `${fmtNum(x.rate, 2)}%`) : UNAVAILABLE
    return (
      <Tile label={<>{FLAG[x?.country] || ''} {label}</>} value={val}
        sub={x?.checks?.status === 'warning' ? <span className="text-warn">sources disagree – see Rates</span>
          : x?.next_meeting ? <>next {fmtDate(x.next_meeting.date)}</> : undefined} />
    )
  }

  return (
    <div className="space-y-3">
      <PageHeader title="Desk overview"
        subtitle="What a loan syndication desk checks first: the cost of money, investors' appetite for credit, today's credit headlines and the agenda" />

      <div className="grid grid-cols-2 gap-2 sm:grid-cols-3 lg:grid-cols-6 2xl:grid-cols-11">
        {rateTile(<>{FLAG.EU} Euribor 3M</>, e3m, 'Bank of Finland, Euribor® © EMMI – 24 h delay')}
        {rateTile(<>{FLAG.EU} €STR</>, byCode('ESTR')?.row, 'ECB')}
        {rateTile(<>{FLAG.US} SOFR</>, byCode('SOFR')?.row, 'NY Fed via FRED')}
        {rateTile(<>{FLAG.GB} SONIA</>, byCode('SONIA')?.row, 'Bank of England')}
        {cbTile('ECB', 'ECB deposit rate')}
        {cbTile('FED', 'Fed funds target')}
        {cbTile('BOE', 'BoE Bank Rate')}
        <Tile label={<>{FLAG.DE} Bund 10Y</>} title={data?.bund10?.source}
          value={data?.bund10?.value != null ? `${fmtNum(data.bund10.value, 3)}%` : UNAVAILABLE}
          sub={data?.bund10?.value != null ? <><Bp v={data.bund10.chg_1d_bp} className="text-2xs" /> · {fmtDate(data.bund10.date)}</> : undefined} />
        <button onClick={() => tnx && openDrawer('^TNX', 'US 10Y yield')} className="text-left">
          <Tile label={<span className="flex items-center justify-between">{FLAG.US} UST 10Y <StatusBadge status={tnx?.status} compact /></span>}
            value={tnx?.price != null ? `${fmtNum(tnx.price, 3)}%` : UNAVAILABLE}
            sub={tnx?.change != null ? <Bp v={tnx.change * 100} className="text-2xs" /> : undefined} />
        </button>
        {(['EURUSD=X', 'EURGBP=X'] as const).map((s) => {
          const q = quotes[s] || (data?.markets || []).find((m: any) => m.symbol === s)
          return (
            <button key={s} onClick={() => openDrawer(s)} className="text-left">
              <Tile label={<span className="flex items-center justify-between">{s.replace('=X', '').replace(/(...)(...)/, '$1/$2')} <StatusBadge status={q?.status} compact /></span>}
                value={q ? <LivePrice symbol={s} fallback={q} /> : UNAVAILABLE}
                sub={q?.change_pct != null ? <Pct v={q.change_pct} className="text-2xs" /> : undefined} />
            </button>
          )
        })}
      </div>

      <div className="grid grid-cols-12 gap-3">
        <Panel className="col-span-12 xl:col-span-5" title="Appetite for credit (listed proxies)"
          right={<NavLink to="/credit" className="text-2xs text-faint hover:text-accent">Credit markets →</NavLink>}
          footer="Daily move of listed loan, CLO, high-yield and investment-grade ETFs (Yahoo Finance, exchange-delayed). Proxies, not the loan indices themselves.">
          <table className="qt">
            <thead><tr><th>Segment</th><th>ETF</th><th>Last</th><th>Day</th><th></th></tr></thead>
            <tbody>
              {(data?.etfs || []).map((e: any) => {
                const q = quotes[e.symbol] || e.quote
                return (
                  <tr key={e.symbol} onClick={() => openDrawer(e.symbol, e.name)} title={e.name}>
                    <td><span className="text-mute">{e.segment}</span> <span className="text-2xs text-faint">{e.region}</span></td>
                    <td className="font-medium">{e.symbol}</td>
                    <td>{q?.price != null ? <LivePrice symbol={e.symbol} fallback={q} /> : UNAVAILABLE}</td>
                    <td>{q?.change_pct != null ? <Pct v={q.change_pct} /> : '—'}</td>
                    <td><StatusBadge status={q?.status} compact /></td>
                  </tr>
                )
              })}
            </tbody>
          </table>
        </Panel>

        <Panel className="col-span-12 md:col-span-6 xl:col-span-4" title="Credit headlines" footer={data?.news_note}>
          <div className="max-h-[420px] divide-y divide-line/60 overflow-y-auto">
            {(data?.news || []).length === 0 && <div className="px-3.5 py-3 text-2xs text-faint">No credit-related headline in the feeds right now.</div>}
            {(data?.news || []).map((n: any) => (
              <a key={n.id} href={n.link} target="_blank" rel="noreferrer" className="block px-3.5 py-2 hover:bg-panel2">
                <div className="text-xs leading-snug text-ink">{n.title} <ExternalLink size={10} className="inline text-faint" /></div>
                <div className="mt-0.5 text-2xs text-faint">{n.source}{n.via ? ` · via ${n.via}` : ''} · {ago(n.ts)}</div>
              </a>
            ))}
          </div>
        </Panel>

        <Panel className="col-span-12 md:col-span-6 xl:col-span-3" title="Agenda · next 10 days"
          right={<NavLink to="/calendar" className="text-2xs text-faint hover:text-accent">Calendar →</NavLink>}
          footer="Central-bank decisions from official calendars; high-impact releases from the Forex Factory feed. Times in your timezone.">
          <div className="max-h-[420px] divide-y divide-line/60 overflow-y-auto">
            {(data?.agenda || []).length === 0 && <div className="px-3.5 py-3 text-2xs text-faint">Nothing high-impact scheduled.</div>}
            {(data?.agenda || []).map((a: any, i: number) => (
              <div key={i} className="px-3.5 py-2">
                <div className="text-2xs text-faint">{new Date(a.ts * 1000).toLocaleString('en-GB', { weekday: 'short', day: '2-digit', month: 'short', hour: '2-digit', minute: '2-digit' })}{a.approx_time ? ' (approx.)' : ''}</div>
                <div className={`text-xs ${a.kind === 'central_bank' ? 'font-medium text-accent' : 'text-ink'}`}>{FLAG[a.country] || ''} {a.title}</div>
                {a.kind === 'data' && (a.forecast || a.previous || a.actual) && (
                  <div className="num text-2xs text-mute">{a.actual ? `actual ${a.actual} · ` : ''}{a.forecast ? `cons. ${a.forecast} · ` : ''}{a.previous ? `prev. ${a.previous}` : ''}</div>
                )}
              </div>
            ))}
          </div>
        </Panel>
      </div>

      <Panel title="Markets backdrop" footer="Yahoo Finance quotes; the badge on each line shows real-time (RT) or the exchange delay.">
        <div className="grid grid-cols-2 gap-x-6 gap-y-1 px-3.5 pb-3 sm:grid-cols-3 lg:grid-cols-5">
          {(data?.markets || []).filter((q: any) => !['EURUSD=X', 'EURGBP=X', '^TNX'].includes(q.symbol)).map((m: any) => {
            const q = quotes[m.symbol] || m
            return (
              <button key={m.symbol} onClick={() => openDrawer(m.symbol, m.name)} className="flex items-center justify-between gap-2 rounded-lg px-1 py-1 text-left hover:bg-panel2">
                <span className="truncate text-xs text-mute">{m.name}</span>
                <span className="flex items-center gap-1.5 text-xs"><LivePrice symbol={m.symbol} fallback={q} /><Pct v={q.change_pct} /><StatusBadge status={q.status} compact /></span>
              </button>
            )
          })}
        </div>
      </Panel>
      {data?.ts && <div className="text-right text-2xs text-faint">Page data assembled {ago(data.ts)} · refreshes every 20 s</div>}
    </div>
  )
}
