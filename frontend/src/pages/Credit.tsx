import { useMemo, useState } from 'react'
import { LineChart } from '../components/Charts'
import { ExtLink, LivePrice, PageHeader, Panel, Pct, Seg, Skeleton, SourceLine, Spark, StatusBadge, Warning } from '../components/ui'
import { usePoll } from '../hooks/usePoll'
import { fmtDate, fmtNum, fmtSigned } from '../lib/format'
import { useQuotes } from '../store/quotes'
import { useUI } from '../store/ui'

/** Credit Markets: is the market buying credit? Listed ETFs as daily proxies for leveraged loans,
 *  CLOs, high yield and investment grade. ICE BofA spreads are linked, not copied (licence). */

const SEGMENTS = ['All', 'Leveraged loans', 'CLO', 'High yield', 'Investment grade'] as const
type Seg_ = (typeof SEGMENTS)[number]

export default function Credit() {
  const { data, loading, error, updatedAt } = usePoll<any>('/ls/credit', 20000)
  const quotes = useQuotes((s) => s.quotes)
  const openDrawer = useUI((s) => s.openDrawer)
  const [seg, setSeg] = useState<Seg_>('All')
  const etfs: any[] = data?.etfs || []
  const shown = etfs.filter((e) => seg === 'All' || e.segment === seg)

  const perf = useMemo(() => shown.map((e, i) => {
    const s: [string, number][] = e.history?.data?.series || []
    const base = s.length ? s[0][1] : null
    return { name: e.symbol, color: `var(--series-${(i % 8) + 1})`, points: base ? s.map(([t, v]) => ({ t, v: (v / base) * 100 })) : [] }
  }).filter((x) => x.points.length > 1), [shown])

  if (loading && !data) return <Skeleton rows={16} />
  if (error && !data) return <Warning kind="error">Credit data unavailable: {error}</Warning>

  const tr = (v: number | null | undefined) => (v == null ? <span className="text-faint">—</span> : <Pct v={v} arrowOn={false} />)

  return (
    <div className="space-y-3">
      <PageHeader title="Credit markets"
        subtitle="Is the market buying credit? When loan, CLO and high-yield funds fall, syndications get harder and margins widen." />

      <Panel title="Credit segments through listed ETFs" right={<Seg value={seg} options={SEGMENTS as unknown as Seg_[]} onChange={setSeg} />}
        footer={<SourceLine source={data?.etf_source} updated={updatedAt} extra={<span>· {data?.etf_note}</span>} />}>
        <div className="overflow-x-auto">
          <table className="qt">
            <thead><tr><th>ETF</th><th>Segment</th><th>Region</th><th>Last</th><th>Day</th><th></th><th>1M TR</th><th>3M TR</th><th>YTD TR</th><th>1Y TR</th><th>From 52w high</th><th>1 year</th></tr></thead>
            <tbody>
              {shown.map((e) => {
                const q = quotes[e.symbol] || e.quote
                const h = e.history?.data
                return (
                  <tr key={e.symbol} onClick={() => openDrawer(e.symbol, e.name)} title={e.name}>
                    <td><span className="font-medium">{e.symbol}</span> <span className="text-2xs text-faint">{e.name}</span></td>
                    <td className="text-mute">{e.segment}</td>
                    <td className="text-mute">{e.region}</td>
                    <td>{q?.price != null ? <><LivePrice symbol={e.symbol} fallback={q} /> <span className="text-2xs text-faint">{q.currency}</span></> : <span className="text-faint">unavailable</span>}</td>
                    <td>{q?.change_pct != null ? <Pct v={q.change_pct} /> : '—'}</td>
                    <td><StatusBadge status={q?.status} compact /></td>
                    <td>{tr(h?.tr_1m)}</td><td>{tr(h?.tr_3m)}</td><td>{tr(h?.tr_ytd)}</td><td>{tr(h?.tr_1y)}</td>
                    <td>{h?.from_high_pct != null ? <span className={`num ${h.from_high_pct < -3 ? 'text-down' : 'text-mute'}`}>{fmtSigned(h.from_high_pct, 2)}%</span> : '—'}</td>
                    <td>{h?.series?.length ? <Spark data={h.series.map((x: [string, number]) => x[1])} width={90} height={22} /> : <span className="text-2xs text-faint">{e.history?.error ? 'unavailable' : '—'}</span>}</td>
                  </tr>
                )
              })}
            </tbody>
          </table>
        </div>
      </Panel>

      <div className="grid grid-cols-12 gap-3">
        <Panel className="col-span-12 xl:col-span-8" title="One-year price performance (rebased to 100)"
          footer="Prices only (distributions excluded), so income-paying funds look weaker here than in the total-return columns above.">
          <div className="px-3.5 pb-3">
            {perf.length ? <LineChart height={280} digits={1} series={perf} /> : <div className="py-10 text-center text-2xs text-faint">No history available.</div>}
          </div>
        </Panel>

        <Panel className="col-span-12 xl:col-span-4" title="How to read this page">
          <ul className="list-disc space-y-1.5 px-7 pb-3 text-xs leading-relaxed text-mute">
            <li><b className="text-ink">Leveraged loans</b> (BKLN, SRLN) hold floating-rate senior secured loans: the closest listed proxy for the syndicated leveraged loan market.</li>
            <li><b className="text-ink">CLO</b> ETFs (JAAA, JBBB) hold CLO tranches. CLOs are the main buyers of leveraged loans, so their health drives loan demand.</li>
            <li><b className="text-ink">High yield</b> and <b className="text-ink">investment grade</b> bond funds show the alternative to a loan: if bonds rally, borrowers may refinance loans with bonds.</li>
            <li>A drop of several percent from the 52-week high signals stress: lenders ask for higher margins, and underwritten deals risk being <i>flexed</i> or left on the bank's books.</li>
          </ul>
        </Panel>
      </div>

      <Panel title="Credit spreads (ICE BofA indices)">
        <div className="space-y-2 px-3.5 pb-3">
          {data?.ice_enabled && data?.ice?.data ? (
            <table className="qt">
              <thead><tr><th>Index</th><th>OAS</th><th>Date</th><th>1 day</th><th>1 month</th></tr></thead>
              <tbody>{data.ice.data.map((c: any) => (
                <tr key={c.id} className="!cursor-default"><td>{c.name}</td><td className="num">{fmtNum(c.value * 100, 0)} bp</td><td>{fmtDate(c.date)}</td><td className="num">{fmtSigned(c.chg_1d_bp, 0)}</td><td className="num">{fmtSigned(c.chg_1m_bp, 0)}</td></tr>
              ))}</tbody>
            </table>
          ) : (
            <>
              <Warning kind="info">{data?.ice_note}</Warning>
              <div className="grid grid-cols-1 gap-1 sm:grid-cols-2 lg:grid-cols-4">
                {(data?.ice_links || []).map((l: any) => (
                  <div key={l.id} className="text-xs text-mute"><ExtLink href={l.url}>{l.name}</ExtLink> <span className="text-2xs text-faint">{l.id}</span></div>
                ))}
              </div>
            </>
          )}
        </div>
      </Panel>
    </div>
  )
}
