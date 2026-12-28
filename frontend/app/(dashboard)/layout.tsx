'use client'

import React, { useEffect, useState } from 'react'
import Link from 'next/link'
import { usePathname, useRouter } from 'next/navigation'
import { LayoutDashboard, FileText, MessageSquareText, Leaf, LogOut, Sun, Moon } from 'lucide-react'
import { AuthProvider } from '@/components/AuthProvider'
import { useAppStore } from '@/store/appStore'
import { logout as apiLogout } from '@/lib/enterprise-api'

const navItems = [
  { href: '/dashboard', icon: LayoutDashboard, label: 'Overview' },
  { href: '/dashboard/documents', icon: FileText, label: 'Document library' },
  { href: '/dashboard/search', icon: MessageSquareText, label: 'Knowledge explorer' },
]

export default function DashboardLayout({ children }: { children: React.ReactNode }) {
  const pathname = usePathname()
  const router = useRouter()
  const { user, accessToken, logout } = useAppStore()
  const [theme, setTheme] = useState<'light' | 'dark'>('light')

  useEffect(() => {
    const saved = window.localStorage.getItem('researchmind-theme')
    const next = saved === 'dark' ? 'dark' : 'light'
    setTheme(next)
    document.documentElement.dataset.theme = next
  }, [])

  const toggleTheme = () => {
    const next = theme === 'light' ? 'dark' : 'light'
    setTheme(next)
    document.documentElement.dataset.theme = next
    window.localStorage.setItem('researchmind-theme', next)
  }

  const handleLogout = async () => {
    try { if (accessToken) await apiLogout(accessToken) } catch { /* ignore */ }
    logout()
    router.push('/')
  }

  return (
    <AuthProvider>
      <div className="min-h-screen md:flex">
        <aside className="workspace-sidebar flex w-full flex-col border-b md:fixed md:inset-y-0 md:left-0 md:z-40 md:w-[258px] md:border-b-0 md:border-r">
          <Link href="/dashboard" className="flex items-center gap-3 border-b px-5 py-6" style={{ borderColor: 'var(--app-border)' }}>
            <span className="workspace-brand-mark flex h-10 w-10 items-center justify-center rounded-xl"><Leaf size={19} /></span>
            <span className="min-w-0"><span className="block text-[15px] font-bold tracking-tight">ResearchMind</span><span className="mt-0.5 block text-[11px]" style={{ color: 'var(--app-text-soft)' }}>Your research workspace</span></span>
          </Link>

          <div className="hidden px-5 pb-2 pt-7 text-[10px] font-bold uppercase tracking-[.16em] md:block" style={{ color: 'var(--app-text-soft)' }}>Workspace</div>
          <nav aria-label="Main navigation" className="flex gap-1 overflow-x-auto p-3 md:flex-col md:px-3 md:py-1">
            {navItems.map(item => {
              const active = item.href === '/dashboard' ? pathname === item.href : pathname.startsWith(item.href)
              return <Link key={item.href} href={item.href} aria-current={active ? 'page' : undefined} className="workspace-nav-link flex shrink-0 items-center gap-3 rounded-xl px-3.5 py-3 text-[13px]">
                <item.icon size={17} strokeWidth={1.8} />{item.label}
              </Link>
            })}
          </nav>

          <div className="mt-auto hidden border-t p-4 md:block" style={{ borderColor: 'var(--app-border)' }}>
            <div className="mb-3 flex items-center gap-3 rounded-xl p-2">
              <span className="flex h-9 w-9 items-center justify-center rounded-full text-xs font-bold" style={{ background: 'var(--app-primary-soft)', color: 'var(--app-primary)' }}>
                {(user?.firstName?.[0] || 'G').toUpperCase()}
              </span>
              <div className="min-w-0"><p className="truncate text-[13px] font-semibold">{user ? `${user.firstName} ${user.lastName}` : 'Guest researcher'}</p><p className="text-[11px]" style={{ color: 'var(--app-text-soft)' }}>Research workspace</p></div>
            </div>
            <button onClick={handleLogout} className="flex w-full items-center gap-2 rounded-lg px-3 py-2.5 text-xs font-medium transition hover:bg-black/5" style={{ color: 'var(--app-text-muted)' }}><LogOut size={14} /> Exit workspace</button>
          </div>
        </aside>

        <main className="workspace-main min-h-screen min-w-0 flex-1 md:ml-[258px]">
          <header className="workspace-topbar sticky top-0 z-30 flex items-center justify-between border-b px-4 py-3 sm:px-7 lg:px-10">
            <div className="min-w-0">
              <p className="truncate text-[10px] font-bold uppercase tracking-[.17em]" style={{ color: 'var(--app-primary)' }}>ResearchMind workspace</p>
              <p className="mt-0.5 text-xs" style={{ color: 'var(--app-text-muted)' }}>{navItems.find(item => item.href === pathname)?.label || 'Research workspace'}</p>
            </div>
            <div className="flex items-center gap-2">
              <button type="button" onClick={toggleTheme} className="theme-toggle" aria-label={theme === 'light' ? 'Switch to dark mode' : 'Switch to light mode'} title={theme === 'light' ? 'Switch to dark mode' : 'Switch to light mode'}>
                {theme === 'light' ? <Moon size={15} /> : <Sun size={15} />}
                <span className="hidden sm:inline">{theme === 'light' ? 'Dark mode' : 'Light mode'}</span>
              </button>
              <button onClick={handleLogout} className="theme-toggle md:hidden" aria-label="Exit workspace" title="Exit workspace"><LogOut size={15} /></button>
            </div>
          </header>
          <div className="px-4 py-6 sm:px-7 sm:py-8 lg:px-10 lg:py-9">{children}</div>
        </main>
      </div>
    </AuthProvider>
  )
}
