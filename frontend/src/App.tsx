import { useEffect } from 'react'
import { HashRouter, Route, Routes } from 'react-router-dom'
import { InstrumentDrawer } from './components/Drawer'
import { SearchPalette } from './components/Search'
import { Sidebar, TickerTape, Toasts, TopBar } from './components/Shell'
import { api } from './lib/api'
import type { Quote } from './lib/types'
import Alerts from './pages/Alerts'
import Calendar from './pages/Calendar'
import Commodities from './pages/Commodities'
import Compare from './pages/Compare'
import Crypto from './pages/Crypto'
import FixedIncome from './pages/FixedIncome'
import FX from './pages/FX'
import Indices from './pages/Indices'
import Macro from './pages/Macro'
import News from './pages/News'
import Overview from './pages/Overview'
import Sources from './pages/Sources'
import Stocks from './pages/Stocks'
import Volatility from './pages/Volatility'
import Watchlists from './pages/Watchlists'
import Intelligence from './pages/Intelligence'
import Analytics from './pages/Analytics'
import HistoryPage from './pages/History'
import Lab from './pages/Lab'
import Cycle from './pages/Cycle'
import Desk from './pages/Desk'
import Benchmarks from './pages/Benchmarks'
import Credit from './pages/Credit'
import { useQuotes } from './store/quotes'
import { useUI } from './store/ui'

function useLiveStream() {
  const merge = useQuotes((s) => s.merge)
  const setConnection = useUI((s) => s.setConnection)
  const toast = useUI((s) => s.toast)
  useEffect(() => {
    let es: EventSource | null = null
    let retry: ReturnType<typeof setTimeout> | undefined
    const connect = () => {
      es = new EventSource('api/stream')
      es.addEventListener('hello', () => setConnection({ sse: true, lastEvent: Date.now() }))
      es.addEventListener('quotes', (e) => {
        const d = JSON.parse((e as MessageEvent).data) as { quotes: Quote[] }
        merge(d.quotes)
        setConnection({ sse: true, lastEvent: Date.now() })
      })
      es.addEventListener('ticks', (e) => {
        const d = JSON.parse((e as MessageEvent).data) as { quotes: Quote[] }
        merge(d.quotes, true)
        setConnection({ sse: true, lastEvent: Date.now() })
      })
      es.addEventListener('alert', (e) => {
        const d = JSON.parse((e as MessageEvent).data)
        toast({ title: 'Alert triggered', body: d.message, kind: 'alert' })
        try {
          if ('Notification' in window && Notification.permission === 'granted') new Notification('Loan Syndication Tracker', { body: d.message })
          const ac = new AudioContext()
          const o = ac.createOscillator()
          const g = ac.createGain()
          o.frequency.value = 880
          g.gain.setValueAtTime(0.08, ac.currentTime)
          g.gain.exponentialRampToValueAtTime(0.0001, ac.currentTime + 0.6)
          o.connect(g).connect(ac.destination)
          o.start()
          o.stop(ac.currentTime + 0.6)
        } catch {}
      })
      es.onerror = () => {
        setConnection({ sse: false })
        es?.close()
        retry = setTimeout(connect, 4000)
      }
    }
    connect()
    // seed the store so the ticker tape shows immediately
    api('/overview').then((d) => merge([...d.snapshot, ...d.fx, ...d.rates, ...d.commodities, ...d.vol, ...d.crypto, ...d.futures])).catch(() => {})
    return () => {
      es?.close()
      if (retry) clearTimeout(retry)
    }
  }, [merge, setConnection, toast])
}

export default function App() {
  useLiveStream()
  return (
    <HashRouter>
      <div className="flex h-full overflow-hidden">
        <Sidebar />
        <div className="flex min-w-0 flex-1 flex-col">
          <TopBar />
          <TickerTape />
          <main className="flex-1 overflow-y-auto">
            <div className="mx-auto max-w-[1840px] p-4">
              <Routes>
                <Route path="/" element={<Desk />} />
                <Route path="/benchmarks" element={<Benchmarks />} />
                <Route path="/credit" element={<Credit />} />
                <Route path="/global" element={<Overview />} />
                <Route path="/indices" element={<Indices />} />
                <Route path="/stocks" element={<Stocks />} />
                <Route path="/fx" element={<FX />} />
                <Route path="/rates" element={<FixedIncome />} />
                <Route path="/commodities" element={<Commodities />} />
                <Route path="/crypto" element={<Crypto />} />
                <Route path="/volatility" element={<Volatility />} />
                <Route path="/macro" element={<Macro />} />
                <Route path="/calendar" element={<Calendar />} />
                <Route path="/news" element={<News />} />
                <Route path="/watchlists" element={<Watchlists />} />
                <Route path="/intelligence" element={<Intelligence />} />
                <Route path="/analytics" element={<Analytics />} />
                <Route path="/history" element={<HistoryPage />} />
                <Route path="/lab" element={<Lab />} />
                <Route path="/cycle" element={<Cycle />} />
                <Route path="/compare" element={<Compare />} />
                <Route path="/alerts" element={<Alerts />} />
                <Route path="/sources" element={<Sources />} />
                <Route path="*" element={<Desk />} />
              </Routes>
            </div>
          </main>
        </div>
      </div>
      <InstrumentDrawer />
      <SearchPalette />
      <Toasts />
    </HashRouter>
  )
}
