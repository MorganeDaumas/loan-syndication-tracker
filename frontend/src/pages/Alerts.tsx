import { Bell, Pause, Play, Plus, Trash2 } from 'lucide-react'
import { useEffect, useState } from 'react'
import { PageHeader, Panel, Skeleton, Warning } from '../components/ui'
import { api, del, patch, post } from '../lib/api'
import { fmtNum, fmtTime } from '../lib/format'
import { useQuotes } from '../store/quotes'
import { useUI } from '../store/ui'

const OPS: Record<string, string> = { above: '≥', below: '≤', abs_pct_ge: '|Δ%| ≥', pct_ge: 'Δ% ≥', pct_le: 'Δ% ≤', before_min: 'min before' }
const KINDS = [{ v: 'price', l: 'Price level' }, { v: 'pct', l: '% move' }, { v: 'yield', l: 'Yield level' }, { v: 'fx', l: 'FX rate' }]

export default function Alerts() {
  const [d, setD] = useState<any>(null)
  const quotes = useQuotes((s) => s.quotes)
  const toast = useUI((s) => s.toast)
  const [form, setForm] = useState({ kind: 'price', symbol: '', op: 'above', value: '', repeat: false })
  const [res, setRes] = useState<any[]>([])
  const load = () => api('/alerts').then(setD)
  useEffect(() => { load(); const id = setInterval(load, 15000); return () => clearInterval(id) }, [])
  useEffect(() => {
    if (!form.symbol.trim()) { setRes([]); return }
    const t = setTimeout(() => api(`/search?q=${encodeURIComponent(form.symbol)}`).then((r) => setRes(r.results.filter((x: any) => !x.symbol.includes(':')).slice(0, 6))).catch(() => {}), 180)
    return () => clearTimeout(t)
  }, [form.symbol])
  const create = async () => {
    const v = parseFloat(form.value)
    if (!form.symbol || !Number.isFinite(v)) return toast({ title: 'Enter a symbol and a numeric value', kind: 'error' })
    const op = form.kind === 'pct' ? 'abs_pct_ge' : form.op
    await post('/alerts', { kind: form.kind, symbol: form.symbol.trim(), op, value: v, repeat: form.repeat })
    toast({ title: 'Alert created', kind: 'success' })
    if ('Notification' in window && Notification.permission === 'default') Notification.requestPermission().catch(() => {})
    setForm({ ...form, symbol: '', value: '' })
    load()
  }
  if (!d) return <Skeleton rows={8} />
  return (
    <div className="space-y-3">
      <PageHeader title="Alerts" subtitle="Evaluated every 5 s on the server against live quotes · notifications appear in the terminal and as macOS notifications (if allowed)" />
      <Panel title="New alert">
        <div className="flex flex-wrap items-end gap-2 px-3.5 pb-3">
          <div><div className="mb-1 text-2xs text-faint">Type</div>
            <select className="input !w-auto" value={form.kind} onChange={(e) => setForm({ ...form, kind: e.target.value })}>{KINDS.map((k) => <option key={k.v} value={k.v}>{k.l}</option>)}</select></div>
          <div className="relative"><div className="mb-1 text-2xs text-faint">Instrument</div>
            <input className="input !w-56" placeholder={form.kind === 'yield' ? '^TNX, ^FVX, ^TYX' : form.kind === 'fx' ? 'EURUSD=X' : 'AAPL, ^GSPC, GC=F…'} value={form.symbol} onChange={(e) => setForm({ ...form, symbol: e.target.value })} />
            {res.length > 0 && (
              <div className="absolute z-20 mt-1 w-[360px] rounded-lg border border-line bg-panel p-1 shadow-xl">
                {res.map((r) => <button key={r.symbol} onClick={() => { setForm({ ...form, symbol: r.symbol }); setTimeout(() => setRes([]), 0) }} className="flex w-full justify-between gap-2 rounded px-2 py-1 text-left text-xs hover:bg-panel2"><span className="mono">{r.symbol}</span><span className="truncate text-mute">{r.name}</span></button>)}
              </div>
            )}
          </div>
          {form.kind !== 'pct' && <div><div className="mb-1 text-2xs text-faint">Condition</div>
            <select className="input !w-auto" value={form.op} onChange={(e) => setForm({ ...form, op: e.target.value })}><option value="above">Rises to / above</option><option value="below">Falls to / below</option></select></div>}
          <div><div className="mb-1 text-2xs text-faint">{form.kind === 'pct' ? 'Daily move ≥ ±%' : 'Level'}</div>
            <input className="input !w-28" value={form.value} onChange={(e) => setForm({ ...form, value: e.target.value })} inputMode="decimal" /></div>
          <label className="flex items-center gap-1.5 pb-1.5 text-2xs text-mute"><input type="checkbox" checked={form.repeat} onChange={(e) => setForm({ ...form, repeat: e.target.checked })} /> Re-arm (max once / 30 min)</label>
          <button className="btn-primary" onClick={create}><Plus size={13} /> Create</button>
          {form.symbol && quotes[form.symbol] && <span className="pb-1.5 text-2xs text-mute">current {fmtNum(quotes[form.symbol].price, 4)}</span>}
        </div>
        <div className="px-3.5 pb-3 text-2xs text-faint">Economic-release reminders can be set from the Economic Calendar (bell icon). Yield alerts use Cboe yield indices (^IRX 13w, ^FVX 5Y, ^TNX 10Y, ^TYX 30Y) or 2YY=F, in percent.</div>
      </Panel>
      <Panel title={`Alerts (${d.alerts.length})`}>
        {!d.alerts.length ? <div className="p-6 text-center text-faint">No alerts yet.</div> : (
          <table className="qt text-xs">
            <thead><tr><th>Status</th><th className="!text-left">Instrument</th><th>Type</th><th>Condition</th><th>Last value</th><th>Created</th><th>Triggered</th><th /></tr></thead>
            <tbody>
              {d.alerts.map((a: any) => (
                <tr key={a.id} className="!cursor-default">
                  <td><span className={`rounded px-1.5 py-px text-[10px] font-semibold ${a.active ? 'bg-accent/15 text-accent' : 'bg-flat/15 text-flat'}`}>{a.active ? 'ACTIVE' : a.triggered_at ? 'FIRED' : 'PAUSED'}</span></td>
                  <td className="!text-left"><div className="font-medium">{a.label || a.symbol}</div><div className="mono text-2xs text-faint">{a.symbol.startsWith('ff:') ? 'calendar event' : a.symbol}</div></td>
                  <td className="text-mute">{a.kind}</td>
                  <td className="num">{OPS[a.op]} {fmtNum(a.value, 4).replace(/0+$/, '').replace(/\.$/, '')}{a.op.includes('pct') ? '%' : ''}</td>
                  <td className="num text-mute">{a.last_value != null ? fmtNum(a.last_value, 4) : '—'}</td>
                  <td className="text-2xs text-faint">{fmtTime(a.created_at)}</td>
                  <td className="text-2xs text-faint">{a.triggered_at ? fmtTime(a.triggered_at) : '—'}</td>
                  <td>
                    <div className="flex justify-end gap-1.5">
                      <button title={a.active ? 'Pause' : 'Activate'} onClick={async () => { await patch(`/alerts/${a.id}`, { active: a.active ? 0 : 1 }); load() }} className="text-faint hover:text-ink">{a.active ? <Pause size={13} /> : <Play size={13} />}</button>
                      <button title="Delete" onClick={async () => { await del(`/alerts/${a.id}`); load() }} className="text-faint hover:text-down"><Trash2 size={13} /></button>
                    </div>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </Panel>
      <Panel title="Recent notifications" right={d.events.length > 0 && <button className="text-2xs text-faint hover:text-down" onClick={async () => { await del('/alerts/events'); load() }}>Clear</button>}>
        <div className="divide-y divide-line/60">
          {d.events.map((e: any) => <div key={e.id} className="flex items-center gap-2 px-3.5 py-1.5 text-xs"><Bell size={12} className="text-accent" /><span className="flex-1">{e.message}</span><span className="text-2xs text-faint">{fmtTime(e.ts, { date: 'always' })}</span></div>)}
          {!d.events.length && <div className="p-4 text-center text-2xs text-faint">None yet.</div>}
        </div>
      </Panel>
      {'Notification' in window && Notification.permission !== 'granted' && (
        <Warning kind="info">Desktop notifications are not enabled. <button className="underline" onClick={() => Notification.requestPermission()}>Allow notifications</button> to be alerted when the terminal is in the background.</Warning>
      )}
    </div>
  )
}
