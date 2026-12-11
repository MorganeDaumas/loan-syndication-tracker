import { History } from 'lucide-react'
import { useEffect, useMemo, useState } from 'react'
import { useSearchParams } from 'react-router-dom'
import { LineChart } from '../components/Charts'
import { ExtLink, PageHeader, Panel, Seg, Skeleton, Spark, Warning } from '../components/ui'
import { usePoll } from '../hooks/usePoll'
import { api } from '../lib/api'
import { FLAG, ago, fmtDate, fmtNum, fmtSigned, periodLabel } from '../lib/format'

const RANGES = [{ v: '1m', l: '1M' }, { v: '3m', l: '3M' }, { v: '6m', l: '6M' }, { v: '1y', l: '1Y' }, { v: '5y', l: '5Y' }, { v: '10y', l: '10Y' }, { v: 'max', l: 'MAX' }]
const DAYS: Record<string, number> = { '1m': 31, '3m': 92, '6m': 183, '1y': 366, '5y': 1827, '10y': 3653, max: 1e6 }

function fmtVal(v: number | null | undefined, ind: any) {
  if (v == null) return '—'
  const u = ind.unit === '%' ? '%' : ind.unit === 'k' ? 'k' : ''
  return `${fmtNum(v, ind.decimals)}${u}`
}

export default function Macro() {
  const { data, error, loading } = usePoll<any>('/macro', 600000)
  const [params, setParams] = useSearchParams()
  const [country, setCountry] = useState('ALL')
  const sel = params.get('ind') || 'US_CPI'
  const setSel = (id: string) => setParams({ ind: id })
  if (loading && !data) return <Skeleton rows={16} />
  if (error && !data) return <Warning kind="error">{error}</Warning>
  const inds: any[] = data.indicators
  const shown = inds.filter((i) => country === 'ALL' || i.country === country)
  const selInd = inds.find((i) => i.id === sel) || inds[0]
  const countries = Object.entries(data.countries) as [string, string][]
  return (
    <div className="space-y-3">
      <PageHeader title="Macroeconomic dashboard" subtitle="Official statistics (FRED, ALFRED, Eurostat, ECB, ONS, BoE, SNB) · consensus & previous from the economic calendar when a release is due"
        right={<Seg value={country} options={[{ v: 'ALL', l: 'All' }, ...countries.map(([k, v]) => ({ v: k, l: `${FLAG[k]} ${v}` }))]} onChange={setCountry} />} />
      <div className="grid grid-cols-12 gap-3">
        <Panel className="col-span-12 xl:col-span-7" title="Indicators" footer="Click an indicator for its history, release details and (US) real-time vintages from ALFRED. ‘Proxy’ rows replace proprietary surveys (ISM, PMI) with free official equivalents.">
          <div className="max-h-[78vh] overflow-auto">
            <table className="qt text-xs">
              <thead><tr><th>Indicator</th><th>Latest</th><th>Period</th><th>Previous</th><th>Δ</th><th className="hidden 2xl:table-cell">Year ago</th><th>Consensus</th><th>Trend</th><th className="hidden 2xl:table-cell">Freq.</th><th className="hidden 2xl:table-cell">Source</th></tr></thead>
              <tbody>
                {countries.filter(([k]) => country === 'ALL' || k === country).map(([cc, cname]) => (
                  <Group key={cc} cc={cc} cname={cname} rows={shown.filter((i) => i.country === cc)} sel={sel} setSel={setSel} />
                ))}
              </tbody>
            </table>
          </div>
        </Panel>
        <div className="col-span-12 xl:col-span-5 xl:sticky xl:top-0 xl:self-start">
          {selInd && <Detail ind={selInd} fredKey={data.fred_key} />}
        </div>
      </div>
    </div>
  )
}

function Group({ cc, cname, rows, sel, setSel }: { cc: string; cname: string; rows: any[]; sel: string; setSel: (s: string) => void }) {
  if (!rows.length) return null
  return (
    <>
      <tr className="!cursor-default !bg-panel2/70"><td colSpan={11} className="!py-1.5 text-2xs font-semibold uppercase tracking-wider text-mute">{FLAG[cc]} {cname}</td></tr>
      {rows.map((i) => {
        const d = i.last && i.prev ? i.last.value - i.prev.value : null
        const good = i.higher_is === 'bad' ? (d != null ? -d : null) : d
        return (
          <tr key={i.id} onClick={() => setSel(i.id)} className={sel === i.id ? '!bg-accent/10' : ''}>
            <td className="max-w-[300px]">
              <div className="truncate font-medium" title={i.note || i.name}>{i.name}</div>
              <div className="flex gap-1 text-2xs text-faint">
                {i.category}
                {i.proxy_for && <span className="rounded bg-warn/15 px-1 text-warn" title={i.note}>proxy · {i.proxy_for}</span>}
                {!i.available && <span className="rounded bg-flat/15 px-1">no free feed</span>}
                {i.stale && <span className="rounded bg-warn/15 px-1 text-warn">stale</span>}
                {i.error && !i.last && i.available && <span className="rounded bg-down/15 px-1 text-down" title={i.error}>unavailable</span>}
              </div>
            </td>
            <td className="num font-semibold">{fmtVal(i.last?.value, i)}</td>
            <td className="text-2xs text-mute">{i.last ? periodLabel(i.last.date, i.freq) : '—'}</td>
            <td className="num text-mute">{fmtVal(i.prev?.value, i)}</td>
            <td className={`num ${good == null || Math.abs(good) < 1e-9 ? 'text-flat' : good > 0 ? 'text-up' : 'text-down'}`}>{d != null ? (d > 0 ? '▲ ' : d < 0 ? '▼ ' : '') + fmtSigned(d, i.decimals) : '—'}</td>
            <td className="num hidden text-faint 2xl:table-cell">{fmtVal(i.year_ago?.value, i)}</td>
            <td className="num text-2xs">
              {i.calendar ? (
                <span title={`${i.calendar.title} · ${new Date(i.calendar.ts * 1000).toLocaleString()} · ${i.calendar.source}`}>
                  {(i.proxy_for || !i.available) && <span className="block text-[8.5px] text-warn">{i.calendar.title}</span>}
                  {i.calendar.forecast || '—'}<span className="block text-[9px] text-faint">{new Date(i.calendar.ts * 1000).toLocaleDateString('en-GB', { day: '2-digit', month: 'short' })}{i.calendar.actual ? ` · act ${i.calendar.actual}` : ''}</span>
                </span>
              ) : <span className="text-faint">—</span>}
            </td>
            <td><MiniSpark id={i.id} /></td>
            <td className="hidden text-2xs text-faint 2xl:table-cell">{i.freq}</td>
            <td className="hidden text-2xs text-faint 2xl:table-cell">{i.source_label}</td>
          </tr>
        )
      })}
    </>
  )
}

const sparkCache = new Map<string, number[]>()
function MiniSpark({ id }: { id: string }) {
  const [d, setD] = useState<number[] | null>(sparkCache.get(id) || null)
  useEffect(() => {
    if (sparkCache.has(id)) return
    let alive = true
    api(`/macro/${id}`).then((r) => {
      const pts = (r.series || []).slice(-24).map((p: any) => p[1])
      sparkCache.set(id, pts)
      if (alive) setD(pts)
    }).catch(() => {})
    return () => { alive = false }
  }, [id])
  return d && d.length > 1 ? <Spark data={d} width={64} height={18} color="var(--series-1)" /> : <span className="text-faint">—</span>
}

function Detail({ ind, fredKey }: { ind: any; fredKey: boolean }) {
  const [range, setRange] = useState('5y')
  const [res, setRes] = useState<any>(null)
  const [err, setErr] = useState<string | null>(null)
  const [vintage, setVintage] = useState<string>('')
  const [vin, setVin] = useState<any>(null)
  const [vinErr, setVinErr] = useState<string | null>(null)
  const [rev, setRev] = useState<any>(null)
  useEffect(() => {
    setRes(null); setErr(null); setVin(null); setVinErr(null); setRev(null)
    api(`/macro/${ind.id}`).then(setRes).catch((e) => setErr(e.message))
    if (ind.source === 'fred') api(`/macro/${ind.id}/revisions`).then(setRev).catch(() => {})
    const id = setInterval(() => document.visibilityState === 'visible' && api(`/macro/${ind.id}`).then(setRes).catch(() => {}), 20000)
    return () => clearInterval(id)
  }, [ind.id])
  const loadVintage = (d: string) => {
    setVintage(d)
    if (!d) { setVin(null); return }
    setVinErr(null)
    api(`/macro/${ind.id}/vintage?date=${d}`).then(setVin).catch((e) => setVinErr(e.message))
  }
  const cutoff = useMemo(() => new Date(Date.now() - DAYS[range] * 86400000).toISOString().slice(0, 10), [range])
  const pts = (res?.series || []).filter((p: any) => p[0] >= cutoff).map(([t, v]: any) => ({ t, v }))
  const series = [{ name: 'Latest published', color: 'var(--series-1)', points: pts }]
  if (vin?.series) series.push({ name: `As published on ${fmtDate(vintage)} (ALFRED)`, color: 'var(--series-2)', points: vin.series.filter((p: any) => p[0] >= cutoff).map(([t, v]: any) => ({ t, v })), dashed: true } as any)
  if (rev?.first_release?.length) series.push({ name: 'First release (ALFRED)', color: 'var(--series-7)', points: rev.first_release.filter((p: any) => p[0] >= cutoff).map(([t, v]: any) => ({ t, v })), dashed: true } as any)
  const s = res?.summary || ind
  const isBar = ind.id === 'US_NFP'
  return (
    <Panel title={<span>{FLAG[ind.country]} {ind.name}</span>}
      footer={<div className="flex flex-wrap gap-x-3">
        <span>Source: {s.source_label}{s.series_id ? ` · series ${s.series_id}` : ''}</span>
        {s.src_url && <ExtLink href={s.src_url}>official page</ExtLink>}
        <span>Frequency: {s.freq}</span>
        {s.fetched_at && <span>Fetched {ago(s.fetched_at)}</span>}
      </div>}>
      <div className="space-y-3 px-3.5 pb-3">
        {!ind.available && <Warning kind="info">{ind.note}</Warning>}
        {ind.proxy_for && <Warning kind="info">{ind.note}</Warning>}
        {ind.note && ind.available && !ind.proxy_for && <div className="text-2xs text-faint">{ind.note}</div>}
        {err && <Warning kind="error">{err}</Warning>}
        <div className="grid grid-cols-4 gap-2">
          <div className="rounded-lg border border-line bg-panel2/50 p-2"><div className="text-2xs text-faint">Latest</div><div className="num text-lg font-semibold">{fmtVal(s.last?.value, ind)}</div><div className="text-2xs text-mute">{s.last ? periodLabel(s.last.date, ind.freq) : ''}</div></div>
          <div className="rounded-lg border border-line bg-panel2/50 p-2"><div className="text-2xs text-faint">Previous</div><div className="num text-lg">{fmtVal(s.prev?.value, ind)}</div><div className="text-2xs text-mute">{s.prev ? periodLabel(s.prev.date, ind.freq) : ''}</div></div>
          <div className="rounded-lg border border-line bg-panel2/50 p-2"><div className="text-2xs text-faint">Consensus</div><div className="num text-lg">{ind.calendar?.forecast || '—'}</div><div className="text-2xs text-mute">{ind.calendar ? `${ind.calendar.title}` : 'n/a (no release this/next week)'}</div></div>
          <div className="rounded-lg border border-line bg-panel2/50 p-2"><div className="text-2xs text-faint">Next release</div><div className="text-sm font-medium">{ind.calendar ? new Date(ind.calendar.ts * 1000).toLocaleString('en-GB', { weekday: 'short', day: '2-digit', month: 'short', hour: '2-digit', minute: '2-digit' }) : res?.next_release?.next_date ? fmtDate(res.next_release.next_date, 'long') : '—'}</div>
            <div className="text-2xs text-mute">{ind.calendar?.actual ? `Actual: ${ind.calendar.actual}` : res?.next_release?.release_name || (fredKey ? '' : ind.source === 'fred' ? 'add FRED key for official dates' : '')}</div></div>
        </div>
        {ind.calendar && ind.calendar.forecast && s.last && (
          <div className="text-2xs text-mute">Actual vs forecast: {ind.calendar.actual ? <><b className="text-ink">{ind.calendar.actual}</b> vs consensus {ind.calendar.forecast}</> : <>release pending — consensus {ind.calendar.forecast}, previous {ind.calendar.previous || fmtVal(s.last.value, ind)}</>}. Consensus source: Forex Factory calendar feed.</div>
        )}
        <div className="flex items-center justify-between"><Seg value={range} options={RANGES} onChange={setRange} /></div>
        {res ? <LineChart height={260} digits={ind.decimals} unit={ind.unit === '%' ? '%' : ''} series={series as any} zeroLine={/m\/m|q\/q|change|y\/y/.test(ind.name)} bars={isBar && !vin && !rev?.first_release?.length} /> : !err && ind.available && <Skeleton rows={6} />}
        {ind.source === 'fred' && (
          <div className="rounded-xl border border-line bg-panel2/40 p-3">
            <div className="mb-1.5 flex items-center gap-1.5 text-xs font-medium"><History size={13} className="text-accent" /> ALFRED — data as known at a past date</div>
            <div className="text-2xs text-mute">Pick a vintage date to overlay the series exactly as it was published that day (before later revisions) — what market participants actually saw.</div>
            <div className="mt-2 flex flex-wrap items-center gap-2">
              <input type="date" className="input !w-44" value={vintage} max={new Date().toISOString().slice(0, 10)} onChange={(e) => loadVintage(e.target.value)} />
              {['2020-03-31', '2022-06-30', '2024-01-15', new Date(Date.now() - 365 * 86400000).toISOString().slice(0, 10)].map((d) => (
                <button key={d} onClick={() => loadVintage(d)} className="rounded-md border border-line px-1.5 py-0.5 text-2xs text-mute hover:text-ink">{fmtDate(d)}</button>
              ))}
              {vintage && <button onClick={() => loadVintage('')} className="text-2xs text-faint hover:text-down">clear</button>}
            </div>
            {vinErr && <div className="mt-2"><Warning kind="error">{vinErr}</Warning></div>}
            {vin?.series && <div className="mt-1.5 text-2xs text-faint">{vin.note} Latest value known on {fmtDate(vintage)}: <b className="text-ink">{fmtVal(vin.series[vin.series.length - 1]?.[1], ind)}</b> ({vin.series.length ? periodLabel(vin.series[vin.series.length - 1][0], ind.freq) : '—'}).</div>}
            {rev && !rev.available && <div className="mt-1.5 text-2xs text-faint">First-release vs latest revision overlay: {rev.reason}</div>}
          </div>
        )}
      </div>
    </Panel>
  )
}
