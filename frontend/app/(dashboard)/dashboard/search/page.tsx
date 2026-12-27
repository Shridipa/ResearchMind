'use client'
import { useEffect, useState } from 'react'
import { Search, FileText, Sliders, Clock } from 'lucide-react'
import { motion, AnimatePresence } from 'framer-motion'
import { useAppStore, DEMO_WORKSPACE_ID } from '@/store/appStore'
import { answerFromDocuments, getResearchModelStatus, type DocumentAnswer, type ResearchModelStatus, type SearchResult } from '@/lib/enterprise-api'

const recentSearches = ['transformer attention mechanisms', 'AI adoption trends', 'market analysis']

const TYPE_ICONS: Record<string, { icon: typeof FileText; color: string; bg: string }> = {
  document: { icon: FileText, color: 'text-blue-400', bg: 'bg-blue-500/10' },
}

function SearchResult({ result, delay }: { result: SearchResult; delay: number }) {
  const meta = TYPE_ICONS[result.type] ?? TYPE_ICONS.document
  return (
    <motion.div
      className="card glass-hover cursor-pointer"
      initial={{ opacity: 0, y: 12 }}
      animate={{ opacity: 1, y: 0 }}
      transition={{ delay }}
    >
      <div className="flex items-start gap-3">
        <div className={`w-8 h-8 rounded-lg ${meta.bg} flex items-center justify-center shrink-0 mt-0.5`}>
          <meta.icon size={14} className={meta.color} />
        </div>
        <div className="flex-1 min-w-0">
          <div className="flex items-center justify-between gap-2">
            <h3 className="text-sm font-semibold text-white/90 truncate">{result.title}</h3>
            <div className="flex items-center gap-2 shrink-0">
              {result.page ? <span className="text-[10px] text-white/30">Page {result.page}</span> : null}
            </div>
          </div>
          <p className="text-xs text-white/50 mt-1.5 line-clamp-2 leading-relaxed">{result.snippet ?? result.file_name}</p>
          <div className="flex items-center gap-2 mt-2">
            <span className={`badge border text-[10px] ${meta.bg} ${meta.color} border-current/20`}>{result.type}</span>
            <span className="text-[10px] text-white/30">{result.file_name}</span>
          </div>
        </div>
      </div>
    </motion.div>
  )
}

export default function SearchPage() {
  const { accessToken, user, addNotification } = useAppStore()
  const wsId = user?.workspaceId ?? DEMO_WORKSPACE_ID
  const [query, setQuery] = useState('')
  const [mode, setMode] = useState<'hybrid' | 'semantic' | 'keyword'>('hybrid')
  const [searching, setSearching] = useState(false)
  const [results, setResults] = useState<(SearchResult & { snippet?: string })[] | null>(null)
  const [documentAnswer, setDocumentAnswer] = useState<DocumentAnswer | null>(null)
  const [modelStatus, setModelStatus] = useState<ResearchModelStatus | null>(null)
  const matchedSourceCount = results
    ? new Set(results.map(result => result.document_id ?? result.file_name)).size
    : 0
  const comparisonQuery = /compare|comparison|contrast|differences between|similarities between/i.test(query)

  useEffect(() => {
    if (!accessToken) return
    let active = true
    getResearchModelStatus(accessToken)
      .then(status => { if (active) setModelStatus(status) })
      .catch(() => { if (active) setModelStatus(null) })
    return () => { active = false }
  }, [accessToken])

  useEffect(() => {
    const initial = new URLSearchParams(window.location.search).get('query')
    if (!initial) return
    setQuery(initial)
    if (!accessToken) return
    let active = true
    setSearching(true)
    answerFromDocuments(accessToken, initial, wsId, 'hybrid')
      .then(res => { if (active) { setDocumentAnswer(res); setResults(res.passages ?? []) } })
      .catch(() => { if (active) addNotification({ type: 'error', title: 'Search Failed', message: 'Could not retrieve evidence for this research question.' }) })
      .finally(() => { if (active) setSearching(false) })
    return () => { active = false }
  }, [accessToken, wsId, addNotification])

  const handleSearch = async () => {
    if (!query.trim() || !accessToken) return
    setSearching(true)
    try {
      const res = await answerFromDocuments(accessToken, query, wsId, mode === 'keyword' ? 'bm25' : mode)
      setDocumentAnswer(res)
      setResults(res.passages ?? [])
    } catch {
      setDocumentAnswer(null)
      addNotification({ type: 'error', title: 'Search Failed', message: 'Could not retrieve an answer from your documents.' })
    } finally {
      setSearching(false)
    }
  }


  return (
    <div className="space-y-5 max-w-screen-xl">
      {/* Header */}
      <div className="animate-fade-in-up">
        <h1 className="text-2xl font-bold text-white">Knowledge Explorer</h1>
        <p className="text-white/45 text-sm mt-1">Search across all your uploaded books, research papers, notes, reports, and other documents. Each passage links back to its source and page.</p>
      </div>

      <section className="card">
        <p className="text-xs font-semibold uppercase tracking-wider text-emerald-300">Active research models</p>
        {modelStatus ? (
          <div className="mt-2 grid gap-2 sm:grid-cols-2 text-xs">
            <p className="text-white/65"><span className="text-white/35">Embeddings:</span> {modelStatus.embedding_model}</p>
            <p className="text-white/65"><span className="text-white/35">Retrieval:</span> {modelStatus.keyword_retrieval} + {modelStatus.vector_index}</p>
            <p className="text-white/65"><span className="text-white/35">Reranker:</span> {modelStatus.reranker}</p>
            <p className="text-white/65"><span className="text-white/35">Answer engine:</span> {modelStatus.answer_generation}{modelStatus.answer_model ? ` · ${modelStatus.answer_model}` : ''}</p>
          </div>
        ) : (
          <p className="mt-2 text-xs text-white/45">Model configuration is unavailable until the research API responds.</p>
        )}
        <p className="mt-2 text-[11px] leading-5 text-white/35">{modelStatus?.note ?? 'The active model configuration is reported by the backend.'}</p>
      </section>

      {/* Search bar */}
      <motion.div
        className="card"
        initial={{ opacity: 0, y: 12 }}
        animate={{ opacity: 1, y: 0 }}
        transition={{ delay: 0.1 }}
      >
        <div className="flex gap-3">
          <div className="flex-1 relative">
            <Search size={15} className="absolute left-3.5 top-1/2 -translate-y-1/2 text-white/30" />
            <input
              value={query}
              onChange={e => setQuery(e.target.value)}
              onKeyDown={e => e.key === 'Enter' && handleSearch()}
              placeholder="Search concepts, explanations, methods, facts, or any topic in your documents…"
              className="input text-sm"
              style={{ paddingLeft: 36 }}
            />
          </div>
          <div className="flex rounded-lg overflow-hidden border border-white/8">
            {(['hybrid', 'semantic', 'keyword'] as const).map(m => (
              <button
                key={m}
                onClick={() => setMode(m)}
                className={`px-3 py-2 text-xs font-medium transition-colors capitalize ${
                  mode === m ? 'bg-blue-500/20 text-blue-400' : 'text-white/35 hover:text-white/60 hover:bg-white/3'
                }`}
              >
                {m}
              </button>
            ))}
          </div>
          <button onClick={handleSearch} disabled={searching} className="btn btn-primary px-5">
            <Search size={14} />
            {searching ? 'Searching\u2026' : 'Search'}
          </button>
        </div>

        {/* Mode description */}
        <p className="text-xs text-white/30 mt-3">
          {mode === 'hybrid' && 'Hybrid: Combines BM25 keyword matching with semantic vector similarity for best recall and precision'}
          {mode === 'semantic' && 'Semantic: Pure vector similarity \u2014 great for conceptual queries and paraphrased matches'}
          {mode === 'keyword' && 'Keyword: BM25 ranking \u2014 fastest mode, best for exact term matches'}
        </p>
      </motion.div>

      <section className="card">
        <p className="text-xs font-semibold uppercase tracking-wider text-emerald-300">Try asking</p>
        <div className="mt-3 flex flex-wrap gap-2">
          {['Summarise the main argument of my uploaded book.', 'Explain the key concepts covered in my documents.', 'Compare the methodologies used in my uploaded papers.', 'Which findings are supported by multiple sources?', 'What limitations do the authors identify?', 'What evidence in my documents challenges this conclusion?'].map(prompt => (
            <button key={prompt} onClick={() => setQuery(prompt)} className="rounded-full border border-white/10 bg-white/[0.04] px-3 py-2 text-xs text-white/60 transition hover:border-emerald-400/30 hover:text-white">{prompt}</button>
          ))}
        </div>
      </section>

      {/* Recent searches */}
      {!results && (
        <motion.div initial={{ opacity: 0 }} animate={{ opacity: 1 }} transition={{ delay: 0.15 }}>
          <p className="text-xs text-white/35 mb-2 flex items-center gap-1.5">
            <Clock size={11} /> Recent searches
          </p>
          <div className="flex flex-wrap gap-2">
            {recentSearches.map(s => (
              <button key={s} onClick={() => { setQuery(s); }} className="px-3 py-1.5 rounded-full bg-white/5 border border-white/8 text-xs text-white/55 hover:bg-white/8 hover:text-white/80 transition-colors">
                {s}
              </button>
            ))}
          </div>
        </motion.div>
      )}

      {results && results.length === 0 && !searching && !documentAnswer?.needs_clarification && <div className="card text-sm text-white/55">No relevant passages were found in your completed uploads. Try a more specific question or check that the document has finished processing.</div>}

      {/* Evidence-led answer */}
      {documentAnswer && !searching && (
        <motion.section
          className="card border border-emerald-400/20 bg-emerald-400/[0.04] space-y-4"
          initial={{ opacity: 0, y: 10 }}
          animate={{ opacity: 1, y: 0 }}
        >
          <div className="flex items-center justify-between gap-3">
            <div>
              <p className="text-xs font-semibold uppercase tracking-wider text-emerald-300">Answer from your documents</p>
              <h2 className="text-base font-semibold text-white mt-1">Evidence-led response</h2>
            </div>
            <span className="text-[10px] rounded-full border border-emerald-300/20 px-2 py-1 text-emerald-200">{documentAnswer.answer_type === 'generative' ? `AI synthesis · ${documentAnswer.answer_model ?? 'configured model'}` : documentAnswer.answer_type === 'no_evidence' ? 'No supporting evidence' : documentAnswer.answer_type === 'clarification' ? 'Needs a topic' : 'Extractive evidence · no LLM'}</span>
          </div>
          {documentAnswer.answer ? (
            <div className="space-y-3">
              {documentAnswer.answer.split(/\n\n/).map((paragraph, index) => (
                <p key={index} className="text-sm leading-7 text-white/80">{paragraph}</p>
              ))}
            </div>
          ) : (
            <p className="text-sm leading-6 text-amber-100/80">{documentAnswer.message}</p>
          )}
          {documentAnswer.evidence?.length > 0 && (
            <div className="border-t border-white/10 pt-3 space-y-3">
              <p className="text-xs font-semibold text-white/70">Evidence and source references</p>
              {documentAnswer.evidence.map((item, index) => (
                <div key={index} className="rounded-lg bg-black/10 p-3">
                  <p className="text-sm leading-6 text-white/75">{item.sentence}</p>
                  <p className="mt-2 text-[11px] text-emerald-200/80">{item.title}{item.page ? ` · Page ${item.page}` : ''}</p>
                </div>
              ))}
            </div>
          )}
        </motion.section>
      )}

      {/* Retrieved passages */}
      <AnimatePresence>
        {searching && (
          <div className="space-y-3">
            {[1,2,3].map(i => (
              <div key={i} className="card skeleton h-24" />
            ))}
          </div>
        )}
        {results && !searching && !documentAnswer?.needs_clarification && (
          <motion.div className="space-y-3" initial={{ opacity: 0 }} animate={{ opacity: 1 }}>
            <div className="flex items-center justify-between">
              <p className="text-xs text-white/40">{results.length} retrieved passages for {'\u201C'}<span className="text-white/70">{query}</span>{'\u201D'} &middot; {mode} search</p>
              <button className="btn-ghost btn text-xs gap-1.5 py-1.5">
                <Sliders size={12} /> Filters
              </button>
            </div>
            {comparisonQuery && (
              <div className={`rounded-xl border p-3 text-xs ${matchedSourceCount >= 2 ? 'border-emerald-400/20 bg-emerald-400/5 text-emerald-200' : 'border-amber-400/20 bg-amber-400/5 text-amber-100'}`}>
                {matchedSourceCount >= 2
                  ? `Comparison search found passages in ${matchedSourceCount} documents. Results are distributed across the matching sources so you can compare their explanations.`
                  : `Only ${matchedSourceCount} source matched this query. Upload and finish indexing at least one more relevant document to compare how different sources explain the same idea. Search will not invent a second source.`}
              </div>
            )}
            {results.map((r, i) => (
              <SearchResult key={r.id} result={r} delay={i * 0.06} />
            ))}
          </motion.div>
        )}
      </AnimatePresence>
    </div>
  )
}