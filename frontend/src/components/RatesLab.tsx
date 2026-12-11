import { useMemo, useState } from 'react'
import { usePoll } from '../hooks/usePoll'
import { FLAG, fmtDate, fmtNum, fmtSigned } from '../lib/format'
import { CurveChart } from './Charts'
import { Bp, Panel, Seg, Skeleton, Spark, Warning } from './ui'
import { BarChart, KPI, SER, TSChart, since } from './Viz'

const CC_COLOR: Record<string, string> = { US: 'var(--series-4)', DE: 'var(--series-1)', FR: 'var(--series-7)', GB: 'var(--series-3)', JP: 'var(--series-5)', IT: 'var(--series-2)', ES: 'var(--series-8)', EA: 'var(--series-6)' }
const CC_NAME: Record<string, string> = { US: 'United States', DE: 'Germany', FR: 'France', GB: 'United Kingdom', JP: 'Japan', IT: 'Italy', ES: 'Spain', EA: 'Euro area AAA' }
const SLOPE_R = [{ v: '2', l: '2Y' }, { v: '5', l: '5Y' }, { v: '10', l: '10Y' }, { v: '0', l: 'Since 1997' }]
const SPR_R = [{ v: '0.25', l: '3M' }, { v: '0.5', l: '6M' }, { v: '1', l: '1Y' }, { v: '2', l: '2Y' }, { v: '3', l: '3Y' }]

export function RatesLabSection() {
  const g = usePoll<any>('/rates/global', 3600000)
  const us = usePoll<any>('/rates/us-detail', 3600000)
  const ft = usePoll<any>('/rates/fred-table', 3600000)
  const curves = usePoll<any>('/rates/curves', 900000)
  const [slopeR, setSlopeR] = useState('10')
  const [cmp, setCmp] = useState<'1w' | '1m' | '1y'>('1m')
  const [sprR, setSprR] = useState('1')
  const [ctry, setCtry] = useState<string[]>(['US', 'DE', 'GB', 'JP', 'EA'])
  const G = g.data?.data
  const U = us.data?.data
  const F = ft.data?.data
  const rec = (G?.recessions || []).map((r: any) => ({ start: r.start, end: r.end }))
  const ea = curves.data?.EA_AAA?.data?.snapshots
  const usSnap = curves.data?.US?.data?.snapshots

  const eaCards = useMemo(() => {
    const s = curves.data?.EA_AAA?.data?.snapshots
    if (!s?.current) return []
    return [0.25, 2, 5, 10, 30].map((t) => {
      const c = s.current.points.find((p: any) => p.tenor === t)
      const p = s.prev_day?.points.find((x: any) => x.tenor === t)
      return c ? { t, y: c.yield, d: p ? (c.yield - p.yield) * 100 : null } : null
    }).filter(Boolean) as { t: number; y: number; d: number | null }[]
  }, [curves.data])

  return (
    <div className="space-y-3">
      {/* -------- sovereign 10Y monitor */}
      <Panel title="Sovereign yields — United States, Germany, France, United Kingdom, Japan, China · 10Y"
        footer={G ? <span>Sources: {Object.entries(G.sources || {}).map(([c, s]) => `${CC_NAME[c] || c}: ${s}`).join(' · ')}. Colours: a rise in yields (falling bond prices) is shown in red.</span> : 'Loading…'}>
        {G ? (
          <div className="grid grid-cols-2 gap-2 p-3 sm:grid-cols-3 lg:grid-cols-5 2xl:grid-cols-10">
            {G.cards.filter((c: any) => ['US', 'DE', 'FR', 'GB', 'JP'].includes(c.cc)).map((c: any) => (
              <KPI key={c.cc} label={`${FLAG[c.cc] || ''} ${c.name} 10Y`} value={`${fmtNum(c.yield, 3)}%`}
                sub={<span className={c.chg > 0 ? 'text-down' : c.chg < 0 ? 'text-up' : ''}>{fmtSigned(c.chg, 1)} bp {c.chg_label} · {c.frequency === 'Monthly' ? fmtDate(c.date, 'month') : fmtDate(c.date)}</span>} />
            ))}
            <KPI label={`${FLAG.CN || ''} China 10Y`} value="—" sub={<span className="text-faint" title={G.unavailable?.CN}>no free official source</span>} />
            {['FR', 'GB', 'US', 'JP'].map((k) => G.spreads[k] && (
              <KPI key={k} label={G.spreads[k].name + ' 10Y'} value={`${fmtSigned(G.spreads[k].bp, 0)} bp`}
                sub={<span className="text-mute">{G.spreads[k].frequency.toLowerCase()} · 1M {fmtSigned(G.spreads[k].chg_1m, 0)} bp</span>} />
            ))}
          </div>
        ) : g.data?.error ? <div className="p-3"><Warning kind="error">{g.data.error}</Warning></div> : <Skeleton rows={3} />}
      </Panel>

      {G && (
        <div className="grid grid-cols-12 gap-3">
          <Panel className="col-span-12 xl:col-span-6" title="Sovereign curves today"
            right={<div className="flex flex-wrap gap-1">{G.curves.map((c: any) => (
              <button key={c.cc} onClick={() => setCtry((x) => x.includes(c.cc) ? x.filter((y) => y !== c.cc) : [...x, c.cc])}
                className={`inline-flex items-center gap-1 rounded-md border px-1.5 py-0.5 text-2xs ${ctry.includes(c.cc) ? 'border-accent/50 text-ink' : 'border-line text-faint'}`}>
                <span className="h-0.5 w-3 rounded" style={{ background: CC_COLOR[c.cc] }} />{c.cc}</button>))}</div>}
            footer="US: FRED CMT (3M–30Y) · Germany: Bundesbank (1Y–30Y) · UK: BoE par yields (5/10/20Y only) · Japan: MOF (1Y–40Y) · Euro area AAA: ECB. France/Italy: no free official daily curve.">
            <div className="px-3 pb-3">
              <CurveChart height={280} curves={G.curves.filter((c: any) => ctry.includes(c.cc)).map((c: any) => ({ name: c.name, color: CC_COLOR[c.cc], date: c.date, points: c.points }))} />
            </div>
          </Panel>
          <Panel className="col-span-12 xl:col-span-6" title="10-year yields — history (%)"
            footer="Daily for US, Germany, UK and Japan; monthly averages for France, Italy and Spain (ECB). Grey zones: US recessions (NBER).">
            <div className="px-3 pb-3">
              <TSChart height={290} unit="%" digits={2} regions={rec} yLabel="yield (%)"
                series={Object.keys(G.history).map((c) => ({ name: CC_NAME[c], color: CC_COLOR[c], width: 1.5, points: since(G.history[c], 3) }))} />
            </div>
          </Panel>
          <Panel className="col-span-12 xl:col-span-6" title="10Y spreads vs the Bund (bp)" footer="Positive = yields above Germany. OAT/BTP/Bonos spreads monthly (ECB); others daily.">
            <div className="px-3 pb-3">
              <TSChart height={260} unit=" bp" digits={0} hlines={[{ y: 0 }]} yLabel="bp"
                series={Object.entries(G.spreads).map(([c, s]: any) => ({ name: s.name, color: CC_COLOR[c], width: 1.5, points: since(s.series, 3) }))} />
            </div>
          </Panel>
          <Panel className="col-span-12 xl:col-span-6" title="2s10s slope — US, Germany, Japan · below 0 = inverted curve = recession risk"
            right={<Seg value={slopeR} options={SLOPE_R} onChange={setSlopeR} />}
            footer={<span>Slope = 10Y − 2Y yield. Red zone: inverted curve; grey zones: NBER recessions. {G.unavailable?.['FR 2s10s']} Sources: US FRED T10Y2Y · Germany Bundesbank · Japan MOF.</span>}>
            <div className="grid grid-cols-3 gap-2 px-3">
              {['US', 'DE', 'JP'].map((c) => G.slopes[c] && (
                <KPI key={c} label={`${CC_NAME[c]} 2s10s`} value={`${fmtSigned(G.slopes[c].bp, 0)} bp`}
                  tone={G.slopes[c].state === 'INVERTED' ? 'down' : G.slopes[c].state === 'FLAT' ? 'warn' : 'up'}
                  sub={<span>{G.slopes[c].state} · {fmtSigned(G.slopes[c].chg_3m, 0)} bp 3M</span>} />
              ))}
            </div>
            <div className="px-3 pb-2 pt-2">
              <TSChart height={240} unit=" bp" digits={0} regions={rec} hzones={[{ from: -1e4, to: 0, color: 'rgb(var(--down) / .10)' }]} hlines={[{ y: 0, color: 'rgb(var(--down))' }]} yLabel="10Y − 2Y (bp)"
                series={['US', 'DE', 'JP'].filter((c) => G.slopes[c]).map((c) => ({ name: CC_NAME[c], color: CC_COLOR[c], width: 1.5, points: since(G.slopes[c].series, Number(slopeR) || null) }))} />
            </div>
            <div className="grid grid-cols-1 gap-2 px-3 pb-3 md:grid-cols-3">
              {['US', 'DE', 'JP'].map((c) => G.slopes[c] && (
                <div key={c} className="rounded-lg border border-line bg-panel2/40 p-2 text-2xs leading-relaxed">
                  <b style={{ color: CC_COLOR[c] }}>{CC_NAME[c]}</b> · <b>{G.slopes[c].state}</b> ({fmtSigned(G.slopes[c].bp, 0)} bp) — {G.slopes[c].reading}
                  {' '}Last inversion: {G.slopes[c].last_inversion ? fmtDate(G.slopes[c].last_inversion, 'month') : 'none in the sample'}.
                </div>
              ))}
            </div>
          </Panel>
        </div>
      )}

      {/* -------- US curve detail */}
      {U ? (
        <div className="grid grid-cols-12 gap-3">
          <div className="col-span-12 grid grid-cols-2 gap-2 sm:grid-cols-4 xl:grid-cols-8">
            {U.cards.map((c: any) => (
              <KPI key={c.label} label={c.label} value={c.unit === '%' ? `${fmtNum(c.value, 3)}%` : `${fmtSigned(c.value, 0)} bp`}
                sub={<span className={(c.chg || 0) > 0 ? 'text-down' : (c.chg || 0) < 0 ? 'text-up' : ''}>{fmtSigned(c.chg, 1)} bp {c.chg_label}</span>} />
            ))}
          </div>
          <Panel className="col-span-12 xl:col-span-6" title="US Treasury curve (CMT) — today vs 1 week, 1 month, 1 year" footer={`${U.source} · last point ${fmtDate(U.as_of)}.`}>
            <div className="px-3 pb-3">
              <CurveChart height={270} curves={[
                { name: 'Today', color: 'var(--series-4)', width: 2.6, points: U.snapshots.today, date: U.snapshots.today?.[0]?.date },
                { name: '−1 week', color: 'var(--series-1)', dashed: true, points: U.snapshots['1w'], date: U.snapshots['1w']?.[0]?.date },
                { name: '−1 month', color: 'var(--series-7)', dashed: true, points: U.snapshots['1m'], date: U.snapshots['1m']?.[0]?.date },
                { name: '−1 year', color: 'rgb(var(--faint))', dashed: true, points: U.snapshots['1y'], date: U.snapshots['1y']?.[0]?.date },
              ]} />
            </div>
          </Panel>
          <Panel className="col-span-12 xl:col-span-6" title="Curve deformation (bp)" right={<Seg value={cmp} options={[{ v: '1w', l: '−1 week' }, { v: '1m', l: '−1 month' }, { v: '1y', l: '−1 year' }]} onChange={(v) => setCmp(v as any)} />}
            footer={<span>Reading: <b className="text-warn">{U.deformation[cmp].reading}</b> (2Y {fmtSigned(U.deformation[cmp].d2, 0)} bp, 10Y {fmtSigned(U.deformation[cmp].d10, 0)} bp). Red = yields up (bond prices down). Bear = yields up, bull = yields down; flattening = short end moves more (in the direction of the move).</span>}>
            <div className="px-3 pb-3">
              <BarChart height={250} unit=" bp" digits={0} categories={U.deformation[cmp].bars.map((b: any) => b.label)}
                series={[{ name: 'Change', values: U.deformation[cmp].bars.map((b: any) => b.bp), color: undefined }]} signColor invert yLabel="change (bp)" />
            </div>
          </Panel>
          <Panel className="col-span-12 xl:col-span-6" title="US curve spreads (bp)" right={<Seg value={sprR} options={SPR_R} onChange={setSprR} />} footer="2s10s = 10Y − 2Y · 3m10y = 10Y − 3M · 5s30s = 30Y − 5Y. FRED constant-maturity yields.">
            <div className="px-3 pb-3">
              <TSChart height={250} unit=" bp" digits={0} hlines={[{ y: 0 }]} yLabel="bp"
                series={Object.entries(U.spreads).map(([k, v]: any, i) => ({ name: k, color: SER(i + 3), width: 1.5, points: since(v, Number(sprR)) }))} />
            </div>
          </Panel>
          <Panel className="col-span-12 xl:col-span-6" title="Euro area AAA curve (ECB, daily) vs US curve"
            footer="ECB AAA euro-area government curve (Svensson), close to the Bund curve · US Treasury par curve. Δ = change vs previous business day.">
            <div className="grid grid-cols-3 gap-2 px-3 sm:grid-cols-6">
              {eaCards.map((c) => <KPI key={c.t} label={`EUR AAA ${c.t < 1 ? '3M' : c.t + 'Y'}`} value={`${fmtNum(c.y, 3)}%`} sub={<span className={(c.d || 0) > 0 ? 'text-down' : 'text-up'}>{fmtSigned(c.d, 1)} bp 1D</span>} />)}
              {(() => {
                const e2 = eaCards.find((c) => c.t === 2), e10 = eaCards.find((c) => c.t === 10)
                const u10 = usSnap?.current?.points.find((p: any) => p.tenor === 10)
                return <>
                  {e2 && e10 && <KPI label="EUR 2s10s" value={`${fmtSigned((e10.y - e2.y) * 100, 0)} bp`} />}
                  {u10 && e10 && <KPI label="UST − EUR 10Y" value={`${fmtSigned((u10.yield - e10.y) * 100, 0)} bp`} sub="transatlantic gap" />}
                </>
              })()}
            </div>
            <div className="px-3 pb-3 pt-2">
              {ea?.current && usSnap?.current ? <CurveChart height={220} curves={[{ name: 'EUR AAA', color: 'var(--series-6)', points: ea.current.points, date: ea.current.date }, { name: 'US Treasuries', color: 'var(--series-4)', points: usSnap.current.points, date: usSnap.current.date }]} /> : <Skeleton rows={4} />}
            </div>
          </Panel>
        </div>
      ) : us.data?.error ? <Warning kind="error">{us.data.error}</Warning> : null}

      {/* -------- FRED table */}
      <Panel title="Policy rates, real yields, inflation expectations, credit spreads (FRED)"
        footer={F?.decomposition ? `US 10Y decomposition: real yield ${fmtNum(F.decomposition.real, 2)}% + breakeven inflation ${fmtNum(F.decomposition.breakeven, 2)}% ≈ ${fmtNum(F.decomposition.real + F.decomposition.breakeven, 2)}% vs nominal ${fmtNum(F.decomposition.nominal, 2)}% (${fmtDate(F.decomposition.date)}). Percentile = rank of the last value over 3 years.` : 'FRED, daily or monthly as stated.'}>
        {F ? (
          <div className="overflow-x-auto">
            <table className="qt text-xs">
              <thead><tr><th>Series</th><th>FRED code</th><th>Last</th><th>Δ 1W (bp)</th><th>Δ 1M (bp)</th><th>Δ 1Y (bp)</th><th>3-year percentile</th><th>1Y</th><th>Date</th></tr></thead>
              <tbody>{F.rows.map((r: any) => (
                <tr key={r.id} className="!cursor-default">
                  <td className="font-medium">{r.name}</td><td className="text-2xs text-faint">{r.id}</td>
                  {r.error ? <td colSpan={7} className="text-2xs text-down">{r.error}</td> : <>
                    <td className="num font-medium">{fmtNum(r.last, 3)}</td>
                    <td><Bp v={r.chg_1w} className="text-[11px]" /></td><td><Bp v={r.chg_1m} className="text-[11px]" /></td><td><Bp v={r.chg_1y} d={0} className="text-[11px]" /></td>
                    <td><div className="flex items-center gap-2"><div className="h-1.5 w-24 rounded-full bg-line"><div className="h-1.5 rounded-full bg-warn" style={{ width: `${r.pct_3y ?? 0}%` }} /></div><span className="num text-2xs">{fmtNum(r.pct_3y, 0)}%</span></div></td>
                    <td><Spark data={r.spark || []} width={70} height={20} /></td>
                    <td className="text-2xs text-faint">{fmtDate(r.date)}</td></>}
                </tr>
              ))}</tbody>
            </table>
          </div>
        ) : <Skeleton rows={8} />}
      </Panel>
    </div>
  )
}
