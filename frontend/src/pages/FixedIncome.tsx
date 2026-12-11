import { useMemo, useState } from 'react'
import { CurveChart, LineChart, tenorLabel } from '../components/Charts'
import { RatesLabSection } from '../components/RatesLab'
import { Bp, PageHeader, Panel, Seg, Skeleton, SourceLine, StaleNotice, StatusBadge, Warning } from '../components/ui'
import { usePoll } from '../hooks/usePoll'
import { FLAG, ago, fmtDate, fmtNum, fmtSigned, fmtTime } from '../lib/format'
import type { Quote } from '../lib/types'
import { useQuotes } from '../store/quotes'
import { useUI } from '../store/ui'

const CURVES = [{ v: 'US', l: '🇺🇸 US Treasuries' }, { v: 'DE', l: '🇩🇪 Germany' }, { v: 'GB', l: '🇬🇧 UK gilts' }, { v: 'EA_AAA', l: '🇪🇺 EA AAA' }, { v: 'EA_ALL', l: '🇪🇺 EA all' }, { v: 'FR', l: '🇫🇷 France' }, { v: 'IT', l: '🇮🇹 Italy' }]
const CMP = [{ k: 'current', l: 'Current', c: 'var(--series-1)', w: 2.6 }, { k: 'prev_day', l: 'Previous day', c: 'rgb(var(--faint))', w: 1.5, dashed: true }, { k: 'prev_month', l: '1 month ago', c: 'var(--series-2)', w: 1.5 }, { k: 'prev_year', l: '1 year ago', c: 'var(--series-7)', w: 1.5 }]
const SER_ID: Record<string, (t: string) => string> = { US: (t) => `UST:${t}`, DE: (t) => `BBK:${t}` }

export default function FixedIncome() {
  const curves = usePoll<any>('/rates/curves', 900000)
  const spreads = usePoll<any>('/rates/spreads', 300000)
  const credit = usePoll<any>('/rates/credit', 1800000)
  const e10 = usePoll<any>('/rates/euro10y', 3600000)
  const intraday = usePoll<any>('/rates/intraday', 20000)
  const cb = usePoll<any>('/centralbanks', 1800000)
  const news = usePoll<any>('/news', 300000)
  const quotes = useQuotes((s) => s.quotes)
  const openDrawer = useUI((s) => s.openDrawer)
  const [country, setCountry] = useState('US')
  const [show, setShow] = useState<Record<string, boolean>>({ current: true, prev_day: true, prev_month: true, prev_year: true })
  const [spreadSel, setSpreadSel] = useState(0)
  const [creditSel, setCreditSel] = useState(1)

  const env = curves.data?.[country]
  const snaps = env?.data?.snapshots
  const defs = useMemo(() => CMP.filter((c) => show[c.k] && snaps?.[c.k]).map((c) => ({ name: c.l, color: c.c, date: snaps[c.k].date, points: snaps[c.k].points, dashed: c.dashed, width: c.w })), [snaps, show])

  return (
    <div className="space-y-3">
      <PageHeader title="Fixed income & rates" subtitle="Sovereign curves, spreads, credit and central-bank policy — official sources, end-of-day unless flagged intraday" />

      <div className="grid grid-cols-2 gap-2 sm:grid-cols-3 lg:grid-cols-5 2xl:grid-cols-10">
        {(intraday.data?.quotes || []).map((x: Quote) => {
          const q = quotes[x.symbol] || x
          return (
            <button key={x.symbol} onClick={() => openDrawer(x.symbol, x.name)} className="panel px-3 py-2 text-left hover:border-accent/50">
              <div className="flex items-center justify-between text-2xs text-faint"><span className="truncate">{FLAG.US} {x.name.replace(' Treasury yield', '').replace(' (CME micro yield future)', '*')}</span><StatusBadge status={q.status} compact /></div>
              <div className="num text-[15px] font-semibold">{fmtNum(q.price, 3)}%</div>
              <Bp v={q.change != null ? q.change * 100 : null} className="text-2xs" />
            </button>
          )
        })}
        {(cb.data?.banks || []).filter((b: any) => b.rate != null).slice(0, 5).map((b: any) => (
          <div key={b.code} className="panel px-3 py-2">
            <div className="text-2xs text-faint">{FLAG[b.country]} {b.short} policy rate</div>
            <div className="num text-[15px] font-semibold">{b.lower != null ? `${fmtNum(b.lower, 2)}–${fmtNum(b.rate, 2)}` : fmtNum(b.rate, 2)}%</div>
            <div className="text-2xs text-mute">{b.last_change ? <>last {fmtSigned(b.last_change.bp, 0)}bp · {fmtDate(b.last_change.date)}</> : '—'}</div>
          </div>
        ))}
      </div>

      <div className="grid grid-cols-12 gap-3">
        <Panel className="col-span-12 xl:col-span-8" title="Yield curve"
          right={<Seg value={country} options={CURVES} onChange={setCountry} />}
          footer={env && <SourceLine source={env.source} url={env.source_url} status={`${env.frequency} · ${env.status}`} updated={env.fetched_at} />}>
          <div className="px-3.5 pb-3">
            {['FR', 'IT'].includes(country) ? (
              <div className="space-y-2 py-6">
                <Warning kind="info">{curves.data?.unavailable?.[country]}</Warning>
                <Warning kind="info">No free official source publishes daily OAT/BTP curves (a paid feed would be needed — see Data Sources). Below is the official ECB monthly 10Y benchmark.</Warning>
                {e10.data?.data?.[country] && <LineChart height={220} digits={2} unit="%" series={[{ name: `${country} 10Y`, color: 'var(--series-1)', points: e10.data.data[country].slice(-120).map(([t, v]: any) => ({ t, v })) }, { name: 'DE 10Y', color: 'var(--series-2)', points: e10.data.data.DE.slice(-120).map(([t, v]: any) => ({ t, v })) }]} />}
              </div>
            ) : (
              <>
                <StaleNotice env={env} />
                <div className="mb-2 flex flex-wrap gap-1.5">
                  {CMP.map((c) => (
                    <button key={c.k} onClick={() => setShow((s) => ({ ...s, [c.k]: !s[c.k] }))} disabled={c.k === 'current'}
                      className={`inline-flex items-center gap-1.5 rounded-md border px-2 py-0.5 text-2xs ${show[c.k] ? 'border-accent/60 text-ink' : 'border-line text-faint'}`}>
                      <span className="h-0.5 w-3 rounded" style={{ background: c.c }} />{c.l}{snaps?.[c.k] ? ` (${fmtDate(snaps[c.k].date)})` : ''}
                    </button>
                  ))}
                </div>
                {snaps ? <CurveChart curves={defs} height={280} /> : curves.loading ? <Skeleton rows={6} /> : <Warning kind="error">Curve unavailable{env?.error ? `: ${env.error}` : ''}</Warning>}
                {snaps?.current && (
                  <div className="mt-2 overflow-x-auto">
                    <table className="qt text-xs">
                      <thead><tr><th>Tenor</th>{snaps.current.points.map((p: any) => <th key={p.tenor}>{tenorLabel(p.tenor)}</th>)}</tr></thead>
                      <tbody>
                        <tr className="!cursor-default"><td className="font-medium">Yield %</td>{snaps.current.points.map((p: any) => (
                          <td key={p.tenor} className="num font-medium" onClick={() => SER_ID[country] && openDrawer(SER_ID[country](String(p.tenor)), `${country} ${tenorLabel(p.tenor)}`)}>{fmtNum(p.yield, 3)}</td>
                        ))}</tr>
                        {(['prev_day', 'prev_month', 'prev_year'] as const).map((k) => snaps[k] && (
                          <tr key={k} className="!cursor-default">
                            <td className="text-mute">Δ vs {CMP.find((c) => c.k === k)!.l.toLowerCase()} (bp)</td>
                            {snaps.current.points.map((p: any) => {
                              const o = snaps[k].points.find((x: any) => x.tenor === p.tenor)
                              return <td key={p.tenor}>{o ? <Bp v={(p.yield - o.yield) * 100} className="text-[11px]" /> : '—'}</td>
                            })}
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                )}
                {env?.note && <div className="mt-2 text-2xs text-faint">{env.note}</div>}
              </>
            )}
          </div>
        </Panel>

        <Panel className="col-span-12 xl:col-span-4" title="Spreads" footer="Curve spreads: steepening / flattening · cross-market spreads: widening (red) / tightening (green) · daily spreads from official EOD curves; euro sovereign spreads from ECB monthly 10Y benchmarks">
          {spreads.loading && !spreads.data ? <Skeleton /> : (
            <div>
              {spreads.data?.intraday && (
                <div className="mx-3.5 mb-2 rounded-lg border border-accent/30 bg-accent/5 px-2.5 py-1.5 text-2xs">
                  <div className="flex justify-between"><span className="text-mute">US 2s10s intraday (indicative)</span><span className="num font-semibold">{fmtNum(spreads.data.intraday.bp, 1)} bp</span></div>
                  <div className="text-faint">{spreads.data.intraday.source} · {fmtTime(spreads.data.intraday.ts)}</div>
                </div>
              )}
              <table className="qt text-xs">
                <thead><tr><th>Spread</th><th>Level</th><th>1d</th><th>1m</th><th>Trend</th></tr></thead>
                <tbody>
                  {(spreads.data?.data || []).map((s: any, i: number) => {
                    const ch = s.frequency === 'Monthly' ? s.chg_1m : s.chg_1d
                    return (
                      <tr key={s.name} onClick={() => setSpreadSel(i)} className={spreadSel === i ? '!bg-accent/10' : ''}>
                        <td className="max-w-[160px] truncate" title={`${s.name} · ${s.source} · as of ${s.date}`}>{s.name}{s.frequency === 'Monthly' && <span className="ml-1 text-[9px] text-faint">M</span>}</td>
                        <td className="num font-medium">{fmtNum(s.bp, 1)}</td>
                        <td>{s.frequency === 'Monthly' ? <span className="text-faint">—</span> : <Bp v={s.chg_1d} className="text-[11px]" />}</td>
                        <td><Bp v={s.chg_1m} className="text-[11px]" /></td>
                        {/10Y – 2Y/.test(s.name) ? (
                          <td className="text-2xs text-mute">{ch == null ? '—' : ch > 0.05 ? 'Steepening' : ch < -0.05 ? 'Flattening' : 'Stable'}</td>
                        ) : (
                          <td className={`text-2xs ${ch > 0 ? 'text-down' : ch < 0 ? 'text-up' : 'text-flat'}`}>{ch == null ? '—' : ch > 0.05 ? 'Widening' : ch < -0.05 ? 'Tightening' : 'Stable'}</td>
                        )}
                      </tr>
                    )
                  })}
                </tbody>
              </table>
              {spreads.data?.data?.[spreadSel] && (
                <div className="px-3 pt-2">
                  <div className="mb-1 text-2xs text-faint">{spreads.data.data[spreadSel].name} (bp) · as of {fmtDate(spreads.data.data[spreadSel].date)}</div>
                  <LineChart height={150} digits={1} unit=" bp" zeroLine series={[{ name: spreads.data.data[spreadSel].name, color: 'var(--series-1)', points: spreads.data.data[spreadSel].series.map(([t, v]: any) => ({ t, v })) }]} />
                </div>
              )}
            </div>
          )}
        </Panel>
      </div>

      <div className="grid grid-cols-12 gap-3">
        <Panel className="col-span-12 xl:col-span-6" title="Euro-area 10Y government yields (monthly averages)"
          footer={<SourceLine source="ECB – long-term interest rates for convergence purposes" url="https://data.ecb.europa.eu/data/datasets/IRS" status="Monthly · official" updated={e10.data?.fetched_at} />}>
          <StaleNotice env={e10.data} />
          {e10.data?.data && <EuroTable data={e10.data.data} />}
        </Panel>
        <Panel className="col-span-12 xl:col-span-6" title="Credit spreads (ICE BofA option-adjusted)"
          footer={<SourceLine source="ICE BofA indices via FRED" url="https://fred.stlouisfed.org/categories/32348" status="Daily, 1-day lag · values in % (×100 = bp)" updated={credit.data?.fetched_at} />}>
          <StaleNotice env={credit.data} />
          <table className="qt text-xs">
            <thead><tr><th>Index</th><th>OAS</th><th>1d</th><th>1m</th><th>As of</th></tr></thead>
            <tbody>
              {(credit.data?.data || []).map((c: any, i: number) => (
                <tr key={c.id} onClick={() => setCreditSel(i)} className={creditSel === i ? '!bg-accent/10' : ''}>
                  <td>{c.name}</td>
                  <td className="num font-medium">{fmtNum(c.value * 100, 0)} bp</td>
                  <td><Bp v={c.chg_1d_bp} d={0} className="text-[11px]" /></td>
                  <td><Bp v={c.chg_1m_bp} d={0} className="text-[11px]" /></td>
                  <td className="text-2xs text-faint">{fmtDate(c.date)}</td>
                </tr>
              ))}
            </tbody>
          </table>
          {credit.data?.data?.[creditSel] && (
            <div className="px-3 py-2">
              <LineChart height={150} digits={0} unit=" bp" series={[{ name: credit.data.data[creditSel].name, color: 'var(--series-2)', points: credit.data.data[creditSel].series.map(([t, v]: any) => ({ t, v: v * 100 })) }]} />
            </div>
          )}
        </Panel>
      </div>

      <RatesLabSection />

      <CentralBanks cb={cb.data} news={news.data?.data?.items || []} />
    </div>
  )
}

const E_NAMES: Record<string, string> = { DE: 'Germany', FR: 'France', IT: 'Italy', ES: 'Spain', NL: 'Netherlands', BE: 'Belgium', AT: 'Austria', PT: 'Portugal', GR: 'Greece', IE: 'Ireland', FI: 'Finland' }

function EuroTable({ data }: { data: Record<string, [string, number][]> }) {
  const de = data.DE || []
  const deLast = de[de.length - 1]
  const [sel, setSel] = useState<string[]>(['FR', 'IT', 'ES'])
  const rows = Object.keys(E_NAMES).filter((c) => data[c]?.length)
  return (
    <div>
      <table className="qt text-xs">
        <thead><tr><th>Country</th><th>10Y %</th><th>m/m (bp)</th><th>Spread vs Bund</th><th>Spread m/m</th><th>Month</th></tr></thead>
        <tbody>
          {rows.map((c) => {
            const s = data[c]
            const last = s[s.length - 1]
            const prev = s[s.length - 2]
            const dePrev = de.find((x) => x[0] === prev?.[0])
            const spr = deLast && last[0] === deLast[0] ? (last[1] - deLast[1]) * 100 : null
            const sprPrev = prev && dePrev ? (prev[1] - dePrev[1]) * 100 : null
            return (
              <tr key={c} onClick={() => setSel((x) => (x.includes(c) ? x.filter((y) => y !== c) : [...x, c].slice(-4)))} className={sel.includes(c) ? '!bg-accent/10' : ''}>
                <td>{FLAG[c]} {E_NAMES[c]}</td>
                <td className="num font-medium">{fmtNum(last[1], 3)}</td>
                <td>{prev ? <Bp v={(last[1] - prev[1]) * 100} className="text-[11px]" /> : '—'}</td>
                <td className="num">{c === 'DE' ? '—' : spr != null ? `${fmtNum(spr, 0)} bp` : '—'}</td>
                <td>{c !== 'DE' && spr != null && sprPrev != null ? <Bp v={spr - sprPrev} d={0} className="text-[11px]" /> : '—'}</td>
                <td className="text-2xs text-faint">{fmtDate(last[0], 'month')}</td>
              </tr>
            )
          })}
        </tbody>
      </table>
      <div className="px-3 py-2">
        <div className="mb-1 text-2xs text-faint">Spread vs Bund (bp) — click rows to select countries</div>
        <LineChart height={170} digits={0} unit=" bp" series={sel.filter((c) => c !== 'DE').map((c, i) => {
          const dm = new Map(de)
          return { name: E_NAMES[c], color: `var(--series-${i + 1})`, points: data[c].filter(([t]) => dm.has(t)).slice(-180).map(([t, v]) => ({ t, v: (v - (dm.get(t) as number)) * 100 })) }
        })} />
      </div>
    </div>
  )
}

function CentralBanks({ cb, news }: { cb: any; news: any[] }) {
  if (!cb) return <Skeleton rows={6} />
  const feedSource: Record<string, string> = { FED: 'Federal Reserve', ECB: 'ECB', BOE: 'Bank of England', SNB: 'Swiss National Bank', BOJ: 'Bank of Japan' }
  return (
    <Panel title="Central bank monitor" footer="Each rate is cross-checked against several official sources (central-bank statements, decision tables, official data feeds) and re-verified every few minutes — every minute around a decision. A warning appears if sources disagree or a scheduled decision is not yet confirmed. ✓ agrees · … not yet updated · – unavailable · ✗ disagrees.">
      <div className="grid grid-cols-1 gap-3 p-3 md:grid-cols-2 2xl:grid-cols-3">
        {cb.banks.map((b: any) => {
          const comms = news.filter((n) => n.source === feedSource[b.code]).slice(0, 3)
          return (
            <div key={b.code} className="rounded-xl border border-line bg-panel2/50 p-3">
              <div className="flex items-start justify-between">
                <div>
                  <div className="text-sm font-semibold">{FLAG[b.country]} {b.name}</div>
                  <div className="text-2xs text-faint">{b.label} · target: {b.target}</div>
                </div>
                <div className="text-right">
                  <div className="num text-xl font-semibold">{b.rate != null ? `${b.lower != null ? fmtNum(b.lower, 2) + '–' : ''}${fmtNum(b.rate, 2)}%` : '—'}</div>
                  {b.rate_5y != null && <div className="text-2xs text-mute">5Y LPR {fmtNum(b.rate_5y, 2)}%</div>}
                </div>
              </div>
              <div className="mt-2 grid grid-cols-2 gap-2 text-2xs">
                <div><div className="text-faint">Last change</div><div>{b.last_change ? <><span className={b.last_change.bp > 0 ? 'text-up' : 'text-down'}>{b.last_change.bp > 0 ? '▲' : '▼'} {fmtSigned(b.last_change.bp, 0)} bp</span> · {fmtDate(b.last_change.date)}</> : '—'}</div></div>
                <div><div className="text-faint">Next decision</div><div>{b.next_meeting ? <>{fmtDate(b.next_meeting.date, 'long')}{b.next_meeting.sep ? ' · SEP' : ''}</> : '—'}</div></div>
                {b.effective != null && <div><div className="text-faint">Effective fed funds</div><div className="num">{fmtNum(b.effective, 2)}%</div></div>}
                {b.estr != null && <div><div className="text-faint">€STR</div><div className="num">{fmtNum(b.estr, 3)}%</div></div>}
                {b.mro != null && <div><div className="text-faint">MRO / MLF</div><div className="num">{fmtNum(b.mro, 2)}% / {fmtNum(b.mlf, 2)}%</div></div>}
                {b.sonia != null && <div><div className="text-faint">SONIA</div><div className="num">{fmtNum(b.sonia, 3)}%</div></div>}
                {b.last_decision && <div className="col-span-2"><div className="text-faint">Latest decision</div><div>{fmtDate(b.last_decision.date)} — {b.last_decision.outcome}</div></div>}
              </div>
              {b.series?.length > 2 && (
                <div className="mt-2"><LineChart height={70} digits={2} unit="%" series={[{ name: b.short, color: 'var(--series-1)', points: b.series.map(([t, v]: any) => ({ t, v })), width: 1.6 }]} /></div>
              )}
              <div className="mt-2 space-y-1 border-t border-line/60 pt-2">
                {comms.length ? comms.map((n: any) => (
                  <a key={n.id} href={n.link} target="_blank" rel="noreferrer" className="block truncate text-2xs text-mute hover:text-accent" title={n.title}>• {n.title} <span className="text-faint">({ago(n.ts)})</span></a>
                )) : <div className="text-2xs text-faint">{b.code === 'PBOC' ? 'No official English RSS feed — see pbc.gov.cn' : 'No recent communications in feed'}</div>}
              </div>
              {b.checks?.status === 'warning' && (
                <div className="mt-2"><Warning kind="warn">{b.checks.messages.map((m: string, i: number) => <div key={i}>{m}</div>)}</Warning></div>
              )}
              {b.pending_decision && !b.checks?.messages?.length && (
                <div className="mt-2"><Warning kind="info">Decision of {fmtDate(b.pending_decision)} is being published — official sources are re-checked every minute.</Warning></div>
              )}
              {b.sources?.length > 0 && (
                <div className="mt-1.5 flex flex-wrap gap-x-2 gap-y-0.5 text-[9.5px] text-faint">
                  <span>Sources:</span>
                  {b.sources.map((s: any) => {
                    const ok = s.status === 'used' || s.status === 'agrees'
                    const bad = s.status === 'disagrees'
                    const mark = ok ? '✓' : bad ? '✗' : s.status === 'unavailable' ? '–' : '…'
                    const tip = `${s.name}: ${s.status}${s.rate != null ? ` · ${s.lower != null ? fmtNum(s.lower, 2) + '–' : ''}${fmtNum(s.rate, 2)}%` : ''}${s.as_of ? ` · as of ${s.as_of}` : ''}${s.detail ? ` · ${s.detail}` : ''}`
                    const cls = ok ? 'text-up' : bad ? 'text-down' : ''
                    return s.url
                      ? <a key={s.name} href={s.url} target="_blank" rel="noreferrer" title={tip} className="hover:text-accent"><span className={cls}>{mark}</span> {s.name}</a>
                      : <span key={s.name} title={tip}><span className={cls}>{mark}</span> {s.name}</span>
                  })}
                </div>
              )}
              <div className="mt-1.5 flex items-center justify-between text-[9.5px] text-faint">
                <span title={b.source} className={b.checks?.status === 'warning' ? 'text-warn' : ''}>{b.data_status}</span>
                <a href={b.url} target="_blank" rel="noreferrer" className="hover:text-accent">Official site ↗</a>
              </div>
              {b.error && <div className="mt-1"><Warning kind="error">{b.error}</Warning></div>}
            </div>
          )
        })}
      </div>
    </Panel>
  )
}
