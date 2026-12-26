'use client'

import React from 'react'
import Link from 'next/link'
import { usePathname, useRouter } from 'next/navigation'
import { LayoutDashboard, FileText, MessageSquareText, Zap, LogOut } from 'lucide-react'
import { AuthProvider } from '@/components/AuthProvider'
import { useAppStore } from '@/store/appStore'
import { logout as apiLogout } from '@/lib/enterprise-api'

const navItems = [
  { href: '/dashboard', icon: LayoutDashboard, label: 'Home' },
  { href: '/dashboard/documents', icon: FileText, label: 'Documents' },
  { href: '/dashboard/search', icon: MessageSquareText, label: 'Ask Documents' },
]

export default function DashboardLayout({ children }: { children: React.ReactNode }) {
  const pathname = usePathname()
  const router = useRouter()
  const { user, accessToken, logout } = useAppStore()

  const handleLogout = async () => {
    try { if (accessToken) await apiLogout(accessToken) } catch { /* ignore */ }
    logout()
    router.push('/')
  }

  return (
    <AuthProvider>
      <div className="min-h-screen md:flex">
        <aside className="border-b border-white/10 bg-[rgb(18,18,23)] md:fixed md:inset-y-0 md:left-0 md:flex md:w-60 md:flex-col md:border-b-0 md:border-r">
          <Link href="/dashboard" className="flex items-center gap-3 border-b border-white/5 px-5 py-5">
            <span className="flex h-9 w-9 items-center justify-center rounded-xl bg-blue-600"><Zap size={18} className="text-white" /></span>
            <span><span className="block text-sm font-bold text-white">ResearchMind</span><span className="block text-[11px] text-white/40">Research workspace</span></span>
          </Link>
          <nav className="flex gap-2 overflow-x-auto p-3 md:flex-col md:gap-1 md:p-4">
            {navItems.map(item => {
              const active = pathname === item.href || (item.href !== '/dashboard' && pathname.startsWith(item.href))
              return <Link key={item.href} href={item.href} className={`flex shrink-0 items-center gap-3 rounded-lg px-3 py-3 text-sm transition ${active ? 'bg-blue-500/15 text-blue-300' : 'text-white/55 hover:bg-white/5 hover:text-white'}`}>
                <item.icon size={17} />{item.label}
              </Link>
            })}
          </nav>
          <div className="mt-auto hidden border-t border-white/5 p-4 md:block">
            <div className="mb-3 px-2"><p className="text-sm font-medium text-white">{user ? `${user.firstName} ${user.lastName}` : 'Guest researcher'}</p><p className="text-xs text-white/40">Demo workspace</p></div>
            <button onClick={handleLogout} className="flex w-full items-center gap-2 rounded-lg px-2 py-2 text-sm text-white/45 hover:bg-white/5 hover:text-white"><LogOut size={15} /> Exit workspace</button>
          </div>
        </aside>
        <main className="min-h-screen flex-1 p-4 sm:p-6 md:ml-60 md:p-9">{children}</main>
      </div>
    </AuthProvider>
  )
}
