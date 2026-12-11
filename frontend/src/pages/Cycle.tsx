import { useState } from 'react'
import { PageHeader, Panel, Seg, Skeleton, Warning } from '../components/ui'
import { CycleClock, KPI, Legend, PHASE_COLOR, PhaseStrip, TSChart, heat } from '../components/Viz'
import { usePoll } from '../hooks/usePoll'
import { fmtDate, fmtNum, fmtSigned } from '../lib/format'

const FAM = [{ v: 'Leading', l: 'Leading' }, { v: 'Coincident', l: 'Coincident' }, { v: 'Lagging', l: 'Lagging' }]
const METRIC = [{ v: 'ann', l: 'Average annual return' }, { v: 'sharpe', l: 'Return / risk (Sharpe)' }, { v: 'pos', l: '% of positive months' }]

export default function Cycle() {
  const { data, error, loading } = usePoll<any>('/cycle', 3600000)
  const [fam, setFam] = useState('Leading')
  const [metric, setMetric] = useState<'ann' | 'sharpe' | 'pos'>('ann')
  const [open, setOpen] = useState(false)
  const d = data?.data
  if (loading && !d) return <Skeleton rows={14} />
  if (!d) return <Warning kind="error">{data?.error || error || 'Cycle data unavailable'}</Warning>
  const rec = (d.recessions || []).map((r: any) => ({ start: r.start, end: r.end }))
  const cur = d.current
  const P = d.probabilities || {}
  const lastNy = P.nyfed?.[P.nyfed.length - 1]
  const lastCp = P.chauvet_piger?.[P.chauvet_piger.length - 1]
  const lastSahm = P.sahm?.[P.sahm.length - 1]
  const comp = d.composites || {}
  const play = cur ? d.playbook[cur.phase] : null
  const rows = d.indicators.filter((r: any) => !r.error)
  return (
    <div className="space-y-3">
      <PageHeader title="Business cycle & recession monitor" subtitle="US cycle clock, phase history, recession probabilities, leading / coincident / lagging indicators and asset returns by phase — FRED (LIVE)" />

      <div className="grid grid-cols-2 gap-2 md:grid-cols-3 xl:grid-cols-6">
        <KPI label="Current phase" value={<span style={{ color: cur ? PHASE_COLOR[cur.phase] : undefined }}>{cur?.phase || '—'}</span>} sub={cur ? `as of ${fmtDate(cur.m, 'month')}` : ''} />
        <KPI label="Activity vs trend (coincident)" value={`${fmtSigned(cur?.x, 2)} σ`} />
        <KPI label="Momentum (leading)" value={`${fmtSigned(cur?.y, 2)} σ`} />
        <KPI label="Recession prob. 12m (NY Fed model)" value={lastNy ? `${fmtNum(lastNy[1], 0)}%` : '—'} sub={lastNy ? fmtDate(lastNy[0], 'month') : ''} tone={lastNy && lastNy[1] > 50 ? 'down' : 'flat'} />
        <KPI label="Chauvet-Piger (recession now)" value={lastCp ? `${fmtNum(lastCp[1], 1)}%` : '—'} sub={lastCp ? fmtDate(lastCp[0], 'month') : ''} />
        <KPI label="Sahm rule (real-time)" value={lastSahm ? fmtNum(lastSahm[1], 2) : '—'} sub={lastSahm ? (lastSahm[1] >= 0.5 ? 'triggered (≥ 0.50)' : 'not triggered (< 0.50)') : ''} tone={lastSahm && lastSahm[1] >= 0.5 ? 'down' : 'up'} />
      </div>

      {play && (
        <div className="panel px-3.5 py-2 text-xs"><b className="text-warn">Phase reading — {cur.phase}:</b> {play.desc} <b className="text-up">Conventional playbook favours:</b> {play.favour} <b className="text-down">Avoid:</b> {play.avoid}
          <span className="text-faint"> (textbook allocation, compare with the measured returns below)</span></div>
      )}

      <div className="grid grid-cols-12 gap-3">
        <Panel className="col-span-12 xl:col-span-5" title="Cycle clock — last 24 months" footer="The economy turns clockwise: Recovery → Expansion → Late cycle → Contraction. White diamond: latest month.">
          <div className="px-3 pb-3"><CycleClock points={d.clock} height={340} /></div>
        </Panel>
        <Panel className="col-span-12 xl:col-span-7" title="Phases since 1995 and NBER recessions"
          footer={<span>{d.check && <><b className="text-warn">Historical check:</b> {fmtNum(d.check.pct_contraction, 0)}% of the {d.check.recession_months} NBER recession months since 1995 are classified “Contraction”; {fmtNum(d.check.pct_pre_late_or_contraction, 0)}% of the 12 months before a recession are “Late cycle” or “Contraction”. The method only uses data available at each date. </>}Top band: estimated phase each month. Grey zones: NBER recessions. Solid: activity level; dashed: leading momentum.</span>}>
          <div className="px-3 pb-3">
            <Legend items={Object.entries(PHASE_COLOR).map(([k, v]) => ({ label: k, color: v }))} />
            <div className="mt-1"><PhaseStrip items={d.timeline} /></div>
            <TSChart height={250} digits={2} regions={rec} hlines={[{ y: 0 }]} yLabel="score (σ)" series={[
              { name: 'Activity level (coincident)', color: 'rgb(var(--ink))', width: 1.6, points: d.timeline.map((t: any) => [t.m, t.x]) },
              { name: 'Momentum (leading)', color: 'rgb(var(--mute))', dashed: true, width: 1.4, points: d.timeline.map((t: any) => [t.m, t.y]) }]} />
          </div>
        </Panel>
      </div>

      <div className="grid grid-cols-12 gap-3">
        <Panel className="col-span-12 xl:col-span-7" title="US recession probability"
          footer="Orange: New York Fed model (Estrella–Mishkin), probability of a recession within 12 months from the 10Y − 3M slope: P = Φ(−0.533 − 0.633 × slope), approximated with FRED T10Y3M. Blue: Chauvet-Piger smoothed probability (FRED RECPROUSM156N) — is the economy already in recession, from employment, production, income and sales. Grey zones: NBER recessions.">
          <div className="px-3 pb-3"><TSChart height={270} unit="%" digits={1} regions={rec} hlines={[{ y: 50, color: 'rgb(var(--down))', label: '50%' }]} yLabel="probability (%)" yMin={0} yMax={100}
            series={[{ name: 'Yield curve (NY Fed), recession within 12 months', color: 'var(--series-4)', points: P.nyfed || [] },
              { name: 'Coincident indicators (Chauvet-Piger)', color: 'var(--series-1)', points: P.chauvet_piger || [] }]} /></div>
        </Panel>
        <Panel className="col-span-12 xl:col-span-5" title="10Y − 3M slope (US) · below 0 = recession signal"
          footer="The New York Fed's preferred leading indicator: every inversion since 1968 preceded a recession (grey zones) by 6–18 months. The recession often starts when the curve re-steepens.">
          <div className="px-3 pb-3"><TSChart height={270} unit=" pts" digits={2} regions={rec} hlines={[{ y: 0, color: 'rgb(var(--down))' }]} yLabel="percentage points"
            series={[{ name: '10Y − 3M', color: 'var(--series-1)', points: P.slope_3m || [] }]} /></div>
        </Panel>
        <Panel className="col-span-12 xl:col-span-6" title="Unemployment rate (US) · lagging indicator"
          footer={P.unrate_note ? `Latest ${fmtNum(P.unrate_note.last, 1)}% (${fmtDate(P.unrate_note.date, 'month')}), 12-month low ${fmtNum(P.unrate_note.low_12m, 1)}%. Unemployment bottoms just before recessions then rises abruptly: when it leaves its floor by more than 0.5 pt (Sahm rule), a recession has usually already begun.` : ''}>
          <div className="px-3 pb-3"><TSChart height={220} unit="%" digits={1} regions={rec} yLabel="%" series={[{ name: 'Unemployment rate', color: 'var(--series-4)', points: P.unrate || [] }]} /></div>
        </Panel>
        <Panel className="col-span-12 xl:col-span-6" title="Leading, coincident and lagging composites"
          footer="Each index = average of the z-scores of its family, signed so that up = stronger activity. CFA reading: the leading index (orange) turns first, the coincident (white) confirms, the lagging (dashed) follows. A leading index diving below 0 while the coincident is still high = late cycle.">
          <div className="px-3 pb-3"><TSChart height={220} digits={2} regions={rec} hlines={[{ y: 0 }]} yLabel="composite (σ)" series={[
            { name: 'Leading', color: 'var(--series-4)', points: comp.Leading || [] },
            { name: 'Coincident', color: 'rgb(var(--ink))', points: comp.Coincident || [] },
            { name: 'Lagging', color: 'var(--series-1)', dashed: true, points: comp.Lagging || [] }]} /></div>
        </Panel>
      </div>

      <Panel title="Indicator dashboard — CFA classification: leading, coincident, lagging" footer={d.method}>
        <div className="overflow-x-auto">
          <table className="qt text-xs">
            <thead><tr><th>Indicator</th><th>Type</th><th>Latest</th><th>6 months ago</th><th>Trend</th><th>z-score</th><th>Points to</th><th>Reading</th><th>Date</th></tr></thead>
            <tbody>{d.indicators.map((r: any) => r.error ? (
              <tr key={r.id} className="!cursor-default"><td>{r.name}</td><td>{r.family}</td><td colSpan={7} className="text-2xs text-down">{r.error}</td></tr>
            ) : (
              <tr key={r.id} className="!cursor-default">
                <td className="font-medium" title={`FRED ${r.fred}`}>{r.name}</td><td className="text-mute">{r.family}</td>
                <td className="num font-medium">{fmtSigned(r.last, 2)}</td><td className="num">{fmtSigned(r.prev_6m, 2)}</td>
                <td className={r.trend === 'improving' ? 'text-up' : r.trend === 'deteriorating' ? 'text-down' : 'text-faint'}>{r.trend || '—'}</td>
                <td className="num" style={heat(r.z, 2)}>{fmtSigned(r.z, 2)}</td>
                <td style={{ color: PHASE_COLOR[r.points_to] }} className={r.points_to === '—' ? 'text-faint' : 'font-medium'}>{r.points_to}</td>
                <td className="text-2xs text-mute">{r.reading}</td><td className="text-2xs text-faint">{fmtDate(r.date, 'month')}</td>
              </tr>
            ))}</tbody>
          </table>
        </div>
      </Panel>

      <Panel title="Indicators — charts" right={<Seg value={fam} options={FAM} onChange={setFam} />} footer="Transformed series since 2000 (as used in the composites). Grey zones: NBER recessions.">
        <div className="grid grid-cols-1 gap-3 p-3 md:grid-cols-2 2xl:grid-cols-3">
          {Object.entries(d.small).filter(([, v]: any) => v.family === fam).map(([k, v]: any) => (
            <div key={k}>
              <div className="mb-0.5 text-2xs font-semibold uppercase tracking-wider text-mute">{v.name}</div>
              <TSChart height={160} digits={2} regions={rec} hlines={[{ y: 0 }]} legend={false} series={[{ name: v.name, color: 'var(--series-4)', width: 1.3, points: v.points }]} />
            </div>
          ))}
        </div>
      </Panel>

      <Panel title="Average annualised return of each asset class by cycle phase (since 2003)"
        footer="Mean of monthly total returns (ETFs, dividends reinvested) of the months classified in each phase × 12. The phase used is the one known the previous month (publication lag). Highlighted column: current phase. Source: Yahoo Finance (LIVE), FRED for cash.">
        <div className="overflow-x-auto px-3 pb-3">
          <table className="w-full border-separate border-spacing-1 text-center text-xs">
            <thead><tr><th className="text-left text-2xs text-faint">Asset</th>{d.phases.map((p: string) => <th key={p} className={`text-2xs font-semibold ${cur?.phase === p ? 'text-warn' : 'text-mute'}`}>{p}</th>)}</tr></thead>
            <tbody>{d.by_phase.map((r: any) => (
              <tr key={r.symbol}><td className="text-left text-2xs font-medium">{r.name}</td>
                {d.phases.map((p: string) => <td key={p} className={`num rounded py-1.5 ${cur?.phase === p ? 'ring-1 ring-warn' : ''}`} style={heat(r.cells[p]?.ann, 20)} title={`${r.cells[p]?.n} months`}>{r.cells[p]?.ann == null ? '—' : fmtSigned(r.cells[p].ann, 0) + '%'}</td>)}
              </tr>
            ))}</tbody>
          </table>
          <button onClick={() => setOpen((x) => !x)} className="mt-2 text-2xs text-accent hover:underline">{open ? '▾' : '▸'} Full playbook: what to hold in each phase of the cycle</button>
          {open && <div className="mt-2 grid grid-cols-1 gap-2 md:grid-cols-2">{Object.entries(d.playbook).map(([k, v]: any) => (
            <div key={k} className="rounded-lg border border-line p-2 text-2xs"><b style={{ color: PHASE_COLOR[k] }}>{k}</b> — {v.desc}<br /><span className="text-up">Favour:</span> {v.favour}<br /><span className="text-down">Avoid:</span> {v.avoid}</div>))}</div>}
        </div>
      </Panel>

      <Panel title="Growth & inflation — which assets win in each regime?" right={<Seg value={metric} options={METRIC} onChange={(v) => setMetric(v as any)} />}
        footer="Each month since 2000 is classified by two questions: is US real GDP growth (y/y) accelerating? Is CPI inflation (y/y) rising vs 3 months earlier? Both use the data known at the time. We then measure what each asset returned in the months of each regime. Equity indices in price terms (ex-dividends); UST 10Y return reconstructed from the FRED yield (carry − 8.5 × Δyield).">
        <div className="grid grid-cols-1 gap-2 p-3 md:grid-cols-2">
          {d.regimes.map((g: any) => (
            <div key={g.name} className={`rounded-lg border p-2.5 text-xs ${g.current ? 'border-warn' : 'border-line'}`}>
              <div className="text-2xs uppercase tracking-wider text-faint">{g.axes}</div>
              <div className="font-semibold">{g.name}{g.current && <span className="ml-2 text-warn">· TODAY</span>}</div>
              <div className="text-mute">{g.desc}</div>
              <div className="mt-1 text-2xs"><b className="text-up">Usual winners:</b> {g.expected}</div>
              <div className="text-2xs text-faint">{g.examples} · {g.months} months since 2000 ({fmtNum(g.share, 0)}% of the time)</div>
            </div>
          ))}
        </div>
        <div className="grid grid-cols-12 gap-3 px-3 pb-3">
          <div className="col-span-12 overflow-x-auto xl:col-span-7">
            <table className="w-full border-separate border-spacing-1 text-center text-xs">
              <thead><tr><th />{d.regimes.map((g: any) => <th key={g.name} className={`text-2xs ${g.current ? 'text-warn' : 'text-mute'}`}>{g.name}</th>)}</tr></thead>
              <tbody>{d.regime_rows.filter((r: any) => r.cells).map((r: any) => (
                <tr key={r.symbol}><td className="text-right text-2xs font-medium">{r.name}</td>
                  {d.regimes.map((g: any) => { const c = r.cells[g.name] || {}; const v = c[metric]; const sc = metric === 'ann' ? 20 : metric === 'sharpe' ? 1.5 : 30
                    return <td key={g.name} className={`num rounded py-1 ${g.current ? 'ring-1 ring-warn' : ''}`} style={heat(metric === 'pos' && v != null ? v - 50 : v, sc)} title={`${c.n} months`}>
                      {v == null ? '—' : metric === 'ann' ? fmtSigned(v, 0) + '%' : metric === 'sharpe' ? fmtNum(v, 2) : fmtNum(v, 0) + '%'}</td> })}
                </tr>
              ))}</tbody>
            </table>
            {d.regime_rows[0]?.error && <Warning kind="error">{d.regime_rows[0].error}</Warning>}
          </div>
          <div className="col-span-12 space-y-2 xl:col-span-5">
            <div className="text-2xs font-semibold uppercase tracking-wider text-warn">What we expect vs what the numbers say</div>
            {d.regimes.map((g: any) => (
              <div key={g.name} className="border-l-2 border-warn pl-2 text-2xs leading-relaxed">
                <div className="flex justify-between"><b>{g.name.toUpperCase()}</b><span className="text-faint">{g.months} months</span></div>
                <div><span className="text-warn">EXPECTED</span> {g.expected}</div>
                <div><span className="text-up">BEST IN PRACTICE</span> {g.best.map((b: any) => `${b[0]} ${fmtSigned(b[1], 0)}%`).join(', ')}</div>
                <div><span className="text-down">WORST IN PRACTICE</span> {g.worst.map((b: any) => `${b[0]} ${fmtSigned(b[1], 0)}%`).join(', ')}</div>
              </div>
            ))}
          </div>
        </div>
      </Panel>
    </div>
  )
}
