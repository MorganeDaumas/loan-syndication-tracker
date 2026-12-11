import {
  Activity, ArrowLeftRight, BarChart3, Bell, Bitcoin, Building2, CalendarDays, ChevronsLeft, ChevronsRight, Database,
  Fuel, Globe2, Handshake, Landmark, LayoutDashboard, Moon, Newspaper, Percent, Search, Star, Sun, X, Gauge } from 'lucide-react'
import { useEffect, useMemo, useState } from 'react'
import { NavLink } from 'react-router-dom'
import { api } from '../lib/api'
import { arrow, dirClass, fmtPct, fmtPrice } from '../lib/format'
import { useQuotes } from '../store/quotes'
import { useUI } from '../store/ui'

export const NAV = [
  { to: '/', label: 'Desk Overview', icon: LayoutDashboard, key: '1' },
  { to: '/benchmarks', label: 'Rates & Benchmarks', icon: Percent, key: '2' },
  { to: '/credit', label: 'Credit Markets', icon: Handshake, key: '3' },
]
export const MARKETS = [
  { to: '/rates', label: 'Government Curves', icon: Landmark, key: '4' },
  { to: '/fx', label: 'Foreign Exchange', icon: ArrowLeftRight, key: '5' },
  { to: '/commodities', label: 'Commodities', icon: Fuel, key: '6' },
  { to: '/indices', label: 'Equity Indices', icon: BarChart3, key: '7' },
  { to: '/stocks', label: 'Large Corporates', icon: Building2, key: '8' },
  { to: '/volatility', label: 'Volatility & Credit Vol', icon: Activity },
  { to: '/macro', label: 'Macroeconomics', icon: Globe2, key: '9' },
  { to: '/calendar', label: 'Economic Calendar', icon: CalendarDays, key: '0' },
  { to: '/news', label: 'Market News', icon: Newspaper },
]
export const TOOLS = [
  { to: '/watchlists', label: 'My Watchlists', icon: Star },
  { to: '/cycle', label: 'Business Cycle & Recession', icon: Gauge },
  { to: '/sources', label: 'Data Sources', icon: Database },
]

export function Sidebar() {
  const collapsed = useUI((s) => s.sidebarCollapsed)
  const toggle = useUI((s) => s.toggleSidebar)
  const link = (n: (typeof NAV)[number]) => (
    <NavLink key={n.to} to={n.to} end={n.to === '/'} title={n.label}
      className={({ isActive }) => `group flex items-center gap-2.5 rounded-lg px-2.5 py-[7px] text-[12.5px] transition-colors ${isActive ? 'bg-accent/12 text-ink font-medium shadow-[inset_2px_0_0_rgb(var(--accent))]' : 'text-mute hover:bg-panel2 hover:text-ink'}`}>
      {({ isActive }) => (
        <>
          <n.icon size={16} className={isActive ? 'text-accent' : 'text-faint group-hover:text-mute'} />
          {!collapsed && <span className="truncate">{n.label}</span>}
          {!collapsed && 'key' in n && n.key && <span className="ml-auto text-[9px] text-faint opacity-0 group-hover:opacity-100">⌥{n.key}</span>}
        </>
      )}
    </NavLink>
  )
  return (
    <aside className={`flex shrink-0 flex-col border-r border-line bg-panel transition-all ${collapsed ? 'w-[58px]' : 'w-[214px]'}`}>
      <div className="flex h-12 items-center gap-2 border-b border-line px-3">
        <div className="flex h-7 w-7 shrink-0 items-center justify-center rounded-lg bg-gradient-to-br from-accent to-[#1e3a8a] shadow-lg shadow-accent/20">
          <svg viewBox="0 0 24 24" width="16" height="16"><path d="M4 16l5-6 4 3 7-8" stroke="white" strokeWidth="2.4" fill="none" strokeLinecap="round" strokeLinejoin="round" /></svg>
        </div>
        {!collapsed && (
          <div className="leading-tight">
            <div className="text-[13px] font-semibold tracking-tight">Loan Syndication</div>
            <div className="text-[9.5px] uppercase tracking-[0.14em] text-faint">Tracker · EMEA first</div>
          </div>
        )}
      </div>
      <nav className="flex-1 space-y-0.5 overflow-y-auto p-2">
        {!collapsed && <div className="px-2.5 pb-1 text-[9.5px] font-semibold uppercase tracking-[0.14em] text-faint">Loan markets</div>}
        {NAV.map(link)}
        <div className="my-2 border-t border-line/70" />
        {!collapsed && <div className="px-2.5 pb-1 text-[9.5px] font-semibold uppercase tracking-[0.14em] text-faint">Markets backdrop</div>}
        {MARKETS.map(link as any)}
        <div className="my-2 border-t border-line/70" />
        {!collapsed && <div className="px-2.5 pb-1 text-[9.5px] font-semibold uppercase tracking-[0.14em] text-faint">Tools</div>}
        {TOOLS.map(link as any)}
      </nav>
      <button onClick={toggle} className="flex items-center gap-2 border-t border-line px-4 py-2.5 text-2xs text-faint hover:text-ink">
        {collapsed ? <ChevronsRight size={14} /> : <><ChevronsLeft size={14} /> Collapse</>}
      </button>
    </aside>
  )
}

const CLOCKS = [
  { label: 'Tokyo', tz: 'Asia/Tokyo', o: 9 * 60, c: 15 * 60 + 30 },
  { label: 'Hong Kong', tz: 'Asia/Hong_Kong', o: 9 * 60 + 30, c: 16 * 60 },
  { label: 'Paris', tz: 'Europe/Paris', o: 9 * 60, c: 17 * 60 + 30 },
  { label: 'London', tz: 'Europe/London', o: 8 * 60, c: 16 * 60 + 30 },
  { label: 'New York', tz: 'America/New_York', o: 9 * 60 + 30, c: 16 * 60 },
]

function useNow(ms = 1000) {
  const [now, setNow] = useState(() => new Date())
  useEffect(() => {
    const id = setInterval(() => setNow(new Date()), ms)
    return () => clearInterval(id)
  }, [ms])
  return now
}

export function TopBar() {
  const now = useNow(1000)
  const theme = useUI((s) => s.theme)
  const setTheme = useUI((s) => s.setTheme)
  const setSearchOpen = useUI((s) => s.setSearchOpen)
  const conn = useUI((s) => s.connection)
  const [health, setHealth] = useState<any>(null)
  useEffect(() => {
    const load = () => {
      api('/health').then(setHealth).catch(() => setHealth(null))
    }
    load()
    const id = setInterval(load, 20000)
    return () => clearInterval(id)
  }, [])
  const streaming = health?.store?.streaming
  const degraded = (health?.providers || []).filter((p: any) => p.status === 'down' || p.status === 'degraded').length
  return (
    <header className="flex h-12 shrink-0 items-center gap-3 border-b border-line bg-panel/80 px-3 backdrop-blur">
      <button onClick={() => setSearchOpen(true)}
        className="flex h-8 w-[340px] max-w-[40vw] items-center gap-2 rounded-lg border border-line bg-panel2 px-2.5 text-xs text-faint hover:border-accent/50">
        <Search size={14} /> <span className="truncate">Search company, ticker, index, FX pair, commodity, indicator…</span>
        <kbd className="ml-auto rounded border border-line px-1 text-[10px]">⌘K</kbd>
      </button>
      <div className="hidden flex-1 items-center justify-center gap-4 xl:flex">
        {CLOCKS.map((c) => {
          const parts = new Intl.DateTimeFormat('en-GB', { timeZone: c.tz, hour: '2-digit', minute: '2-digit', weekday: 'short', hour12: false }).formatToParts(now)
          const h = +(parts.find((p) => p.type === 'hour')?.value || 0)
          const m = +(parts.find((p) => p.type === 'minute')?.value || 0)
          const wd = parts.find((p) => p.type === 'weekday')?.value || ''
          const mins = h * 60 + m
          const open = !['Sat', 'Sun'].includes(wd) && mins >= c.o && mins < c.c
          return (
            <div key={c.label} className="flex items-center gap-1.5 text-2xs" title={`${c.label} cash session (indicative, excludes holidays)`}>
              <span className={`h-1.5 w-1.5 rounded-full ${open ? 'bg-up' : 'bg-flat/50'}`} />
              <span className="text-faint">{c.label}</span>
              <span className="num text-ink">{String(h).padStart(2, '0')}:{String(m).padStart(2, '0')}</span>
            </div>
          )
        })}
      </div>
      <div className="ml-auto flex items-center gap-2">
        <NavLink to="/sources" className="flex items-center gap-1.5 rounded-lg border border-line px-2 py-1 text-2xs text-mute hover:text-ink" title="Data connection status">
          <span className={`h-1.5 w-1.5 rounded-full ${conn.sse ? (streaming?.connected ? 'bg-up live-dot text-up' : 'bg-accent') : 'bg-down'}`} />
          {conn.sse ? (streaming?.connected ? 'Live stream' : 'Polling') : 'Offline'}
          {degraded > 0 && <span className="rounded bg-warn/15 px-1 text-warn">{degraded} src</span>}
        </NavLink>
        <button onClick={() => setTheme(theme === 'dark' ? 'light' : 'dark')} className="inline-flex h-8 w-8 items-center justify-center rounded-lg border border-line text-mute hover:text-ink" title="Toggle light/dark">
          {theme === 'dark' ? <Sun size={15} /> : <Moon size={15} />}
        </button>
        <div className="num hidden text-right text-2xs leading-tight text-mute md:block">
          <div className="text-ink">{now.toLocaleTimeString('en-GB')}</div>
          <div>{now.toLocaleDateString('en-GB', { weekday: 'short', day: '2-digit', month: 'short' })}</div>
        </div>
      </div>
    </header>
  )
}

const TAPE = ['EURUSD=X', 'EURGBP=X', 'EURCHF=X', 'USDJPY=X', '^TNX', 'BKLN', 'SRLN', 'JAAA', 'HYG', 'LQD', '^STOXX50E', '^GSPC', '^FTSE', '^GDAXI', '^FCHI', 'BZ=F', 'TTF=F', 'GC=F', '^VIX']
const TAPE_LABEL: Record<string, string> = { 'EURUSD=X': 'EUR/USD', 'EURGBP=X': 'EUR/GBP', 'EURCHF=X': 'EUR/CHF', 'USDJPY=X': 'USD/JPY', '^TNX': 'UST 10Y', BKLN: 'LEV LOANS (BKLN)', SRLN: 'LEV LOANS (SRLN)', JAAA: 'CLO AAA (JAAA)', HYG: 'US HY (HYG)', LQD: 'US IG (LQD)', '^STOXX50E': 'SX5E', '^GSPC': 'S&P 500', '^FTSE': 'FTSE', '^GDAXI': 'DAX', '^FCHI': 'CAC 40', 'BZ=F': 'BRENT', 'TTF=F': 'TTF GAS', 'GC=F': 'GOLD', '^VIX': 'VIX' }

export function TickerTape() {
  const quotes = useQuotes((s) => s.quotes)
  const openDrawer = useUI((s) => s.openDrawer)
  const items = useMemo(() => TAPE.map((s) => quotes[s]).filter(Boolean), [quotes])
  if (!items.length) return <div className="h-7 border-b border-line bg-panel" />
  const row = (k: string) => (
    <div className="flex shrink-0 items-center" key={k}>
      {items.map((q) => (
        <button key={k + q!.symbol} onClick={() => openDrawer(q!.symbol)} className="flex items-center gap-1.5 px-3.5 text-2xs hover:bg-panel2">
          <span className="font-medium text-mute">{TAPE_LABEL[q!.symbol] || q!.name}</span>
          <span className="num text-ink">{fmtPrice(q)}{q!.symbol === '^TNX' ? '%' : ''}</span>
          <span className={`num ${dirClass(q!.change_pct)}`}>{arrow(q!.change_pct)} {fmtPct(q!.change_pct)}</span>
        </button>
      ))}
    </div>
  )
  return (
    <div className="relative h-7 overflow-hidden border-b border-line bg-panel">
      <div className="ticker-track flex h-7 w-max items-center">{row('a')}{row('b')}</div>
    </div>
  )
}

export function Toasts() {
  const toasts = useUI((s) => s.toasts)
  const dismiss = useUI((s) => s.dismiss)
  return (
    <div className="pointer-events-none fixed bottom-4 right-4 z-[80] flex w-[340px] flex-col gap-2">
      {toasts.map((t) => (
        <div key={t.id} className={`pointer-events-auto fade-in rounded-xl border bg-panel p-3 shadow-2xl ${t.kind === 'alert' ? 'border-accent' : t.kind === 'error' ? 'border-down/60' : 'border-line'}`}>
          <div className="flex items-start gap-2">
            {t.kind === 'alert' && <Bell size={14} className="mt-0.5 text-accent" />}
            <div className="flex-1">
              <div className="text-xs font-medium">{t.title}</div>
              {t.body && <div className="mt-0.5 text-2xs text-mute">{t.body}</div>}
            </div>
            <button onClick={() => dismiss(t.id)} className="text-faint hover:text-ink"><X size={13} /></button>
          </div>
        </div>
      ))}
    </div>
  )
}
