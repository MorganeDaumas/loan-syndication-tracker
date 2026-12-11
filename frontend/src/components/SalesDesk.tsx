import { Copy, Download } from 'lucide-react'
import { useState } from 'react'
import { usePoll } from '../hooks/usePoll'
import { fmtDate } from '../lib/format'
import { Panel, Skeleton, Warning } from './ui'

export function SalesDesk() {
  const brief = usePoll<any>('/brief', 300000)
  const ideas = usePoll<any>('/quant/ideas', 1800000)
  const [copied, setCopied] = useState(false)
  const text: string = brief.data?.text || ''
  const dl = () => {
    const b = new Blob([text], { type: 'text/plain;charset=utf-8' })
    const a = document.createElement('a')
    a.href = URL.createObjectURL(b)
    a.download = `morning-brief-${new Date().toISOString().slice(0, 10)}.txt`
    a.click()
  }
  const I = ideas.data?.data
  return (
    <div className="grid grid-cols-12 gap-3">
      <Panel className="col-span-12 xl:col-span-6" title="Sales desk — client morning brief (generated automatically)"
        right={text && <div className="flex gap-1.5"><button className="btn" onClick={() => { navigator.clipboard?.writeText(text); setCopied(true); setTimeout(() => setCopied(false), 1500) }}><Copy size={12} /> {copied ? 'Copied' : 'Copy'}</button><button className="btn" onClick={dl}><Download size={12} /> Brief (.txt)</button></div>}
        footer="Built from the same live data as the terminal (quotes, curves, credit, vol, currency strength, cycle regime, calendar). Facts only; interpretations are rule-based.">
        <div className="px-3.5 pb-3">
          {brief.data?.error && <Warning kind="error">{brief.data.error}</Warning>}
          {text ? <pre className="max-h-[520px] overflow-y-auto whitespace-pre-wrap rounded-lg border border-line bg-panel2/40 p-3 font-mono text-[11.5px] leading-relaxed">{text}</pre> : <Skeleton rows={10} />}
        </div>
      </Panel>
      <Panel className="col-span-12 xl:col-span-6" title="Trade ideas — transparent quantitative rules" footer={I?.method || ''}>
        <div className="max-h-[600px] space-y-2 overflow-y-auto px-3.5 pb-3">
          {!I ? <Skeleton rows={8} /> : !I.ideas.length ? <div className="text-xs text-faint">No rule is triggered today — no idea is forced.</div> : I.ideas.map((x: any, i: number) => (
            <div key={i} className="rounded-lg border-l-2 border-warn bg-panel2/40 px-3 py-2 text-xs">
              <div className="flex justify-between text-2xs"><span className="uppercase tracking-wider text-faint">{x.asset_class}</span><span className={`font-semibold ${x.conviction === 'HIGH' ? 'text-up' : x.conviction === 'MEDIUM' ? 'text-warn' : 'text-faint'}`}>CONVICTION {x.conviction}</span></div>
              <div className="font-semibold">{x.title} <span className="text-2xs text-mute">· {x.direction} · {x.horizon}</span></div>
              <div className="text-2xs text-accent">⚑ {x.trigger}</div>
              <div className="mt-0.5">{x.thesis}</div>
              <div className="mt-0.5"><b className="text-2xs text-warn">IMPLEMENTATION</b> {x.implementation}</div>
              <div><b className="text-2xs text-warn">RISK</b> {x.risk}</div>
              <div className="mt-1 border-t border-dashed border-line pt-1 text-2xs text-mute">{x.backtest}</div>
            </div>
          ))}
          {I && <div className="text-2xs text-faint">Updated {fmtDate(new Date(I.ts * 1000).toISOString().slice(0, 10))}. Educational illustrations of rule-based signals, not investment recommendations.</div>}
        </div>
      </Panel>
    </div>
  )
}
