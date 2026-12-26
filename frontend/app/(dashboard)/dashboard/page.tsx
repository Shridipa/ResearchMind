'use client'

import { useEffect, useState } from 'react'
import Link from 'next/link'
import { FileText, Upload, MessageSquareText, ArrowRight, CheckCircle2, Clock3 } from 'lucide-react'
import { useAppStore, DEMO_WORKSPACE_ID } from '@/store/appStore'
import { getDocuments, type DocumentItem } from '@/lib/enterprise-api'

export default function DashboardPage() {
  const { accessToken, user } = useAppStore()
  const [documents, setDocuments] = useState<DocumentItem[]>([])
  const [loading, setLoading] = useState(true)
  const workspaceId = user?.workspaceId ?? DEMO_WORKSPACE_ID

  useEffect(() => {
    let active = true
    if (!accessToken) return
    getDocuments(accessToken, workspaceId)
      .then(result => { if (active) setDocuments(result.documents) })
      .catch(() => { if (active) setDocuments([]) })
      .finally(() => { if (active) setLoading(false) })
    return () => { active = false }
  }, [accessToken, workspaceId])

  const readyCount = documents.filter(doc => ['COMPLETED', 'SEARCH_READY'].includes(doc.status)).length
  const processingCount = documents.filter(doc => !['COMPLETED', 'SEARCH_READY', 'FAILED'].includes(doc.status)).length

  return (
    <div className="mx-auto max-w-5xl space-y-8">
      <header>
        <p className="text-sm font-medium text-emerald-400">YOUR RESEARCH WORKSPACE</p>
        <h1 className="mt-2 text-3xl font-bold text-white">What would you like to do?</h1>
        <p className="mt-2 max-w-2xl text-sm leading-6 text-white/55">
          Upload a paper, wait for it to finish processing, then ask questions and get answers grounded in the document.
        </p>
      </header>

      <section className="grid gap-4 md:grid-cols-2">
        <Link href="/dashboard/documents" className="group rounded-2xl border border-white/10 bg-white/[0.04] p-6 transition hover:border-blue-400/40 hover:bg-white/[0.06]">
          <div className="flex h-11 w-11 items-center justify-center rounded-xl bg-blue-500/15 text-blue-300"><Upload size={21} /></div>
          <h2 className="mt-5 text-lg font-semibold text-white">1. Upload documents</h2>
          <p className="mt-2 text-sm leading-6 text-white/50">Add a PDF research paper or proposal. ResearchMind extracts and indexes its content.</p>
          <span className="mt-5 inline-flex items-center gap-2 text-sm font-semibold text-blue-300">Open document library <ArrowRight size={15} className="transition group-hover:translate-x-1" /></span>
        </Link>

        <Link href="/dashboard/search" className="group rounded-2xl border border-white/10 bg-white/[0.04] p-6 transition hover:border-emerald-400/40 hover:bg-white/[0.06]">
          <div className="flex h-11 w-11 items-center justify-center rounded-xl bg-emerald-500/15 text-emerald-300"><MessageSquareText size={21} /></div>
          <h2 className="mt-5 text-lg font-semibold text-white">2. Ask your documents</h2>
          <p className="mt-2 text-sm leading-6 text-white/50">Ask a question in plain English and search the indexed content for relevant evidence.</p>
          <span className="mt-5 inline-flex items-center gap-2 text-sm font-semibold text-emerald-300">Ask a question <ArrowRight size={15} className="transition group-hover:translate-x-1" /></span>
        </Link>
      </section>

      <section className="rounded-2xl border border-white/10 bg-white/[0.025] p-6">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div>
            <h2 className="font-semibold text-white">Your documents</h2>
            <p className="mt-1 text-sm text-white/45">A quick view of what is ready to use.</p>
          </div>
          <Link href="/dashboard/documents" className="text-sm text-blue-300 hover:text-blue-200">View all</Link>
        </div>
        <div className="mt-5 grid gap-3 sm:grid-cols-3">
          <div className="rounded-xl bg-white/[0.04] p-4"><FileText size={17} className="text-blue-300" /><p className="mt-3 text-2xl font-semibold text-white">{loading ? '—' : documents.length}</p><p className="text-xs text-white/45">Uploaded</p></div>
          <div className="rounded-xl bg-white/[0.04] p-4"><CheckCircle2 size={17} className="text-emerald-300" /><p className="mt-3 text-2xl font-semibold text-white">{loading ? '—' : readyCount}</p><p className="text-xs text-white/45">Ready to search</p></div>
          <div className="rounded-xl bg-white/[0.04] p-4"><Clock3 size={17} className="text-amber-300" /><p className="mt-3 text-2xl font-semibold text-white">{loading ? '—' : processingCount}</p><p className="text-xs text-white/45">Processing</p></div>
        </div>
        {!loading && documents.length === 0 && (
          <p className="mt-5 text-sm text-white/45">You have not uploaded a document yet. Start with “Upload documents” above.</p>
        )}
      </section>

      <p className="text-xs text-white/35">Tip: wait until a document shows “Completed” before asking questions about it.</p>
    </div>
  )
}
