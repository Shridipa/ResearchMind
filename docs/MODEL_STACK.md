# ResearchMind model stack

This file describes what the application actually runs, separately from future model recommendations.

## Current retrieval models

| Role | Current implementation | Notes |
|---|---|---|
| Text embeddings | `sentence-transformers/all-MiniLM-L6-v2` | Local Sentence Transformers model; 384-dimensional embeddings. |
| Keyword retrieval | BM25 (`rank-bm25`) | Lexical ranking; not a neural model. |
| Vector search | FAISS | Similarity index over local embeddings; not an ML model. |
| Reranking | Cosine similarity using the same MiniLM embedding model | The configured CrossEncoder is currently disabled. |
| Local paper summarisation | `sshleifer/distilbart-cnn-12-6`, fallback `google/pegasus-arxiv`, then `t5-small` | Used by the legacy local summarisation service, not by the Knowledge Explorer answer endpoint. |

## Knowledge Explorer answer generation

The Knowledge Explorer now calls `POST /api/v1/research/answer`.

- By default, answer generation remains local and extractive. It retrieves source passages and attaches page-level evidence.
- A generative answer model is used only when the operator explicitly enables remote generation and supplies an OpenRouter API key.
- The remote model ID must end in `:free`. The service rejects a non-free model ID to avoid accidentally using a paid model.
- The configured default is `openrouter/free`, OpenRouter’s dynamic router for currently available free chat models. The actual underlying model can change between requests. Free endpoints are rate-limited and availability varies, so fallback to extractive evidence is intentional.
- The `GET /api/v1/research/models` endpoint reports the active configuration without exposing secrets.

### Explicit opt-in configuration

Set these environment variables on the backend only if you accept sending retrieved document excerpts to OpenRouter:

```env
ENABLE_REMOTE_ANSWER_GENERATION=true
OPENROUTER_API_KEY=your_openrouter_key
OPENROUTER_MODEL=openrouter/free
```

The default for `ENABLE_REMOTE_ANSWER_GENERATION` is `false`. Do not enable remote generation for confidential or sensitive documents until the provider's data handling terms have been reviewed. Free access is subject to provider availability and rate limits.

## Recommended next retrieval upgrade (not yet active)

- `BAAI/bge-m3` for multilingual dense/sparse retrieval.
- `BAAI/bge-reranker-v2-m3` for cross-encoder reranking.

These are recommendations, not the models currently deployed. Switching the embedding model changes the vector dimension and embedding space; it requires a full re-embedding/rebuild of the FAISS and BM25 indexes. Do not change the model name on an existing index without scheduling that migration.
