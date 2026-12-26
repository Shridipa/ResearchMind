'use client'

import { useState } from 'react'
import { useRouter } from 'next/navigation'
import { ArrowRight, FileText, MessageSquareText, ShieldCheck, Zap } from 'lucide-react'
import { useAppStore } from '@/store/appStore'

export default function LandingPageClient() {
  const router = useRouter()
  const { startGuestSession } = useAppStore()
  const [opening, setOpening] = useState(false)

  const enterWorkspace = () => {
    if (opening) return
    setOpening(true)
    startGuestSession()
    router.push('/dashboard')
  }

  return (
    <main className="min-h-screen bg-[rgb(9,9,11)] text-white">
      <header className="mx-auto flex max-w-6xl items-center justify-between px-6 py-5">
        <div className="flex items-center gap-3"><span className="flex h-9 w-9 items-center justify-center rounded-xl bg-blue-600"><Zap size={18} /></span><span className="font-bold">ResearchMind</span></div>
        <button onClick={enterWorkspace} disabled={opening} className="btn btn-primary">{opening ? 'Opening…' : 'Open workspace'}<ArrowRight size={15} /></button>
      </header>
      <section className="mx-auto max-w-4xl px-6 pb-20 pt-20 text-center sm:pt-28">
        <span className="inline-flex items-center gap-2 rounded-full border border-emerald-400/20 bg-emerald-400/10 px-3 py-1.5 text-xs text-emerald-300"><ShieldCheck size={13} /> Evidence-grounded research assistant</span>
        <h1 className="mt-7 text-4xl font-bold tracking-tight sm:text-6xl">Understand your research papers, faster.</h1>
        <p className="mx-auto mt-5 max-w-2xl text-base leading-7 text-white/55">Upload a PDF, ask questions in plain language, and explore answers supported by content from your documents.</p>
        <button onClick={enterWorkspace} disabled={opening} className="btn btn-primary mx-auto mt-8 px-6 py-3 text-sm">{opening ? 'Opening workspace…' : 'Get started'}<ArrowRight size={16} /></button>
        <div className="mt-16 grid gap-4 text-left sm:grid-cols-3">
          <div className="rounded-2xl border border-white/10 bg-white/[0.035] p-5"><FileText className="text-blue-300" size={21} /><h2 className="mt-4 font-semibold">1. Upload a PDF</h2><p className="mt-2 text-sm leading-6 text-white/45">Add a paper, report, or project proposal.</p></div>
          <div className="rounded-2xl border border-white/10 bg-white/[0.035] p-5"><MessageSquareText className="text-emerald-300" size={21} /><h2 className="mt-4 font-semibold">2. Ask a question</h2><p className="mt-2 text-sm leading-6 text-white/45">Ask for summaries, explanations, or specific details.</p></div>
          <div className="rounded-2xl border border-white/10 bg-white/[0.035] p-5"><ShieldCheck className="text-violet-300" size={21} /><h2 className="mt-4 font-semibold">3. Check the evidence</h2><p className="mt-2 text-sm leading-6 text-white/45">Use document matches and page references to verify answers.</p></div>
        </div>
        <p className="mt-8 text-xs text-white/30">Simple workflow · No account required for the demo</p>
      </section>
    </main>
  )
}
