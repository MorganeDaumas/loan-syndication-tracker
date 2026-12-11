import { ExternalLink } from 'lucide-react'
import { useMemo, useState } from 'react'
import { usePoll } from '../hooks/usePoll'
import { FLAG, ago, fmtTime } from '../lib/format'
import { PageHeader, Panel, Seg, Skeleton, Warning } from '../components/ui'

const GROUPS = ['Bloomberg', 'Financial Times', 'Finews', 'Reuters', 'CNBC', 'MarketWatch', 'Investing.com', 'Official']
const TAGS: [string, string][] = [
  ['all', 'All topics'], ['markets', 'Markets'], ['central_banks', 'Central banks'], ['inflation', 'Inflation'], ['macro', 'Macro'],
  ['geopolitics', 'Geopolitics'], ['equities', 'Equities'], ['fixed_income', 'Fixed income'], ['fx', 'FX'], ['commodities', 'Commodities'],
  ['crypto', 'Crypto'], ['banking', 'Banking'], ['wealth_management', 'Private banking & wealth'], ['asset_management', 'Asset management'],
  ['regulation', 'Regulation'], ['ma', 'M&A'], ['private_equity', 'Private equity'],
]
const TAG_LABEL = Object.fromEntries(TAGS)
const ASSET: [string, string][] = [['all', 'All asset classes'], ['equities', 'Equities'], ['fixed_income', 'Fixed income'], ['fx', 'FX'], ['commodities', 'Commodities'], ['crypto', 'Crypto'], ['central_banks', 'Rates / central banks']]
const COUNTRIES = ['US', 'EU', 'FR', 'DE', 'GB', 'IT', 'ES', 'CH', 'JP', 'CN']
const REGIONS = ['Americas', 'Europe', 'Asia-Pacific', 'Middle East & Africa']
const DATES: { v: string; l: string; h: number }[] = [{ v: '6h', l: '6h', h: 6 }, { v: '24h', l: '24h', h: 24 }, { v: '3d', l: '3 days', h: 72 }, { v: 'all', l: 'All', h: 1e6 }]

export default function News() {
  const { data, error, loading, updatedAt, refresh } = usePoll<any>('/news', 120000)
  const [groups, setGroups] = useState<Set<string>>(new Set())
  const [tag, setTag] = useState('all')
  const [asset, setAsset] = useState('all')
  const [country, setCountry] = useState('all')
  const [region, setRegion] = useState('all')
  const [when, setWhen] = useState('24h')
  const [imp, setImp] = useState<'all' | 'medium' | 'high'>('all')
  const [q, setQ] = useState('')
  const [grouped, setGrouped] = useState(true)
  const items: any[] = data?.data?.items || []
  const counts = useMemo(() => {
    const m: Record<string, number> = {}
    for (const i of items) m[i.group] = (m[i.group] || 0) + 1
    return m
  }, [items])
  const now = Date.now() / 1000
  const horizon = DATES.find((d) => d.v === when)!.h * 3600
  const filtered = items.filter((i) =>
    (!groups.size || groups.has(i.group)) && (tag === 'all' || i.tags.includes(tag)) && (asset === 'all' || i.tags.includes(asset))
    && (country === 'all' || i.countries.includes(country)) && (region === 'all' || (i.regions || []).includes(region))
    && (!i.ts || now - i.ts <= horizon)
    && (imp === 'all' || (imp === 'high' ? i.importance === 'high' : i.importance !== 'low'))
    && (!q || i.title.toLowerCase().includes(q.toLowerCase()) || (i.summary || '').toLowerCase().includes(q.toLowerCase())))
  const toggle = (g: string) => setGroups((s) => { const n = new Set(s); n.has(g) ? n.delete(g) : n.add(g); return n })
  if (loading && !data) return <Skeleton rows={16} />
  if (error && !data) return <Warning kind="error">{error}</Warning>
  const feeds = data?.data?.feeds || {}
  const failed = Object.entries(feeds).filter(([, v]: any) => !v.ok)
  const btn = (on: boolean) => `rounded-md border px-2.5 py-1 text-[11px] font-semibold tracking-wide ${on ? 'border-accent bg-accent/15 text-accent' : 'border-line text-mute hover:text-ink'}`
  return (
    <div className="space-y-3">
      <PageHeader title="Market news" subtitle="Bloomberg, Financial Times, Finews, Reuters, CNBC, MarketWatch, Investing.com and official institutions · English-language headlines only · links open the original article (no paywall bypass)"
        right={<button className="btn" onClick={refresh}>Refresh · {fmtTime(updatedAt, { seconds: true })}</button>} />
      <Panel title="Sources">
        <div className="flex flex-wrap gap-1.5 px-3.5 pb-3">
          <button className={btn(!groups.size)} onClick={() => setGroups(new Set())}>ALL SOURCES <span className="text-faint">{items.length}</span></button>
          {GROUPS.map((g) => <button key={g} className={btn(groups.has(g))} onClick={() => toggle(g)}>{g.toUpperCase()} <span className="text-faint">{counts[g] || 0}</span></button>)}
        </div>
        <div className="px-3.5 pb-3 text-2xs text-faint">Click several sources to combine them (e.g. Bloomberg + Financial Times). Finews = Swiss financial centre: banks, private banking, wealth & asset management, SNB, FINMA.</div>
      </Panel>
      <Panel title="Filters">
        <div className="space-y-2 px-3.5 pb-3">
          <div className="flex flex-wrap gap-1">
            {TAGS.map(([k, l]) => <button key={k} onClick={() => setTag(k)} className={`rounded-md border px-2 py-0.5 text-2xs ${tag === k ? 'border-accent bg-accent/10 text-accent' : 'border-line text-mute hover:text-ink'}`}>{l}</button>)}
          </div>
          <div className="flex flex-wrap items-center gap-2">
            <input className="input !w-56" placeholder="Search headlines & summaries…" value={q} onChange={(e) => setQ(e.target.value)} />
            <select className="input !w-auto" value={asset} onChange={(e) => setAsset(e.target.value)}>{ASSET.map(([k, l]) => <option key={k} value={k}>{l}</option>)}</select>
            <select className="input !w-auto" value={country} onChange={(e) => setCountry(e.target.value)}>
              <option value="all">All countries</option>
              {COUNTRIES.map((c) => <option key={c} value={c}>{FLAG[c]} {c}</option>)}
            </select>
            <select className="input !w-auto" value={region} onChange={(e) => setRegion(e.target.value)}>
              <option value="all">All regions</option>
              {REGIONS.map((r) => <option key={r} value={r}>{r}</option>)}
            </select>
            <Seg value={when} options={DATES.map((d) => ({ v: d.v, l: d.l }))} onChange={setWhen} />
            <Seg value={imp} options={[{ v: 'all', l: 'All' }, { v: 'medium', l: 'Medium+' }, { v: 'high', l: 'High' }]} onChange={setImp} />
            <label className="flex items-center gap-1 text-2xs text-mute"><input type="checkbox" checked={grouped} onChange={(e) => setGrouped(e.target.checked)} /> Group same story</label>
            <span className="text-2xs text-faint">{filtered.length} stories</span>
          </div>
          {failed.length > 0 && <div className="text-2xs text-faint">Unavailable feeds right now: {failed.map(([k]) => k).join(', ')}</div>}
        </div>
      </Panel>
      <Panel>
        <div className="divide-y divide-line/60">
          {filtered.slice(0, 300).flatMap((n) => [n, ...(!grouped ? (n.also || []).map((a: any) => ({ ...n, ...a, id: n.id + a.link, also: [], summary: '' })) : [])]).map((n: any) => (
            <div key={n.id} className="flex gap-3 px-4 py-2.5 hover:bg-panel2">
              <div className="w-14 shrink-0 text-right">
                <div className="num text-xs text-mute">{n.ts ? new Date(n.ts * 1000).toLocaleTimeString('en-GB', { hour: '2-digit', minute: '2-digit' }) : '—'}</div>
                <div className="text-[9.5px] text-faint">{n.ts ? new Date(n.ts * 1000).toLocaleDateString('en-GB', { day: '2-digit', month: 'short' }) : ''}</div>
                <div className="text-[9.5px] text-faint">{ago(n.ts)}</div>
              </div>
              <div className="min-w-0 flex-1">
                <a href={n.link} target="_blank" rel="noreferrer" className="group flex items-start gap-2">
                  {n.importance === 'high' && <span className="mt-0.5 shrink-0 rounded bg-down/15 px-1 text-[9px] font-semibold text-down">HIGH</span>}
                  {n.importance === 'medium' && <span className="mt-0.5 shrink-0 rounded bg-warn/15 px-1 text-[9px] font-semibold text-warn">MED</span>}
                  <span className="text-[13px] font-medium leading-snug group-hover:text-accent">{n.title}</span>
                  <ExternalLink size={11} className="mt-1 shrink-0 text-faint opacity-0 group-hover:opacity-100" />
                </a>
                {n.summary && <div className="mt-0.5 line-clamp-2 text-xs text-mute">{n.summary}</div>}
                <div className="mt-1 flex flex-wrap items-center gap-1.5 text-2xs">
                  <span className="font-medium text-ink/80">{n.source}</span>
                  {n.via && <span className="text-faint">via {n.via}</span>}
                  {(n.tags || []).slice(0, 3).map((t: string) => <span key={t} className="rounded bg-panel2 px-1.5 py-px text-faint">{TAG_LABEL[t] || t}</span>)}
                  {(n.countries || []).slice(0, 3).map((c: string) => <span key={c} title={c}>{FLAG[c] || c}</span>)}
                  {n.impact && <span className="text-faint">· Impact: {n.impact}</span>}
                </div>
                {grouped && n.also?.length > 0 && (
                  <div className="mt-1 text-2xs text-faint">Same story also covered by: {n.also.map((a: any, i: number) => (
                    <a key={i} href={a.link} target="_blank" rel="noreferrer" className="mr-2 text-mute hover:text-accent" title={a.title}>{a.source}</a>
                  ))}</div>
                )}
              </div>
            </div>
          ))}
          {!filtered.length && <div className="p-8 text-center text-faint">No headlines match.</div>}
        </div>
      </Panel>
      <div className="text-2xs text-faint">Asset class, country, region, importance and potential impact are inferred automatically from headline keywords and source (calculated). Bloomberg, FT, CNBC, MarketWatch, Investing.com, FINMA and the central banks are read from their own public RSS feeds. Reuters and Finews (English edition, finews.com) do not publish an open feed, so their headlines come from Google News public search feeds (marked “via Google News”), linking to the original articles. Only English-language headlines are kept; Boursorama is not included because it publishes in French only. No paywalled content is reproduced. Stories with near-identical headlines from different sources within 36 hours are grouped.</div>
    </div>
  )
}
