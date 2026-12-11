import { PageHeader, Panel, Skeleton, Warning } from '../components/ui'
import { usePoll } from '../hooks/usePoll'
import { ago, fmtTime } from '../lib/format'

const STATUS_CLS: Record<string, string> = { ok: 'bg-up/15 text-up', degraded: 'bg-warn/15 text-warn', down: 'bg-down/15 text-down', idle: 'bg-flat/15 text-flat' }

const CATALOG: { area: string; provider: string; freshness: string; refresh: string; access: string }[] = [
  { area: 'Equities, indices, ETFs, futures, FX, crypto prices', provider: 'Yahoo Finance (unofficial JSON + websocket streamer)', freshness: 'Real-time for FX, crypto and Nasdaq-reported US stocks; 10–20 min delayed for most exchanges/futures (shown per quote)', refresh: 'Live stream ticks (1 s) + full poll every 30 s (core) / 60 s (stocks)', access: 'Free, no key. Best-effort: Yahoo offers no supported API and may rate-limit.' },
  { area: 'US Treasury curve (1M–30Y)', provider: 'U.S. Treasury – Daily Par Yield Curve Rates', freshness: 'End of day (~18:00 ET)', refresh: 'Hourly', access: 'Free, official' },
  { area: 'German Bund curve (1–30Y)', provider: 'Deutsche Bundesbank statistics API', freshness: 'End of day (published ~12:00 CET)', refresh: 'Hourly', access: 'Free, official' },
  { area: 'UK gilts (5/10/20Y), Bank Rate, SONIA', provider: 'Bank of England IADB', freshness: 'End of day (next business day)', refresh: 'Hourly', access: 'Free, official (non-commercial use)' },
  { area: 'Euro-area AAA / all-issuer curves, ECB rates, €STR, 10Y by country', provider: 'ECB Data Portal (YC, FM, EST, IRS)', freshness: 'Daily (next day) / monthly for country 10Y', refresh: '1–6 h', access: 'Free, official' },
  { area: 'US macro, credit spreads, Fed funds, international MEI', provider: 'FRED (St. Louis Fed)', freshness: 'Release-based', refresh: '1–6 h', access: 'Free. Optional API key unlocks release calendar & first-release revisions' },
  { area: 'Real-time data vintages', provider: 'ALFRED (St. Louis Fed)', freshness: 'Historical vintages', refresh: 'On demand (cached 7 days)', access: 'Free, works without key (as-of view)' },
  { area: 'Euro-area GDP, HICP, unemployment, EC surveys', provider: 'Eurostat API', freshness: 'Release-based (incl. HICP flash)', refresh: '6 h', access: 'Free, official' },
  { area: 'UK GDP, CPI, core CPI, unemployment', provider: 'Office for National Statistics', freshness: 'Release-based', refresh: '6 h', access: 'Free, official' },
  { area: 'China, Japan, Switzerland GDP / activity / labour; BoJ call rate', provider: 'OECD Data Explorer API (SDMX)', freshness: 'Release-based (1–2 month lag)', refresh: '6 h', access: 'Free, official' },
  { area: 'Swiss policy rate, CPI', provider: 'Swiss National Bank data portal', freshness: 'Release-based', refresh: '3–6 h', access: 'Free, official' },
  { area: 'Put/call ratios, VIX history', provider: 'Cboe public statistics', freshness: 'End of day', refresh: '3 h', access: 'Free (website terms)' },
  { area: 'VSTOXX', provider: 'STOXX index history files', freshness: 'End of day', refresh: '6 h', access: 'Free' },
  { area: 'Crypto market cap, volume, dominance', provider: 'CoinGecko API', freshness: '~1–5 min', refresh: '4–5 min', access: 'Free keyless (~5 req/min) · free Demo key = 100 req/min' },
  { area: 'Economic calendar (consensus, previous)', provider: 'Forex Factory weekly JSON feed', freshness: 'Current week', refresh: '15 min', access: 'Free public feed (personal use)' },
  { area: 'Central-bank meeting dates', provider: 'Official calendars (Fed, ECB, BoE, SNB, BoJ, PBoC LPR schedule)', freshness: 'Curated, verified 1 Dec 2026', refresh: 'Static (update yearly)', access: 'Official' },
  { area: 'News', provider: 'RSS: CNBC, MarketWatch, FT, Bloomberg, Investing.com, Fed, ECB, BoE, BoJ, SNB, FRED Blog', freshness: 'Minutes', refresh: '2–4 min', access: 'Public feeds; headlines + links only' },
]

const PAID = [
  { what: 'Daily / intraday French, Italian, Spanish sovereign curves (OAT, BTP, Bonos) and UK 2Y/30Y', options: 'LSEG Workspace / Refinitiv, Bloomberg, EOD Historical Data ("GBOND"), Trading Economics API', why: 'No free official daily API publishes these curves; the terminal shows ECB monthly 10Y averages instead.' },
  { what: 'ISM Manufacturing / Services PMIs; S&P Global & HCOB PMIs; Conference Board confidence', options: 'ISM Report On Business subscription, S&P Global PMI data licence, Conference Board', why: 'Proprietary — free official proxies are shown (regional Fed surveys, EC sentiment, UMich).' },
  { what: 'Full economic calendar history with actuals and consensus ranges', options: 'Trading Economics API, Econoday, Bloomberg ECO', why: 'The free feed covers only the current week and does not always include actuals.' },
  { what: 'Exchange-grade real-time equities (Euronext, Xetra, LSE) and futures', options: 'Exchange data via a broker/vendor (e.g. Interactive Brokers market-data subscriptions, Polygon/Massive for US)', why: 'Exchanges license real-time data; Yahoo’s free feed is delayed 15–20 min for most non-US venues.' },
  { what: 'Implied-vol surfaces, skew by tenor, VIX futures curve', options: 'Cboe DataShop / LiveVol, ORATS, Bloomberg OVDV', why: 'Only index-level vol indicators are free.' },
  { what: 'Lithium, nickel, zinc daily prices (LME)', options: 'LME data licence, Fastmarkets, Benchmark Mineral Intelligence', why: 'Only monthly IMF averages are free.' },
]

export default function Sources() {
  const { data, error, loading } = usePoll<any>('/health', 10000)
  if (loading && !data) return <Skeleton rows={12} />
  if (error && !data) return <Warning kind="error">{error}</Warning>
  const st = data.store
  return (
    <div className="space-y-3">
      <PageHeader title="Data sources & connection status" subtitle="Every figure in the terminal is tagged with its provider, timestamp and real-time / delayed / end-of-day status. Nothing is simulated." />
      <div className="grid grid-cols-2 gap-2 md:grid-cols-4">
        <div className="panel px-3.5 py-2.5"><div className="text-2xs text-faint">Live stream</div><div className={`text-base font-semibold ${st.streaming.connected ? 'text-up' : 'text-warn'}`}>{st.streaming.connected ? 'Connected' : st.streaming.enabled ? 'Reconnecting' : 'Disabled'}</div><div className="text-2xs text-mute">{st.streaming.symbols} symbols · {st.streaming.messages} ticks · last {ago(st.streaming.last_message)}</div></div>
        <div className="panel px-3.5 py-2.5"><div className="text-2xs text-faint">Quotes in memory</div><div className="text-base font-semibold">{st.quotes_in_store}</div><div className="text-2xs text-mute">core refresh every {st.core_refresh_sec}s · stocks every {st.stock_refresh_sec}s</div></div>
        <div className="panel px-3.5 py-2.5"><div className="text-2xs text-faint">Last core refresh</div><div className="text-base font-semibold">{fmtTime(st.last_core_refresh, { seconds: true })}</div><div className="text-2xs text-mute">stocks {fmtTime(st.last_stock_refresh, { seconds: true })}</div></div>
        <div className="panel px-3.5 py-2.5"><div className="text-2xs text-faint">Optional API keys</div>
          {Object.entries(data.keys).map(([k, v]) => <div key={k} className="text-2xs"><span className={v ? 'text-up' : 'text-faint'}>{v ? '●' : '○'}</span> {k}</div>)}
        </div>
      </div>
      <Panel title="Provider health (live)">
        <table className="qt text-xs">
          <thead><tr><th>Provider</th><th>Status</th><th>OK calls</th><th>Errors</th><th>Last success</th><th className="!text-left">Last error</th></tr></thead>
          <tbody>
            {data.providers.sort((a: any, b: any) => a.label.localeCompare(b.label)).map((p: any) => (
              <tr key={p.name} className="!cursor-default">
                <td>{p.url ? <a href={p.url} target="_blank" rel="noreferrer" className="hover:text-accent">{p.label}</a> : p.label}</td>
                <td><span className={`rounded px-1.5 py-px text-[10px] font-semibold uppercase ${STATUS_CLS[p.status]}`}>{p.status}</span>{p.cooldown_until && <span className="ml-1 text-2xs text-warn">backing off</span>}</td>
                <td className="num">{p.ok_count}</td>
                <td className="num text-mute">{p.err_count}</td>
                <td className="text-2xs text-faint">{p.last_ok ? ago(p.last_ok) : '—'}</td>
                <td className="!text-left max-w-[420px] truncate text-2xs text-faint" title={p.last_error || ''}>{p.last_error ? `${p.last_error} (${ago(p.last_error_at)})` : '—'}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </Panel>
      <Panel title="Coverage, freshness and refresh frequency">
        <table className="qt text-xs">
          <thead><tr><th className="!text-left">Data</th><th className="!text-left">Provider</th><th className="!text-left">Freshness</th><th className="!text-left">Refresh</th><th className="!text-left">Access / terms</th></tr></thead>
          <tbody>
            {CATALOG.map((c) => <tr key={c.area} className="!cursor-default"><td className="!text-left !whitespace-normal font-medium">{c.area}</td><td className="!text-left !whitespace-normal text-mute">{c.provider}</td><td className="!text-left !whitespace-normal text-mute">{c.freshness}</td><td className="!text-left !whitespace-normal text-mute">{c.refresh}</td><td className="!text-left !whitespace-normal text-faint">{c.access}</td></tr>)}
          </tbody>
        </table>
      </Panel>
      <Panel title="What would require a paid data source">
        <table className="qt text-xs">
          <thead><tr><th className="!text-left">Data</th><th className="!text-left">Paid options</th><th className="!text-left">Why</th></tr></thead>
          <tbody>
            {PAID.map((p) => <tr key={p.what} className="!cursor-default"><td className="!text-left !whitespace-normal font-medium">{p.what}</td><td className="!text-left !whitespace-normal text-mute">{p.options}</td><td className="!text-left !whitespace-normal text-faint">{p.why}</td></tr>)}
          </tbody>
        </table>
      </Panel>
      <Warning kind="info">Excluded on purpose: Boursorama (its legal notice prohibits automated retrieval), Reuters (no public feeds since 2020), Investing.com quote pages and other paywalled content. Yahoo Finance is used under its personal-use terms; heavy automated use may be throttled.</Warning>
    </div>
  )
}
