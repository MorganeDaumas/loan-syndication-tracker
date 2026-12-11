import { Bell } from 'lucide-react'
import { useMemo, useState } from 'react'
import { PageHeader, Panel, Seg, Skeleton, Warning } from '../components/ui'
import { usePoll } from '../hooks/usePoll'
import { post } from '../lib/api'
import { CCY_FLAG, localTz } from '../lib/format'
import { useUI } from '../store/ui'

const IMPACT_CLS: Record<string, string> = { high: 'bg-down text-white', medium: 'bg-warn text-black', low: 'bg-flat/40 text-ink', holiday: 'bg-line text-mute' }

function parseNum(s?: string | null): number | null {
  if (!s) return null
  const m = s.replace(/,/g, '').match(/-?\d+(\.\d+)?/)
  if (!m) return null
  let v = parseFloat(m[0])
  if (/K$/i.test(s.trim())) v *= 1e3
  if (/M$/i.test(s.trim())) v *= 1e6
  if (/B$/i.test(s.trim())) v *= 1e9
  return v
}

export default function Calendar() {
  const { data, error, loading } = usePoll<any>('/calendar', 300000)
  const [impact, setImpact] = useState<'all' | 'medium' | 'high'>('medium')
  const [ccys, setCcys] = useState<Set<string>>(new Set())
  const [when, setWhen] = useState<'today' | 'week' | 'all'>('week')
  const toast = useUI((s) => s.toast)
  const events: any[] = data?.data?.events || []
  const allCcys = useMemo(() => Array.from(new Set(events.map((e) => e.currency).filter(Boolean))).sort(), [events])
  const now = Date.now() / 1000
  const dayStart = new Date(); dayStart.setHours(0, 0, 0, 0)
  const filtered = events.filter((e) => {
    if (impact === 'high' && e.impact !== 'high') return false
    if (impact === 'medium' && !['high', 'medium'].includes(e.impact)) return false
    if (ccys.size && !ccys.has(e.currency)) return false
    const t0 = dayStart.getTime() / 1000
    if (when === 'today' && (e.ts < t0 || e.ts >= t0 + 86400)) return false
    if (when === 'week' && (e.ts < t0 - 2 * 86400 || e.ts >= t0 + 8 * 86400)) return false
    return true
  })
  const byDay = new Map<string, any[]>()
  for (const e of filtered) {
    const k = new Date(e.ts * 1000).toLocaleDateString('en-GB', { weekday: 'long', day: '2-digit', month: 'long' })
    byDay.set(k, [...(byDay.get(k) || []), e])
  }
  const remind = async (e: any) => {
    await post('/alerts', { kind: 'release', symbol: e.id, label: `${e.currency} ${e.title}`, op: 'before_min', value: 15 })
    toast({ title: 'Reminder set', body: `15 minutes before ${e.title}`, kind: 'success' })
  }
  if (loading && !data) return <Skeleton rows={16} />
  if (error && !data) return <Warning kind="error">{error}</Warning>
  const next = events.find((e) => e.ts > now && e.impact === 'high')
  return (
    <div className="space-y-3">
      <PageHeader title="Economic calendar" subtitle={`Times shown in your timezone (${localTz()}) · release consensus & previous from the Forex Factory weekly feed · central-bank decisions from official calendars`}
        right={next && <div className="panel px-3 py-1.5 text-xs"><span className="text-faint">Next high-impact:</span> <b>{CCY_FLAG[next.currency]} {next.title}</b> <span className="num text-accent">in {Math.max(0, Math.round((next.ts - now) / 60))} min</span></div>} />
      <Panel title="Filters">
        <div className="flex flex-wrap items-center gap-2 px-3.5 pb-3">
          <Seg value={when} options={[{ v: 'today', l: 'Today' }, { v: 'week', l: 'This & next week' }, { v: 'all', l: 'All loaded' }]} onChange={setWhen} />
          <Seg value={impact} options={[{ v: 'all', l: 'All impact' }, { v: 'medium', l: 'Medium + High' }, { v: 'high', l: 'High only' }]} onChange={setImpact} />
          <div className="flex flex-wrap gap-1">
            {allCcys.map((c) => (
              <button key={c} onClick={() => setCcys((s) => { const n = new Set(s); n.has(c) ? n.delete(c) : n.add(c); return n })}
                className={`rounded-md border px-1.5 py-0.5 text-2xs ${ccys.has(c) ? 'border-accent bg-accent/10 text-accent' : 'border-line text-mute'}`}>{CCY_FLAG[c] || ''} {c}</button>
            ))}
          </div>
          <div className="ml-auto flex items-center gap-2 text-2xs text-faint">
            <span className={`rounded px-1.5 py-px ${IMPACT_CLS.high}`}>High</span><span className={`rounded px-1.5 py-px ${IMPACT_CLS.medium}`}>Medium</span><span className={`rounded px-1.5 py-px ${IMPACT_CLS.low}`}>Low</span>
          </div>
        </div>
        {data?.data?.errors?.forexfactory && <div className="px-3.5 pb-3"><Warning kind="error">Calendar feed unavailable: {data.data.errors.forexfactory}. Central bank meetings are still shown.</Warning></div>}
        {data?.stale && <div className="px-3.5 pb-3"><Warning>Showing cached calendar — refresh failed ({data.error}).</Warning></div>}
      </Panel>
      {[...byDay.entries()].map(([day, evs]) => (
        <Panel key={day} title={day}>
          <table className="qt text-xs">
            <thead><tr><th>Time</th><th className="!text-left">Ccy</th><th>Impact</th><th className="!text-left">Event</th><th>Actual</th><th>Consensus</th><th>Previous</th><th>Surprise</th><th /></tr></thead>
            <tbody>
              {evs.map((e) => {
                const a = parseNum(e.actual)
                const f = parseNum(e.forecast)
                const surprise = a != null && f != null ? a - f : null
                const past = e.ts < now
                return (
                  <tr key={e.id} className={`!cursor-default ${past ? 'opacity-70' : ''} ${!past && e.ts - now < 3600 ? '!bg-accent/5' : ''}`}>
                    <td className="num !text-left text-mute">{e.approx_time ? '~' : ''}{new Date(e.ts * 1000).toLocaleTimeString('en-GB', { hour: '2-digit', minute: '2-digit' })}</td>
                    <td className="!text-left">{CCY_FLAG[e.currency] || ''} {e.currency}</td>
                    <td><span className={`rounded px-1.5 py-px text-[10px] font-semibold uppercase ${IMPACT_CLS[e.impact] || IMPACT_CLS.low}`}>{e.impact}</span></td>
                    <td className="!text-left max-w-[420px] truncate" title={e.source}>{e.kind === 'central_bank' && <span className="mr-1 rounded bg-accent/15 px-1 text-[9px] text-accent">CB</span>}{e.title}</td>
                    <td className="num font-semibold" title={e.actual_source || ''}>{e.actual ? <>{e.actual}{e.actual_source && <span className="ml-1 rounded bg-accent/15 px-1 text-[8.5px] font-normal text-accent">official</span>}</> : (past && e.forecast ? (e.macro_id ? <span className="text-faint" title="Waiting for the official source to publish / be fetched">pending</span> : <span className="text-faint" title="The free calendar feed does not publish actual figures for this event">n/a</span>) : '—')}</td>
                    <td className="num text-mute">{e.forecast || '—'}</td>
                    <td className="num text-faint">{e.previous || '—'}</td>
                    <td className={`num ${surprise == null ? 'text-flat' : surprise > 0 ? 'text-up' : surprise < 0 ? 'text-down' : 'text-flat'}`}>{surprise != null ? (surprise > 0 ? '▲ beat' : surprise < 0 ? '▼ miss' : 'in line') : '—'}</td>
                    <td>{!past && <button title="Remind me 15 min before" onClick={() => remind(e)} className="text-faint hover:text-accent"><Bell size={12} /></button>}</td>
                  </tr>
                )
              })}
            </tbody>
          </table>
        </Panel>
      ))}
      {!filtered.length && <Panel><div className="p-8 text-center text-faint">No events match the filters.</div></Panel>}
      <div className="text-2xs text-faint">Sources: {(data?.sources || []).join(' · ')}. The Forex Factory feed covers the current week (next week becomes available late in the week). “Surprise” compares actual vs consensus numerically (calculated). Actuals tagged “official” are filled from the official statistical source (FRED, Eurostat, ONS, OECD…) once it publishes the release.</div>
    </div>
  )
}
