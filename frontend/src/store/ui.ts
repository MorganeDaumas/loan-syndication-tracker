import { create } from 'zustand'

export interface Toast {
  id: number
  title: string
  body?: string
  kind?: 'info' | 'alert' | 'error' | 'success'
}

interface UIState {
  theme: 'dark' | 'light'
  sidebarCollapsed: boolean
  drawerSymbol: string | null
  drawerName: string | null
  searchOpen: boolean
  toasts: Toast[]
  connection: { sse: boolean; lastEvent: number | null }
  compare: string[]
  setTheme: (t: 'dark' | 'light') => void
  toggleSidebar: () => void
  openDrawer: (symbol: string, name?: string) => void
  closeDrawer: () => void
  setSearchOpen: (v: boolean) => void
  toast: (t: Omit<Toast, 'id'>) => void
  dismiss: (id: number) => void
  setConnection: (c: Partial<UIState['connection']>) => void
  setCompare: (s: string[]) => void
}

const initialTheme = (() => {
  try {
    return (localStorage.getItem('mt-theme') as 'dark' | 'light') || 'dark'
  } catch {
    return 'dark'
  }
})()

let tid = 1
export const useUI = create<UIState>((set) => ({
  theme: initialTheme,
  sidebarCollapsed: (() => {
    try {
      return localStorage.getItem('mt-sidebar') === '1'
    } catch {
      return false
    }
  })(),
  drawerSymbol: null,
  drawerName: null,
  searchOpen: false,
  toasts: [],
  connection: { sse: false, lastEvent: null },
  compare: (() => {
    try {
      return JSON.parse(localStorage.getItem('mt-compare') || 'null') || ['^GSPC', '^NDX']
    } catch {
      return ['^GSPC', '^NDX']
    }
  })(),
  setTheme: (t) => {
    try {
      localStorage.setItem('mt-theme', t)
    } catch {}
    document.documentElement.classList.toggle('dark', t === 'dark')
    set({ theme: t })
  },
  toggleSidebar: () =>
    set((s) => {
      try {
        localStorage.setItem('mt-sidebar', s.sidebarCollapsed ? '0' : '1')
      } catch {}
      return { sidebarCollapsed: !s.sidebarCollapsed }
    }),
  openDrawer: (symbol, name) => set({ drawerSymbol: symbol, drawerName: name || null }),
  closeDrawer: () => set({ drawerSymbol: null, drawerName: null }),
  setSearchOpen: (v) => set({ searchOpen: v }),
  toast: (t) => {
    const id = tid++
    set((s) => ({ toasts: [...s.toasts, { ...t, id }].slice(-5) }))
    setTimeout(() => set((s) => ({ toasts: s.toasts.filter((x) => x.id !== id) })), t.kind === 'alert' ? 15000 : 6000)
  },
  dismiss: (id) => set((s) => ({ toasts: s.toasts.filter((x) => x.id !== id) })),
  setConnection: (c) => set((s) => ({ connection: { ...s.connection, ...c } })),
  setCompare: (c) => {
    try {
      localStorage.setItem('mt-compare', JSON.stringify(c))
    } catch {}
    set({ compare: c })
  },
}))
