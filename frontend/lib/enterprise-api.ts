const API_BASE = process.env.NEXT_PUBLIC_API_BASE_URL ?? 'https://researchmind-api-wzyn.onrender.com'

export type AuthUser = {
  id: string
  email: string
  firstName: string
  lastName: string
  role: string
  workspaceId: string
}

export type TokenResponse = {
  access_token: string
  refresh_token: string
  token_type: string
  user?: AuthUser
}

async function apiFetch<T>(path: string, options: RequestInit = {}, token?: string | null): Promise<T> {
  const headers: Record<string, string> = {
    ...(options.headers as Record<string, string> ?? {}),
  }
  if (!(options.body instanceof FormData)) {
    headers['Content-Type'] = headers['Content-Type'] ?? 'application/json'
  }
  if (token) headers['Authorization'] = `Bearer ${token}`

  const res = await fetch(`${API_BASE}/api/v1${path}`, { ...options, headers })
  if (!res.ok) {
    const text = await res.text()
    throw new Error(text || res.statusText)
  }
  return res.json()
}

export async function demoLogin(): Promise<TokenResponse> {
  return apiFetch<TokenResponse>('/auth/demo-login', { method: 'POST' })
}

export async function login(email: string, password: string): Promise<TokenResponse> {
  const body = new URLSearchParams({ username: email, password })
  const res = await fetch(`${API_BASE}/api/v1/auth/login`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/x-www-form-urlencoded' },
    body,
  })
  if (!res.ok) throw new Error('Login failed')
  return res.json()
}

export async function logout(token: string): Promise<void> {
  await apiFetch('/auth/logout', { method: 'POST' }, token)
}

export async function getDashboardMetrics(token: string) {
  return apiFetch<Record<string, unknown>>('/dashboard/metrics', {}, token)
}

export async function getDashboardActivity(token: string) {
  return apiFetch<{ chart: Array<{ time: string; docs: number; research: number }>; recent: ActivityItem[] }>(
    '/dashboard/activity', {}, token
  )
}

export async function getDashboardJobs(token: string) {
  return apiFetch<{ jobs: IngestionJob[]; total: number }>('/dashboard/jobs', {}, token)
}

export async function getSystemActivity(token: string) {
  return apiFetch<{ events: ActivityItem[] }>('/dashboard/system-activity', {}, token)
}

export async function getWorkspace(token: string, workspaceId: string) {
  return apiFetch(`/workspaces/${workspaceId}`, {}, token)
}

export async function getDocuments(token: string, workspaceId: string) {
  return apiFetch<{ documents: DocumentItem[]; total: number }>(`/workspaces/${workspaceId}/documents`, {}, token)
}

export async function uploadDocument(token: string, workspaceId: string, file: File) {
  const form = new FormData()
  form.append('file', file)
  return apiFetch<{ job_id: string; document_id: string; file_name: string }>(
    `/workspaces/${workspaceId}/documents`,
    { method: 'POST', body: form },
    token,
  )
}

export async function deleteDocument(token: string, workspaceId: string, documentId: string) {
  return apiFetch(`/workspaces/${workspaceId}/documents/${documentId}`, { method: 'DELETE' }, token)
}

export async function retryJob(token: string, jobId: string) {
  return apiFetch(`/ingestion-jobs/${jobId}/retry`, { method: 'POST' }, token)
}

export async function search(token: string, query: string, workspaceId: string, mode: 'hybrid' | 'semantic' | 'bm25' = 'hybrid') {
  return apiFetch<{ results: SearchResult[]; total: number }>(
    '/search',
    { method: 'POST', body: JSON.stringify({ query, workspace_id: workspaceId, mode }) },
    token,
  )
}

export type AnswerEvidence = {
  sentence: string
  document_id?: string
  title: string
  page?: number
  snippet?: string
  score?: number
  matched_terms?: string[]
}

export type CitationSource = {
  marker: string
  document_id?: string | null
  title: string
  page?: number | null
}

export type DocumentAnswer = {
  query: string
  answer: string
  answer_type: 'extractive' | 'generative' | 'clarification' | 'no_evidence' | string
  answer_model?: string | null
  generation_mode?: string
  message: string
  needs_clarification?: boolean
  evidence: AnswerEvidence[]
  citation_sources?: CitationSource[]
  passages: SearchResult[]
  matched_document_count: number
  comparison_requested?: boolean
  comparison_ready?: boolean
}

export async function answerFromDocuments(
  token: string,
  query: string,
  workspaceId: string,
  mode: 'hybrid' | 'semantic' | 'bm25' = 'hybrid',
) {
  return apiFetch<DocumentAnswer>(
    '/research/answer',
    { method: 'POST', body: JSON.stringify({ query, workspace_id: workspaceId, mode, limit: 30 }) },
    token,
  )
}

export type ResearchModelStatus = {
  embedding_model: string
  embedding_backend: string
  retrieval_fusion: string
  keyword_retrieval: string
  vector_index: string
  reranker: string
  cross_encoder_enabled: boolean
  answer_generation: string
  answer_model?: string | null
  remote_generation_enabled: boolean
  remote_generation_requires_opt_in: boolean
  remote_generation_free_model_only: boolean
  local_summarization_models: string[]
  note: string
}

export async function getResearchModelStatus(token: string) {
  return apiFetch<ResearchModelStatus>('/research/models', {}, token)
}

export async function startResearch(token: string, query: string, workspaceId: string) {
  return apiFetch<{ job_id: string; status: string }>(
    '/research/start',
    { method: 'POST', body: JSON.stringify({ query, workspace_id: workspaceId }) },
    token,
  )
}

export type ActivityItem = {
  id: string
  action: string
  message: string
  user: string
  timestamp: string
}

export type IngestionJob = {
  id: string
  document_id: string
  workspace_id: string
  document_name: string
  status: string
  progress: number
  error_message?: string | null
  created_at?: string
}

export type DocumentItem = {
  id: string
  title: string
  file_name: string
  file_type: string
  status: string
  progress: number
  uploaded_by: string
  uploaded_at: string
  versions?: Array<{ version: number; created_at: string; author: string; summary: string }>
}

export type SearchResult = {
  id: string
  document_id?: string
  title: string
  file_name: string
  score: number
  type: string
  snippet?: string
  page?: number
}


export type DocumentComparison = {
  query: string
  answer: string
  answer_type: 'generative' | 'extractive' | 'insufficient_evidence' | string
  message: string
  answer_model?: string | null
  sources: Array<{ document_id: string; title: string; passage_count: number }>
  evidence: AnswerEvidence[]
  citation_sources?: CitationSource[]
  passages: SearchResult[]
  matched_document_count: number
}

export async function compareDocuments(
  token: string,
  query: string,
  workspaceId: string,
  documentIds: string[],
  mode: 'hybrid' | 'semantic' | 'bm25' = 'hybrid',
) {
  return apiFetch<DocumentComparison>(
    '/research/compare',
    {
      method: 'POST',
      body: JSON.stringify({
        query,
        workspace_id: workspaceId,
        document_ids: documentIds,
        mode,
      }),
    },
    token,
  )
}

export type ExternalResearchWork = {
  id: string | null
  title: string
  year?: number | null
  publication_date?: string | null
  authors: string[]
  abstract?: string | null
  doi?: string | null
  type?: string | null
  cited_by_count: number
  is_open_access: boolean
  open_access_url?: string | null
  landing_page_url?: string | null
  venue?: string | null
  topics: string[]
  provider: 'OpenAlex'
}

export type ResearchDiscoveryResponse = {
  query: string
  provider: string
  results: ExternalResearchWork[]
  result_count: number
  evidence_scope: 'external_metadata'
  message: string
}

export async function discoverExternalResearch(
  token: string,
  query: string,
  limit = 8,
) {
  return apiFetch<ResearchDiscoveryResponse>(
    '/research/discover',
    { method: 'POST', body: JSON.stringify({ query, limit }) },
    token,
  )
}
