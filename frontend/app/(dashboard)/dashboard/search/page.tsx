'use client'
import { useEffect, useState } from 'react'
import { Search, FileText, Sliders, Clock, GitCompareArrows, Globe2, ExternalLink, BookOpen } from 'lucide-react'
import AnswerMarkdown from '@/components/search/AnswerMarkdown'
import { motion, AnimatePresence } from 'framer-motion'
import { useAppStore, DEMO_WORKSPACE_ID } from '@/store/appStore'
import { answerFromDocuments, compareDocuments, discoverExternalResearch, getDocuments, getResearchModelStatus, type DocumentAnswer, type DocumentComparison, type DocumentItem, type ExternalResearchWork, type ResearchModelStatus, type SearchResult } from '@/lib/enterprise-api'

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
  const [documents, setDocuments] = useState<DocumentItem[]>([])
  const [selectedDocumentIds, setSelectedDocumentIds] = useState<string[]>([])
  const [comparison, setComparison] = useState<DocumentComparison | null>(null)
  const [comparing, setComparing] = useState(false)
  const [discoveryResults, setDiscoveryResults] = useState<ExternalResearchWork[] | null>(null)
  const [discovering, setDiscovering] = useState(false)
  const matchedSourceCount = results
    ? new Set(results.map(result => result.document_id ?? result.file_name)).size
    : 0
  const comparisonQuery = /compare|comparison|contrast|differences between|similarities between/i.test(query)

  useEffect(() => {
    if (!accessToken) return
    let active = true
    getDocuments(accessToken, wsId)
      .then(res => {
        if (!active) return
        setDocuments(res.documents.filter(doc => doc.status === 'COMPLETED'))
      })
      .catch(() => { if (active) setDocuments([]) })
    return () => { active = false }
  }, [accessToken, wsId])

  const toggleDocument = (documentId: string) => {
    setSelectedDocumentIds(current =>
      current.includes(documentId)
        ? current.filter(id => id !== documentId)
        : current.length < 8 ? [...current, documentId] : current
    )
  }

  const handleCompare = async () => {
    if (!accessToken || selectedDocumentIds.length < 2) return
    setComparing(true)
    setComparison(null)
    try {
      const result = await compareDocuments(
        accessToken,
        query.trim() || 'Compare the main arguments, evidence, methods, conclusions, and limitations.',
        wsId,
        selectedDocumentIds,
        mode === 'keyword' ? 'bm25' : mode,
      )
      setComparison(result)
    } catch {
      addNotification({ type: 'error', title: 'Comparison Failed', message: 'Could not compare the selected documents. Please try again.' })
    } finally {
      setComparing(false)
    }
  }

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

  const handleDiscover = async () => {
    if (!accessToken || query.trim().length < 3) return
    setDiscovering(true)
    setDiscoveryResults(null)
    try {
      const response = await discoverExternalResearch(accessToken, query.trim(), 8)
      setDiscoveryResults(response.results)
      if (response.results.length === 0) addNotification({ type: 'info', title: 'No external papers found', message: 'Try a broader topic or different keywords.' })
    } catch {
      addNotification({ type: 'error', title: 'Research discovery unavailable', message: 'External scholarly search could not be reached. Your uploaded-document search is unaffected.' })
    } finally {
      setDiscovering(false)
    }
  }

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
            <p className="text-white/65"><span className="text-white/35">Fusion:</span> {modelStatus.retrieval_fusion}</p>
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

      <section className="card space-y-3">
        <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
          <div>
            <p className="flex items-center gap-2 text-xs font-semibold uppercase tracking-wider text-sky-300"><Globe2 size={14} /> Research Radar · External discovery</p>
            <p className="mt-1 text-xs leading-5 text-white/45">Find scholarly work beyond your uploads. External records stay separate from your document evidence and citations.</p>
          </div>
          <button onClick={handleDiscover} disabled={discovering || query.trim().length < 3} className="btn btn-primary shrink-0 px-4">
            <BookOpen size={14} /> {discovering ? 'Discovering…' : 'Find related research'}
          </button>
        </div>
        <p className="text-[10px] text-white/30">Powered by OpenAlex · Free public scholarly metadata · No extra API key required</p>
        {discovering && <p className="text-xs text-sky-200/70">Searching scholarly records…</p>}
        {discoveryResults && (
          <div className="space-y-3 border-t border-white/10 pt-3">
            <div className="flex items-center justify-between gap-2">
              <p className="text-xs font-semibold text-white/75">{discoveryResults.length} external scholarly records</p>
              <span className="rounded-full border border-sky-300/20 px-2 py-1 text-[10px] text-sky-200">External metadata · OpenAlex</span>
            </div>
            {discoveryResults.length === 0 ? <p className="text-xs text-white/45">No matching records were returned. Try broader terms.</p> : discoveryResults.map((work, index) => (
              <article key={work.id || work.doi || index} className="rounded-xl border border-white/8 bg-black/10 p-3">
                <div className="flex flex-wrap items-center gap-2 text-[10px] text-white/35">
                  <span>{work.year ?? 'Year unavailable'}</span>
                  {work.venue && <><span>·</span><span>{work.venue}</span></>}
                  {work.type && <><span>·</span><span className="capitalize">{work.type.replaceAll('_', ' ')}</span></>}
                </div>
                <h3 className="mt-1 text-sm font-semibold leading-5 text-white/90">{work.title}</h3>
                {work.authors.length > 0 && <p className="mt-1 text-[11px] text-white/45">{work.authors.join(', ')}</p>}
                {work.abstract && <p className="mt-2 text-xs leading-5 text-white/55 line-clamp-4">{work.abstract}</p>}
                <div className="mt-2 flex flex-wrap items-center gap-2">
                  <span className="rounded-full bg-white/5 px-2 py-1 text-[10px] text-white/45">{work.cited_by_count.toLocaleString()} citations</span>
                  {work.is_open_access && <span className="rounded-full bg-emerald-400/10 px-2 py-1 text-[10px] text-emerald-200">Open access</span>}
                  {work.topics.slice(0, 2).map(topic => <span key={topic} className="rounded-full bg-white/5 px-2 py-1 text-[10px] text-white/40">{topic}</span>)}
                </div>
                <div className="mt-3 flex flex-wrap gap-3 text-xs">
                  {work.open_access_url && <a href={work.open_access_url} target="_blank" rel="noreferrer" className="inline-flex items-center gap-1 text-emerald-200 hover:text-emerald-100"><BookOpen size={12} /> Read open-access version <ExternalLink size={10} /></a>}
                  {work.landing_page_url && <a href={work.landing_page_url} target="_blank" rel="noreferrer" className="inline-flex items-center gap-1 text-sky-200 hover:text-sky-100">Publisher / repository <ExternalLink size={10} /></a>}
                  {work.doi && <a href={work.doi} target="_blank" rel="noreferrer" className="inline-flex items-center gap-1 text-white/45 hover:text-white/75">DOI <ExternalLink size={10} /></a>}
                </div>
              </article>
            ))}
            <p className="text-[10px] leading-4 text-amber-100/50">Citation counts and metadata may be incomplete or change over time. They are discovery signals, not quality guarantees.</p>
          </div>
        )}
      </section>

      <section className="card space-y-3">
        <div className="flex items-center justify-between gap-3">
          <div>
            <p className="text-xs font-semibold uppercase tracking-wider text-emerald-300">Compare selected documents</p>
            <p className="mt-1 text-xs text-white/45">Choose 2–8 completed uploads. Evidence is retrieved separately from each source.</p>
          </div>
          <span className="text-xs text-white/45">{selectedDocumentIds.length}/8 selected</span>
        </div>
        {documents.length ? (
          <div className="grid gap-2 sm:grid-cols-2">
            {documents.map(doc => (
              <label key={doc.id} className="flex min-w-0 items-center gap-2 rounded-lg border border-white/8 bg-white/[0.025] p-2.5 text-xs text-white/70">
                <input type="checkbox" checked={selectedDocumentIds.includes(doc.id)} onChange={() => toggleDocument(doc.id)} disabled={!selectedDocumentIds.includes(doc.id) && selectedDocumentIds.length >= 8} className="accent-emerald-400" />
                <span className="truncate">{doc.title || doc.file_name}</span>
              </label>
            ))}
          </div>
        ) : (
          <p className="text-xs text-white/40">No completed documents are available to compare yet.</p>
        )}
        <div className="flex justify-end">
          <button onClick={handleCompare} disabled={comparing || selectedDocumentIds.length < 2 || !query.trim()} className="btn btn-primary px-4">
            <GitCompareArrows size={14} />
            {comparing ? 'Comparing…' : 'Compare documents'}
          </button>
        </div>
        {comparison && (
          <div className="space-y-3 border-t border-white/10 pt-3">
            <div className="flex items-center justify-between gap-2">
              <h3 className="text-sm font-semibold text-white">Document comparison</h3>
              <span className="text-[10px] text-emerald-200/80">
                {comparison.answer_type === 'generative' ? 'AI synthesis · ' + (comparison.answer_model || 'configured model') : comparison.answer_type === 'insufficient_evidence' ? 'Insufficient cross-source evidence' : 'Retrieved evidence only'}
              </span>
            </div>
            <div className="flex flex-wrap gap-2">
              {comparison.sources.map(source => (
                <span key={source.document_id} className="rounded-full border border-white/10 px-2.5 py-1 text-[10px] text-white/60">{source.title} · {source.passage_count} passages</span>
              ))}
            </div>
            {comparison.answer ? <AnswerMarkdown content={comparison.answer} /> : <p className="text-xs text-amber-100/80">{comparison.message}</p>}
            {comparison.citation_sources && comparison.citation_sources.length > 0 && (
              <div className="rounded-lg border border-emerald-300/10 bg-black/10 p-3">
                <p className="text-xs font-semibold text-white/70">Citation key</p>
                <div className="mt-2 grid gap-1.5 sm:grid-cols-2">
                  {comparison.citation_sources.map(source => (
                    <p key={source.marker} className="text-[11px] leading-5 text-white/55">
                      <span className="font-semibold text-emerald-200">{source.marker}</span> {source.title}{source.page ? ` · Page ${source.page}` : ''}
                    </p>
                  ))}
                </div>
              </div>
            )}
            {comparison.passages.length > 0 && (
              <div className="space-y-2">
                <p className="text-xs font-semibold text-white/70">Source evidence retrieved independently</p>
                {comparison.passages.map((passage, index) => (
                  <div key={passage.id || index} className="rounded-lg bg-black/10 p-3">
                    <p className="text-xs leading-5 text-white/70">{passage.snippet}</p>
                    <p className="mt-1.5 text-[10px] text-emerald-200/75">{passage.title}{passage.page ? ' · Page ' + passage.page : ''}</p>
                  </div>
                ))}
              </div>
            )}
          </div>
        )}
      </section>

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
            <AnswerMarkdown content={documentAnswer.answer} />
          ) : (
            <p className="text-sm leading-6 text-amber-100/80">{documentAnswer.message}</p>
          )}
          {documentAnswer.citation_sources && documentAnswer.citation_sources.length > 0 && (
            <div className="rounded-lg border border-emerald-300/10 bg-black/10 p-3">
              <p className="text-xs font-semibold text-white/70">Citation key</p>
              <div className="mt-2 grid gap-1.5 sm:grid-cols-2">
                {documentAnswer.citation_sources.map(source => (
                  <p key={source.marker} className="text-[11px] leading-5 text-white/55">
                    <span className="font-semibold text-emerald-200">{source.marker}</span> {source.title}{source.page ? ` · Page ${source.page}` : ''}
                  </p>
                ))}
              </div>
            </div>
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