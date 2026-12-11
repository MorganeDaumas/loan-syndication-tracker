import { Download, ExternalLink, FileText, Loader2 } from 'lucide-react'
import { useEffect, useMemo, useState } from 'react'
import { api, post } from '../lib/api'
import { ago, fmtTime } from '../lib/format'
import { PageHeader, Panel, Warning } from '../components/ui'
import { SalesDesk } from '../components/SalesDesk'

interface QC { ok: boolean; pages?: number; checks: { name: string; ok: boolean; detail?: string }[]; warnings: string[] }
interface Rep { file: string; origin: string; date: string; created: number; sentiment?: string; theme?: string; ideas?: number; trigger: string; size: number; qc?: QC }
interface Status { running: boolean; last_error: string | null; last_error_at: number | null; last_success: number | null; next_run: string; schedule: string }

const url = (f: string, dl = false) => `api/reports/file/${encodeURIComponent(f)}${dl ? '?download=true' : ''}`

export default function Intelligence() {
  const [reps, setReps] = useState<Rep[] | null>(null)
  const [st, setSt] = useState<Status | null>(null)
  const [err, setErr] = useState<string | null>(null)
  const [view, setView] = useState<string | null>(null)
  const [cmp, setCmp] = useState<string[]>([])
  const load = () => api<{ reports: Rep[]; status: Status }>('/reports').then((d) => { setReps(d.reports); setSt(d.status); setErr(null) }).catch((e) => setErr(e.message))
  useEffect(() => { load() }, [])
  useEffect(() => {
    if (!st?.running) return
    const id = setInterval(load, 3000)
    return () => clearInterval(id)
  }, [st?.running])
  useEffect(() => { if (!view && reps?.length) setView(reps[0].file) }, [reps])
  const generate = async () => {
    setErr(null)
    try {
      await post('/reports/generate', {})
      setSt((s) => (s ? { ...s, running: true } : s))
      setTimeout(load, 1500)
    } catch (e: any) { setErr(e.message) }
  }
  const byDate = useMemo(() => {
    const m = new Map<string, Rep[]>()
    for (const r of reps || []) m.set(r.date, [...(m.get(r.date) || []), r])
    return [...m.entries()]
  }, [reps])
  const compared = (reps || []).filter((r) => cmp.includes(r.file))
  return (
    <div className="space-y-3">
      <PageHeader title="Daily Market Intelligence" subtitle="Multi-page Global Markets briefing generated from the terminal's live data, news and macro information · archived by date" />
      <Panel>
        <div className="flex flex-wrap items-center gap-4 p-4">
          <button className="btn-primary !px-5 !py-2.5 !text-sm font-semibold tracking-wide" disabled={!!st?.running} onClick={generate}>
            {st?.running ? <><Loader2 size={15} className="animate-spin" /> GENERATING REPORT…</> : <><FileText size={15} /> GENERATE DAILY MARKET REPORT</>}
          </button>
          <div className="text-xs text-mute space-y-0.5">
            <div>Automatic generation: <b className="text-ink">{st?.schedule || 'Every weekday at 07:30 Europe/Paris'}</b>{st?.next_run ? ` · next run ${new Date(st.next_run).toLocaleString('en-GB', { weekday: 'short', day: '2-digit', month: 'short', hour: '2-digit', minute: '2-digit' })}` : ''}</div>
            <div>Last successful report: {st?.last_success ? `${fmtTime(st.last_success, { date: 'always' })} (${ago(st.last_success)})` : '—'} · generation takes about 30–90 seconds (it fetches fresh data first).</div>
          </div>
        </div>
        {st?.last_error && <div className="px-4 pb-3"><Warning kind="error">The last generation failed ({st.last_error_at ? fmtTime(st.last_error_at, { date: 'always' }) : ''}): {st.last_error}. You can retry with the button above.</Warning></div>}
        {err && <div className="px-4 pb-3"><Warning kind="error">{err}</Warning></div>}
      </Panel>
      <div className="grid gap-3 xl:grid-cols-12">
        <Panel title={`Archive (${reps?.length ?? 0})`} className="xl:col-span-4">
          <div className="max-h-[70vh] overflow-y-auto">
            {!reps?.length && <div className="p-6 text-center text-xs text-faint">No report yet — click GENERATE DAILY MARKET REPORT.</div>}
            {byDate.map(([d, rs]) => (
              <div key={d}>
                <div className="bg-panel2/60 px-3.5 py-1 text-2xs font-semibold uppercase tracking-wider text-mute">{new Date(d).toLocaleDateString('en-GB', { weekday: 'long', day: '2-digit', month: 'long', year: 'numeric' })}</div>
                {rs.map((r) => (
                  <div key={r.file} className={`flex items-center gap-2 border-b border-line/60 px-3.5 py-2 text-xs ${view === r.file ? 'bg-accent/10' : 'hover:bg-panel2'}`}>
                    <input type="checkbox" title="Select to compare" checked={cmp.includes(r.file)} onChange={(e) => setCmp((c) => e.target.checked ? [...c, r.file].slice(-2) : c.filter((x) => x !== r.file))} />
                    <button className="min-w-0 flex-1 text-left" onClick={() => setView(r.file)}>
                      <div className="font-medium">{fmtTime(r.created, { date: 'never' })} · {r.sentiment || '—'}</div>
                      <div className="truncate text-2xs text-faint">{r.theme || r.file} · {r.trigger === 'auto' ? 'automatic' : 'manual'} · {r.origin}</div>
                    </button>
                    <a className="text-faint hover:text-accent" title="Open in a new tab" href={url(r.file)} target="_blank" rel="noreferrer"><ExternalLink size={13} /></a>
                    <a className="text-faint hover:text-accent" title="Download PDF" href={url(r.file, true)}><Download size={13} /></a>
                  </div>
                ))}
              </div>
            ))}
          </div>
        </Panel>
        <div className="space-y-3 xl:col-span-8">
          {compared.length === 2 && (
            <Panel title="Compare two reports">
              <table className="qt text-xs">
                <thead><tr><th className="!text-left">Field</th>{compared.map((r) => <th key={r.file}>{r.date} {fmtTime(r.created, { date: 'never' })}</th>)}</tr></thead>
                <tbody>
                  <tr className="!cursor-default"><td className="!text-left">Sentiment</td>{compared.map((r) => <td key={r.file}>{r.sentiment || '—'}</td>)}</tr>
                  <tr className="!cursor-default"><td className="!text-left">Main theme</td>{compared.map((r) => <td key={r.file} className="!text-right">{r.theme || '—'}</td>)}</tr>
                  <tr className="!cursor-default"><td className="!text-left">Trade ideas</td>{compared.map((r) => <td key={r.file}>{r.ideas ?? '—'}</td>)}</tr>
                  <tr className="!cursor-default"><td className="!text-left">Open</td>{compared.map((r) => <td key={r.file}><a className="text-accent" href={url(r.file)} target="_blank" rel="noreferrer">PDF ↗</a></td>)}</tr>
                </tbody>
              </table>
            </Panel>
          )}
          {(() => {
            const r = (reps || []).find((x) => x.file === view)
            if (!r?.qc) return null
            return (
              <Panel title={`Quality control — ${r.qc.ok ? 'all checks passed' : `${r.qc.warnings.length} warning(s)`}`} right={<span className={`chip ${r.qc.ok ? 'text-up border-up/40' : 'text-warn border-warn/40'}`}>{r.qc.ok ? 'VALIDATED' : 'CHECK WARNINGS'}{r.qc.pages ? ` · ${r.qc.pages} pages` : ''}</span>}>
                <div className="space-y-2 px-3.5 pb-3">
                  {r.qc.warnings.map((w, i) => <Warning key={i}>{w}</Warning>)}
                  <div className="flex flex-wrap gap-1.5">{r.qc.checks.map((c) => <span key={c.name} title={c.detail || ''} className={`rounded border px-1.5 py-0.5 text-2xs ${c.ok ? 'border-up/40 text-up' : 'border-warn/50 text-warn'}`}>{c.ok ? '✓' : '!'} {c.name}</span>)}</div>
                </div>
              </Panel>
            )
          })()}
          <Panel title={view ? `Report preview — ${view}` : 'Report preview'} right={view && <a className="btn" href={url(view, true)}><Download size={12} /> Download</a>}>
            {view ? <iframe title="report" src={url(view)} className="h-[78vh] w-full rounded-b-xl bg-white" /> : <div className="p-8 text-center text-faint">Select a report.</div>}
          </Panel>
        </div>
      </div>
      <SalesDesk />
      <div className="text-2xs text-faint">Sections: 1 executive summary · 2 overnight developments · 3 global equities · 4 FX & currency strength · 5 fixed income · 6 commodities · 7 volatility & credit · 8 macro & business cycle · 9 financial news · 10 technical levels · 11 valuation & relative performance · 12 trading ideas · 13 upcoming events · 14 final outlook. Every report passes an automatic quality control (sections, charts, tables, sources, timestamps) shown above the preview. Facts come from the data providers; interpretations are rule-based and labelled. Reports generated on Streamlit Community Cloud are stored on the app's disk, which is reset when the app restarts; the scheduled GitHub workflow commits each morning's report to the repository's <span className="mono">reports/</span> folder so the archive persists.</div>
    </div>
  )
}
