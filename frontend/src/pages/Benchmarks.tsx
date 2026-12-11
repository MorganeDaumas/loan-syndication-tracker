import { useMemo, useState } from 'react'
import { CurveChart, LineChart } from '../components/Charts'
import { Bp, ExtLink, PageHeader, Panel, Seg, Skeleton, SourceLine, StaleNotice, Warning } from '../components/ui'
import { usePoll } from '../hooks/usePoll'
import { FLAG, fmtDate, fmtNum, fmtSigned } from '../lib/format'

/** Rates & Benchmarks: the reference rates loans are priced on (Euribor, overnight risk-free rates),
 *  central-bank policy rates, and an all-in cost calculator for a term loan or a revolving facility. */

const CCY2CC: Record<string, string> = { USD: 'US', EUR: 'EU', GBP: 'GB' }

type Row = { code: string; name: string; value: number | null; date: string | null; chg_1d_bp: number | null; chg_1m_bp: number | null; chg_1y_bp: number | null; series: [string, number][]; tenor?: number; ccy?: string; admin?: string; avg30?: number | null; avg90?: number | null }

function valueOnOrBefore(series: [string, number][], target: string): number | null {
  let v: number | null = null
  for (const [d, x] of series) { if (d <= target) v = x; else break }
  return v
}
function shiftDate(d: string, days: number): string {
  const t = new Date(d + 'T00:00:00Z'); t.setUTCDate(t.getUTCDate() - days); return t.toISOString().slice(0, 10)
}

export default function Benchmarks() {
  const { data, loading, error, updatedAt } = usePoll<any>('/ls/benchmarks', 20000)
  const [hist, setHist] = useState('3M')
  if (loading && !data) return <Skeleton rows={18} />
  if (error && !data) return <Warning kind="error">Benchmark data unavailable: {error}</Warning>

  const eurEnv = data?.euribor
  const eur: Row[] = eurEnv?.data?.tenors || []
  const rfrEnvs: any[] = data?.rfr || []
  const rfr: Row[] = rfrEnvs.map((e) => e?.data).filter(Boolean)
  const cbEnv = data?.central_banks
  const banks: any[] = (cbEnv?.banks || []).filter((b: any) => ['ECB', 'FED', 'BOE', 'SNB', 'BOJ'].includes(b.code))
  const problems: string[] = [...(eurEnv?.data?.problems || []), ...rfr.flatMap((r: any) => r.problems || [])]

  const all: (Row & { group: string; src?: any })[] = [
    ...eur.map((r) => ({ ...r, group: 'Euribor (EUR term rates)', src: eurEnv })),
    ...rfr.map((r, i) => ({ ...r, group: 'Overnight risk-free rates', src: rfrEnvs.filter((e) => e?.data)[i] })),
  ]
  const histOpts = [...eur.map((r) => ({ v: r.code, l: `Euribor ${r.code}` })), ...rfr.map((r) => ({ v: r.code, l: r.name }))]
  const sel = all.find((r) => r.code === hist)

  return (
    <div className="space-y-3">
      <PageHeader title="Rates & benchmarks"
        subtitle="The reference rates that loans are priced on: a floating-rate loan pays benchmark + margin. Official publications, with their delays shown." />

      <div className="grid grid-cols-2 gap-2 sm:grid-cols-4 lg:grid-cols-8">
        {all.map((r) => (
          <div key={r.code} className="panel px-3 py-2" title={`${r.group} · ${r.src?.source || ''}`}>
            <div className="truncate text-2xs text-faint">{r.code.match(/^\d/) ? `${FLAG.EU} Euribor ${r.code}` : `${FLAG[CCY2CC[r.ccy || ''] || ''] || ''} ${r.name}`}</div>
            <div className="num text-[15px] font-semibold">{r.value != null ? `${fmtNum(r.value, 3)}%` : <span className="text-faint">unavailable</span>}</div>
            <div className="truncate text-2xs text-mute"><Bp v={r.chg_1d_bp} className="text-2xs" /> · {fmtDate(r.date)}</div>
          </div>
        ))}
        {all.length === 0 && <div className="col-span-full"><Warning kind="error">No benchmark could be loaded right now. No value is shown rather than an estimate.</Warning></div>}
      </div>
      {problems.length > 0 && <Warning>Quality control rejected some observations: {problems.join(' · ')}</Warning>}

      <div className="grid grid-cols-12 gap-3">
        <Panel className="col-span-12 xl:col-span-6" title="Euribor term structure"
          footer={eurEnv && <SourceLine source={eurEnv.source} url={eurEnv.source_url} status={`${eurEnv.frequency} · ${eurEnv.status}`} updated={eurEnv.fetched_at} />}>
          <div className="px-3.5 pb-3">
            <StaleNotice env={eurEnv} />
            {eur.length > 0 ? (() => {
              const last = eur.map((r) => r.date).filter(Boolean).sort().pop() as string
              const mk = (days: number) => eur.map((r) => ({ tenor: r.tenor as number, yield: days ? valueOnOrBefore(r.series, shiftDate(last, days)) : r.value })).filter((p) => p.yield != null) as { tenor: number; yield: number }[]
              return <CurveChart height={250} curves={[
                { name: 'Latest', color: 'var(--series-1)', date: last, points: mk(0), width: 2.6 },
                { name: '1 month earlier', color: 'var(--series-2)', date: shiftDate(last, 30), points: mk(30), width: 1.5 },
                { name: '1 year earlier', color: 'var(--series-7)', date: shiftDate(last, 365), points: mk(365), width: 1.5, dashed: true },
              ]} />
            })() : <Warning kind="error">Euribor unavailable{eurEnv?.error ? `: ${eurEnv.error}` : ''}</Warning>}
            <div className="mt-2 text-2xs leading-relaxed text-faint">An upward-sloping curve (12M above 1M) means the market expects rates to rise; banks price loans off the tenor of the interest period (usually 3M or 6M). {eurEnv?.licence}</div>
          </div>
        </Panel>

        <Panel className="col-span-12 xl:col-span-6" title="History"
          right={histOpts.length > 0 && <Seg value={hist} options={histOpts} onChange={setHist} />}
          footer={sel?.src && <SourceLine source={sel.src.source} url={sel.src.source_url} status={sel.src.status} updated={sel.src.fetched_at} />}>
          <div className="px-3.5 pb-3">
            {sel && sel.series.length > 1
              ? <LineChart height={250} unit="%" digits={3} series={[{ name: sel.code.match(/^\d/) ? `Euribor ${sel.code}` : sel.name, color: 'var(--series-1)', points: sel.series.map(([t, v]) => ({ t, v })) }]} />
              : <div className="py-10 text-center text-2xs text-faint">No history available for this benchmark.</div>}
          </div>
        </Panel>

        <Panel className="col-span-12" title="All benchmarks" footer="Changes in basis points (1 bp = 0.01 percentage point). Each rate keeps the publication delay of its administrator.">
          <div className="overflow-x-auto">
            <table className="qt">
              <thead><tr><th>Benchmark</th><th>Currency</th><th>Administrator</th><th>Rate</th><th>Date</th><th>1 day</th><th>1 month</th><th>1 year</th><th>Source</th></tr></thead>
              <tbody>
                {all.map((r) => (
                  <tr key={r.code} onClick={() => setHist(r.code)}>
                    <td className="font-medium">{r.code.match(/^\d/) ? `Euribor ${r.code}` : r.name}{r.avg30 != null && <span className="ml-2 text-2xs text-faint">30d avg {fmtNum(r.avg30, 3)}% · 90d avg {fmtNum(r.avg90 ?? null, 3)}%</span>}</td>
                    <td>{r.ccy || 'EUR'}</td>
                    <td className="text-mute">{r.admin || 'EMMI'}</td>
                    <td className="num font-medium">{r.value != null ? `${fmtNum(r.value, 3)}%` : '—'}</td>
                    <td className="text-mute">{fmtDate(r.date)}</td>
                    <td><Bp v={r.chg_1d_bp} /></td>
                    <td><Bp v={r.chg_1m_bp} /></td>
                    <td><Bp v={r.chg_1y_bp} /></td>
                    <td className="text-2xs text-faint">{r.src?.status}</td>
                  </tr>
                ))}
                {(data?.not_shown || []).map((n: any) => (
                  <tr key={n.code} className="!cursor-default">
                    <td className="font-medium text-mute">{n.name}</td><td>—</td><td className="text-mute">{n.admin}</td>
                    <td className="text-faint">not shown</td>
                    <td colSpan={5} className="!whitespace-normal text-left text-2xs text-faint">{n.reason} <ExtLink href={n.url}>official page</ExtLink></td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </Panel>

        <Panel className="col-span-12 xl:col-span-7" title="Central-bank policy rates"
          right={<span className="text-2xs text-faint">multi-source verified, as in Markets Terminal</span>}
          footer={<SourceLine source="Official statements and data portals (Fed, ECB, BoE, SNB, BoJ)" updated={cbEnv?.fetched_at || updatedAt} />}>
          <div className="overflow-x-auto">
            <table className="qt">
              <thead><tr><th>Central bank</th><th>Rate</th><th>Last change</th><th>Next decision</th><th>Check</th></tr></thead>
              <tbody>
                {banks.map((b) => (
                  <tr key={b.code} className="!cursor-default">
                    <td className="font-medium">{FLAG[b.country]} {b.name} <span className="text-2xs text-faint">{b.label}</span></td>
                    <td className="num font-medium">{b.rate != null ? (b.lower != null ? `${fmtNum(b.lower, 2)}–${fmtNum(b.rate, 2)}%` : `${fmtNum(b.rate, 2)}%`) : <span className="text-faint">unavailable</span>}</td>
                    <td className="text-mute">{b.last_change ? `${fmtSigned(b.last_change.bp, 0)} bp · ${fmtDate(b.last_change.date)}` : '—'}</td>
                    <td className="text-mute">{b.next_meeting ? fmtDate(b.next_meeting.date) : '—'}</td>
                    <td>{b.checks?.status === 'verified' ? <span className="text-up">✓ {b.checks.n_agree} sources</span>
                      : b.checks?.status === 'warning' ? <span className="text-warn" title={(b.checks.messages || []).join(' · ')}>⚠ check</span> : <span className="text-faint">—</span>}</td>
                  </tr>
                ))}
              </tbody>
            </table>
            {banks.length === 0 && <div className="p-3"><Warning kind="error">Central-bank rates unavailable right now{cbEnv?.error ? `: ${cbEnv.error}` : ''}. No value is shown rather than an estimate.</Warning></div>}
          </div>
        </Panel>

        <Panel className="col-span-12 xl:col-span-5" title="Loan cost calculator">
          <LoanCalculator bench={all} />
        </Panel>
      </div>
    </div>
  )
}

function Field({ label, value, onChange, step = 1, suffix }: { label: string; value: number; onChange: (v: number) => void; step?: number; suffix?: string }) {
  return (
    <label className="block">
      <span className="text-2xs text-faint">{label}</span>
      <div className="flex items-center gap-1">
        <input type="number" className="input num" value={Number.isFinite(value) ? value : ''} step={step}
          onChange={(e) => onChange(e.target.value === '' ? NaN : parseFloat(e.target.value))} />
        {suffix && <span className="text-2xs text-faint">{suffix}</span>}
      </div>
    </label>
  )
}

function LoanCalculator({ bench }: { bench: (Row & { group: string })[] }) {
  const usable = bench.filter((b) => b.value != null)
  const [ref, setRef] = useState<string>(usable.find((b) => b.code === '3M') ? '3M' : usable[0]?.code || 'custom')
  const [custom, setCustom] = useState(3)
  const [kind, setKind] = useState<'term' | 'rcf'>('rcf')
  const [amount, setAmount] = useState(100)
  const [margin, setMargin] = useState(200)
  const [floorOn, setFloorOn] = useState(true)
  const [cfPct, setCfPct] = useState(35)
  const [util, setUtil] = useState(30)
  const [utilFee, setUtilFee] = useState(10)
  const [utilThr, setUtilThr] = useState(33)
  const [upfront, setUpfront] = useState(75)
  const [tenor, setTenor] = useState(5)

  const b = usable.find((x) => x.code === ref)
  const rawBase = ref === 'custom' ? custom : b?.value ?? NaN
  const r = useMemo(() => {
    const base = floorOn ? Math.max(0, rawBase) : rawBase
    const m = margin / 100
    const drawnRate = base + m
    const cf = (cfPct / 100) * m
    const upAnn = tenor > 0 ? upfront / 100 / tenor : NaN
    if (kind === 'term') {
      const allIn = drawnRate + upAnn
      return { base, drawnRate, cf, upAnn, allIn, annual: (amount * allIn) / 100, ofCommit: allIn, uf: 0 }
    }
    const u = Math.min(100, Math.max(0, util)) / 100
    const uf = util > utilThr ? utilFee / 100 : 0
    const annual = amount * (u * (drawnRate + uf) + (1 - u) * cf + upAnn) / 100
    return { base, drawnRate, cf, upAnn, uf, annual, ofCommit: (annual / amount) * 100, allIn: u > 0 ? (annual / (amount * u)) * 100 : NaN }
  }, [rawBase, floorOn, margin, cfPct, tenor, upfront, kind, util, utilFee, utilThr, amount])
  const pct = (v: number, d = 3) => (Number.isFinite(v) ? `${fmtNum(v, d)}%` : '—')

  return (
    <div className="space-y-3 px-3.5 pb-3">
      <div className="flex flex-wrap items-center gap-2">
        <Seg value={kind} options={[{ v: 'rcf', l: 'Revolving facility (RCF)' }, { v: 'term', l: 'Term loan (fully drawn)' }]} onChange={setKind} />
        <select className="input !w-auto" value={ref} onChange={(e) => setRef(e.target.value)}>
          {usable.map((x) => <option key={x.code} value={x.code}>{x.code.match(/^\d/) ? `Euribor ${x.code}` : x.name} · {fmtNum(x.value, 3)}% ({fmtDate(x.date)})</option>)}
          <option value="custom">Custom rate</option>
        </select>
        <label className="flex items-center gap-1 text-2xs text-mute"><input type="checkbox" checked={floorOn} onChange={(e) => setFloorOn(e.target.checked)} /> 0% floor</label>
      </div>
      <div className="grid grid-cols-2 gap-2 sm:grid-cols-3">
        {ref === 'custom' && <Field label="Custom benchmark" value={custom} onChange={setCustom} step={0.01} suffix="%" />}
        <Field label="Facility amount" value={amount} onChange={setAmount} suffix="m" />
        <Field label="Margin" value={margin} onChange={setMargin} step={5} suffix="bp" />
        <Field label="Upfront fee" value={upfront} onChange={setUpfront} step={5} suffix="bp" />
        <Field label="Tenor" value={tenor} onChange={setTenor} step={0.5} suffix="years" />
        {kind === 'rcf' && <>
          <Field label="Commitment fee" value={cfPct} onChange={setCfPct} suffix="% of margin" />
          <Field label="Average utilisation" value={util} onChange={setUtil} suffix="%" />
          <Field label="Utilisation fee" value={utilFee} onChange={setUtilFee} suffix="bp" />
          <Field label="…charged above" value={utilThr} onChange={setUtilThr} suffix="% drawn" />
        </>}
      </div>
      <div className="grid grid-cols-2 gap-2 rounded-lg border border-line bg-panel2 p-2.5 text-xs sm:grid-cols-3">
        <div><div className="text-2xs text-faint">Benchmark used</div><div className="num font-medium">{pct(r.base)}</div></div>
        <div><div className="text-2xs text-faint">Interest on drawn amounts</div><div className="num font-medium">{pct(r.drawnRate)}</div></div>
        <div><div className="text-2xs text-faint">Upfront fee, per year</div><div className="num font-medium">{pct(r.upAnn)}</div></div>
        {kind === 'rcf' && <div><div className="text-2xs text-faint">Commitment fee on undrawn</div><div className="num font-medium">{pct(r.cf)}</div></div>}
        <div><div className="text-2xs text-faint">{kind === 'rcf' ? 'All-in cost on drawn amounts' : 'All-in cost'}</div><div className="num text-sm font-semibold text-accent">{pct(r.allIn)}</div></div>
        <div><div className="text-2xs text-faint">Annual cost</div><div className="num text-sm font-semibold">{Number.isFinite(r.annual) ? `${fmtNum(r.annual, 2)}m` : '—'}{kind === 'rcf' && <span className="ml-1 text-2xs font-normal text-mute">({pct(r.ofCommit)} of commitment)</span>}</div></div>
      </div>
      <div className="text-2xs leading-relaxed text-faint">
        A teaching tool, not a quote. Interest = benchmark + margin on drawn amounts; commitment fee = % of the margin on undrawn amounts; the upfront fee is spread evenly over the tenor; a utilisation fee applies to drawn amounts when average use exceeds the threshold. Example from the course manual: RCF of 100m, margin 2.00%, commitment fee 35% of margin = 0.70% a year on the undrawn part.
      </div>
    </div>
  )
}
