# ResearchMind model stack

This document distinguishes active configuration from future recommendations.

## Knowledge Explorer retrieval

- Keyword retrieval: BM25.
- Vector index: FAISS.
- Text embeddings: configured by `EMBEDDING_MODEL`; the production status endpoint reports the actual configured value.
- Current reranking: cosine similarity using the same embedding model. Cross-encoder reranking is not yet enabled.

## Adaptive answer synthesis

The Knowledge Explorer uses `POST /api/v1/research/answer`.

- Broad document-analysis questions are expanded into focused retrieval facets (thesis, themes, supporting evidence, methods/data, findings/limitations). Results are deduplicated and ranked before answer synthesis.
- The synthesis prompt adapts to books, research papers, reports, manuals, and notes. It does not force books to have datasets or experimental results.
- Claims must cite retrieved source markers. Missing evidence, OCR damage, contradictions, and unsupported claims must be disclosed.
- If remote generation is unavailable, the endpoint falls back to source-extractive evidence.

## Remote provider configuration (opt-in)

Remote generation is disabled by default. Set `ENABLE_REMOTE_ANSWER_GENERATION=true` only when you accept sending retrieved excerpts to the chosen provider.

### Groq (recommended starting option)

Groq exposes an OpenAI-compatible chat completions endpoint. Use:

```env
ENABLE_REMOTE_ANSWER_GENERATION=true
ANSWER_PROVIDER=groq
GROQ_API_KEY=your_groq_key
GROQ_MODEL=openai/gpt-oss-120b
```

The service permits only `openai/gpt-oss-120b` and `openai/gpt-oss-20b` for this free-tier configuration. Groq's free plan currently documents rate limits of 10 requests/minute and 100 requests/day for these models; exact account limits can change and are visible in the Groq console. A free-tier limit returns an error and ResearchMind falls back to extracted evidence. Do not upgrade the Groq account to a paid plan if you require a hard no-cost setup.

### OpenRouter alternative

```env
ENABLE_REMOTE_ANSWER_GENERATION=true
ANSWER_PROVIDER=openrouter
OPENROUTER_API_KEY=your_openrouter_key
OPENROUTER_MODEL=openrouter/free
```

OpenRouter free variants are rate-limited (currently 20 requests/minute and 50/day on accounts below its purchased-credit threshold). The `:free` model suffix is required except for its `openrouter/free` router.

### Privacy and security

- Store provider keys only in Render backend environment variables. Never expose them in Vercel frontend variables or browser code.
- Do not enable remote generation for confidential documents unless you have reviewed the provider's data handling terms.
- The default remains disabled. No key is required for local retrieval or extractive evidence.
- Never place a real API key in GitHub, source code, logs, or chat messages.

## Future retrieval upgrade (not active)

`BAAI/bge-m3` and `BAAI/bge-reranker-v2-m3` are candidates for multilingual retrieval and reranking. Changing embeddings requires a full index rebuild; do not change the model on an existing FAISS index without re-embedding all chunks.
