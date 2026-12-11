import { useState } from 'react'
import { PriceChart } from '../components/PriceChart'
import { QuoteTable } from '../components/QuoteTable'
import { PageHeader, Panel, Pct, Skeleton, SourceLine, Spark, StaleNotice, Warning } from '../components/ui'
import { usePoll } from '../hooks/usePoll'
import { fmtBig, fmtNum } from '../lib/format'
import type { Quote } from '../lib/types'
import { useQuotes } from '../store/quotes'
import { useUI } from '../store/ui'

export default function Crypto() {
  const { data, error, loading, updatedAt } = usePoll<any>('/crypto', 60000)
  const quotes = useQuotes((s) => s.quotes)
  const openDrawer = useUI((s) => s.openDrawer)
  const [sel, setSel] = useState('BTC-USD')
  if (loading && !data) return <Skeleton rows={14} />
  if (error && !data) return <Warning kind="error">{error}</Warning>
  const g = data.global?.data
  const mk: any[] = data.markets?.data || []
  const dom = g?.market_cap_percentage || {}
  const domList = Object.entries(dom).sort((a: any, b: any) => b[1] - a[1]).slice(0, 6) as [string, number][]
  const other = Math.max(0, 100 - domList.reduce((a, [, v]) => a + v, 0))
  return (
    <div className="space-y-3">
      <PageHeader title="Cryptocurrencies" subtitle="24/7 markets · prices stream from Yahoo Finance; market cap, volume and dominance from CoinGecko" />
      <div className="grid grid-cols-2 gap-2 md:grid-cols-4">
        <div className="panel px-3.5 py-2.5"><div className="text-2xs text-faint">Total market cap</div><div className="num text-lg font-semibold">${fmtBig(g?.total_market_cap?.usd)}</div><Pct v={g?.market_cap_change_percentage_24h_usd} className="text-2xs" /></div>
        <div className="panel px-3.5 py-2.5"><div className="text-2xs text-faint">24h volume</div><div className="num text-lg font-semibold">${fmtBig(g?.total_volume?.usd)}</div></div>
        <div className="panel px-3.5 py-2.5"><div className="text-2xs text-faint">BTC dominance</div><div className="num text-lg font-semibold">{fmtNum(dom.btc, 1)}%</div></div>
        <div className="panel px-3.5 py-2.5"><div className="text-2xs text-faint">ETH dominance</div><div className="num text-lg font-semibold">{fmtNum(dom.eth, 1)}%</div></div>
      </div>
      <StaleNotice env={data.markets} />
      <div className="grid grid-cols-12 gap-3">
        <Panel className="col-span-12 xl:col-span-8" title="Chart" right={
          <select className="input !w-auto" value={sel} onChange={(e) => setSel(e.target.value)}>
            {data.yahoo.map((q: Quote) => <option key={q.symbol} value={q.symbol}>{q.name}</option>)}
          </select>}>
          <div className="px-3.5 pb-3"><PriceChart key={sel} symbol={sel} height={340} defaultRange="1mo" quoteRef={quotes[sel]} /></div>
        </Panel>
        <Panel className="col-span-12 xl:col-span-4" title="Market dominance" footer="CoinGecko /global — share of total crypto market capitalisation">
          <div className="space-y-2 px-3.5 pb-3">
            <div className="flex h-4 overflow-hidden rounded-full">
              {domList.map(([k, v], i) => <div key={k} style={{ width: `${v}%`, background: `var(--series-${i + 1})` }} title={`${k.toUpperCase()} ${v.toFixed(1)}%`} />)}
              <div style={{ width: `${other}%` }} className="bg-line" title={`Other ${other.toFixed(1)}%`} />
            </div>
            {domList.map(([k, v], i) => (
              <div key={k} className="flex items-center gap-2 text-xs">
                <span className="h-2.5 w-2.5 rounded-sm" style={{ background: `var(--series-${i + 1})` }} />
                <span className="flex-1 uppercase text-mute">{k}</span><span className="num">{v.toFixed(2)}%</span>
              </div>
            ))}
            <div className="flex items-center gap-2 text-xs"><span className="h-2.5 w-2.5 rounded-sm bg-line" /><span className="flex-1 text-mute">Other</span><span className="num">{other.toFixed(2)}%</span></div>
          </div>
        </Panel>
      </div>
      <Panel title="Top cryptocurrencies by market cap" footer={<SourceLine source="CoinGecko" url="https://www.coingecko.com" status="aggregated across exchanges, refreshed every ~4 min (free tier)" updated={data.markets?.fetched_at} />}>
        {mk.length ? (
          <div className="overflow-x-auto">
            <table className="qt text-xs">
              <thead><tr><th>#</th><th className="!text-left">Coin</th><th>Price (USD)</th><th>1h</th><th>24h</th><th>7d</th><th>30d</th><th>Market cap</th><th>24h volume</th><th>Circulating</th><th>7d</th></tr></thead>
              <tbody>
                {mk.map((c) => {
                  const ysym = `${c.symbol.toUpperCase()}-USD`
                  return (
                    <tr key={c.id} onClick={() => openDrawer(ysym, c.name)}>
                      <td className="text-faint">{c.market_cap_rank}</td>
                      <td className="!text-left"><div className="flex items-center gap-2"><img src={c.image} alt="" className="h-4 w-4 rounded-full" loading="lazy" /><span className="font-medium">{c.name}</span><span className="text-2xs uppercase text-faint">{c.symbol}</span></div></td>
                      <td className="num font-medium">{fmtNum(c.current_price, c.current_price >= 1 ? 2 : 5)}</td>
                      <td><Pct v={c.price_change_percentage_1h_in_currency} arrowOn={false} /></td>
                      <td><Pct v={c.price_change_percentage_24h_in_currency ?? c.price_change_percentage_24h} /></td>
                      <td><Pct v={c.price_change_percentage_7d_in_currency} arrowOn={false} /></td>
                      <td><Pct v={c.price_change_percentage_30d_in_currency} arrowOn={false} /></td>
                      <td className="num">${fmtBig(c.market_cap)}</td>
                      <td className="num text-mute">${fmtBig(c.total_volume)}</td>
                      <td className="num text-mute">{fmtBig(c.circulating_supply)}</td>
                      <td><Spark data={(c.sparkline_in_7d?.price || []).filter((_: any, i: number) => i % 4 === 0)} /></td>
                    </tr>
                  )
                })}
              </tbody>
            </table>
          </div>
        ) : (
          <>
            <div className="p-3"><Warning>CoinGecko unavailable — showing Yahoo Finance prices only (no market-cap / dominance data).</Warning></div>
            <QuoteTable rows={data.yahoo.map((q: Quote) => ({ symbol: q.symbol, name: q.name, sub: q.symbol }))} cols={['name', 'price', 'change', 'pct', 'range', 'mcap', 'volume', 'time', 'status']} />
          </>
        )}
      </Panel>
      <Panel title="Live prices (Yahoo Finance stream)" footer={<SourceLine source="Yahoo Finance (CoinMarketCap-sourced)" status="Real-time indicative" updated={updatedAt} />}>
        <QuoteTable rows={data.yahoo.map((q: Quote) => ({ symbol: q.symbol, name: q.name, sub: q.symbol }))} cols={['name', 'price', 'change', 'pct', 'range', 'w52bar', 'mcap', 'volume', 'time', 'status']} dense />
      </Panel>
    </div>
  )
}
