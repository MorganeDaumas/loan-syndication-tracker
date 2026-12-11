import { useEffect, useMemo, useState } from 'react'
import { api } from '../lib/api'
import { PriceChart, type HistEvent } from '../components/PriceChart'
import { PageHeader, Panel, Skeleton, Warning } from '../components/ui'

interface Ser { id: string; name: string; symbol: string; freq: string; category: string; source: string; revised: boolean; reconstructed: boolean; note: string; alfred: boolean }

export default function HistoryPage() {
  const [cat, setCat] = useState<{ series: Ser[]; events: HistEvent[] } | null>(null)
  const [err, setErr] = useState<string | null>(null)
  const [sel, setSel] = useState('SPX')
  const [evCat, setEvCat] = useState('all')
  useEffect(() => { api('/longhistory/catalog').then(setCat).catch((e) => setErr(e.message)) }, [])
  const groups = useMemo(() => {
    const m = new Map<string, Ser[]>()
    for (const s of cat?.series || []) m.set(s.category, [...(m.get(s.category) || []), s])
    return [...m.entries()]
  }, [cat])
  if (err) return <Warning kind="error">{err}</Warning>
  if (!cat) return <Skeleton rows={12} />
  const s = cat.series.find((x) => x.id === sel) || cat.series[0]
  const evCats = ['all', ...Array.from(new Set(cat.events.map((e) => e.category)))]
  return (
    <div className="space-y-3">
      <PageHeader title="Historical database — from 1960 or the earliest available date" subtitle="Long official series from FRED / ALFRED, Bank of England, Yahoo Finance · major market events annotated · nothing is extended backwards or reconstructed" />
      <div className="grid gap-3 xl:grid-cols-12">
        <Panel title="Series" className="xl:col-span-3">
          <div className="max-h-[75vh] overflow-y-auto">
            {groups.map(([g, ss]) => (
              <div key={g}>
                <div className="bg-panel2/60 px-3.5 py-1 text-2xs font-semibold uppercase tracking-wider text-mute">{g}</div>
                {ss.map((x) => (
                  <button key={x.id} onClick={() => setSel(x.id)} className={`block w-full border-b border-line/50 px-3.5 py-1.5 text-left text-xs ${x.id === s.id ? 'bg-accent/10 text-accent' : 'hover:bg-panel2'}`}>
                    {x.name}<div className="text-[10px] text-faint">{x.freq} · {x.source}</div>
                  </button>
                ))}
              </div>
            ))}
          </div>
        </Panel>
        <div className="space-y-3 xl:col-span-9">
          <Panel title={s.name}>
            <div className="p-3.5">
              <PriceChart key={s.symbol} symbol={s.symbol} height={430} defaultRange="max" />
              <div className="mt-3 grid grid-cols-2 gap-2 text-xs md:grid-cols-5">
                <div><div className="text-2xs text-faint">Frequency</div>{s.freq}</div>
                <div><div className="text-2xs text-faint">Source</div>{s.source}</div>
                <div><div className="text-2xs text-faint">Revised?</div>{s.revised ? 'Yes — published values are revised later' : 'No (market observations)'}</div>
                <div><div className="text-2xs text-faint">Nature</div>{s.reconstructed ? 'Reconstructed series' : 'Actual historical observations'}</div>
                <div><div className="text-2xs text-faint">Vintages</div>{s.alfred ? 'ALFRED vintages available (Macro page)' : '—'}</div>
              </div>
              <div className="mt-2 text-2xs text-faint">{s.note} The first available observation is shown under the chart (“first observation in view” with MAX selected). Identifier: <span className="mono">{s.symbol}</span>.</div>
            </div>
          </Panel>
          <Panel title="Major market events (annotated on long-range charts)" right={<select className="input !w-auto !py-0.5 !text-2xs" value={evCat} onChange={(e) => setEvCat(e.target.value)}>{evCats.map((c) => <option key={c}>{c}</option>)}</select>}>
            <table className="qt text-xs">
              <thead><tr><th className="!text-left">Date</th><th className="!text-left">Event</th><th className="!text-left">What happened</th><th className="!text-left">Category</th></tr></thead>
              <tbody>
                {cat.events.filter((e) => evCat === 'all' || e.category === evCat).map((e) => (
                  <tr key={e.start + e.label} className="!cursor-default">
                    <td className="!text-left num text-mute">{e.start}{e.end ? ` → ${e.end}` : ''}</td>
                    <td className="!text-left font-medium">{e.label}</td>
                    <td className="!text-left text-mute">{e.desc}</td>
                    <td className="!text-left text-2xs text-faint">{e.category}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </Panel>
        </div>
      </div>
    </div>
  )
}
