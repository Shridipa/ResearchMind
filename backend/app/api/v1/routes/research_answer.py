"""Research answer endpoints for the Knowledge Explorer."""
from __future__ import annotations

import re

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from app.auth.dependencies import get_current_user
from app.core.config import settings
from app.api.v1.enterprise_routes import DEMO_WORKSPACE_ID, SearchRequest, _answer_sentences, unified_search
from app.services.remote_answer_service import remote_answer_service, select_synthesis_passages
from app.services.demo_store import demo_store

router = APIRouter()


class ResearchAnswerRequest(SearchRequest):
    limit: int = Field(default=30, ge=1, le=100)


def _is_generic_prompt(query: str) -> bool:
    """Only clarify exact suggestion-chip prompts, never questions with a named subject."""
    normalized = re.sub(r"[^a-z0-9 ]+", " ", query.lower())
    normalized = " ".join(normalized.split())
    return normalized in {
        "explain this concept in simple terms",
        "where is this topic discussed",
        "compare how different documents explain this idea",
        "what evidence supports this statement",
        "summarise the key points about this topic",
        "summarize the key points about this topic",
        "find examples definitions or important facts about this subject",
    }


def _build_retrieval_queries(query: str) -> list[str]:
    """Expand broad document-analysis questions into focused evidence searches."""
    normalized = query.lower()
    broad_signals = (
        "main contributions", "main argument", "key points", "key concepts", "main ideas", "overview", "covered in my documents",
        "summarise", "summarize", "analyze", "analyse", "comprehensive",
        "methods", "datasets", "results", "limitations", "themes",
    )
    if not any(signal in normalized for signal in broad_signals):
        return [query]

    # Keep expansions document-neutral. Paper-specific terms such as datasets and
    # experiments often pollute retrieval for books, manuals, and narrative reports.
    facets = [
        "central argument purpose and key claims",
        "major themes key concepts recurring ideas and definitions",
        "important examples cases and evidence that explain each theme",
        "conclusions implications caveats and unanswered questions",
    ]
    return [query] + [f"{query} {facet}" for facet in facets]


def _citation_source_map(passages: list[dict]) -> list[dict]:
    """Map citation markers to the exact excerpts shown to the answer model."""
    sources = []
    for index, passage in enumerate(passages[:8], start=1):
        if not (passage.get("snippet") or "").strip():
            continue
        sources.append({
            "marker": f"[S{index}]",
            "document_id": passage.get("document_id"),
            "title": passage.get("title") or passage.get("file_name") or "Uploaded document",
            "page": passage.get("page"),
        })
    return sources


def _extractive_citations(evidence: list[dict]) -> tuple[str, list[dict]]:
    """Build an extractive answer whose citation key matches every quoted sentence."""
    lines = ["Key evidence retrieved from your uploaded documents:"]
    sources = []
    for item in evidence:
        marker = f"[S{len(sources) + 1}]"
        lines.append(f'• “{item["sentence"]}” {marker}')
        sources.append({
            "marker": marker,
            "document_id": item.get("document_id"),
            "title": item.get("title") or "Uploaded document",
            "page": item.get("page"),
        })
    return "\n\n".join(lines), sources


def _answer_provider_status() -> tuple[str, str, bool, bool]:
    provider = settings.answer_provider.strip().lower()
    if provider == "groq":
        model = settings.groq_model.strip()
        allowed = model in {"openai/gpt-oss-120b", "openai/gpt-oss-20b"}
        key_configured = bool(settings.groq_api_key)
    else:
        model = settings.openrouter_model.strip()
        allowed = model == "openrouter/free" or model.endswith(":free")
        key_configured = bool(settings.openrouter_api_key)
    enabled = bool(settings.enable_remote_answer_generation and key_configured and allowed)
    return provider, model, allowed, enabled


@router.get("/models", tags=["Research"])
async def research_model_status(current_user: dict = Depends(get_current_user)):
    """Expose active model configuration without revealing credentials."""
    provider, model, allowed, enabled = _answer_provider_status()
    hashing_active = settings.environment == "test" or settings.embedding_model.strip().lower() == "hashing"
    return {
        "embedding_model": "hashing (test/offline fallback)" if hashing_active else settings.embedding_model,
        "embedding_backend": "hashing" if hashing_active else "sentence-transformers",
        "keyword_retrieval": "BM25",
        "vector_index": "FAISS",
        "retrieval_fusion": "Reciprocal Rank Fusion (RRF)",
        "reranker": (
            f"Independent CrossEncoder · {settings.cross_encoder_model}"
            if settings.enable_cross_encoder_reranking
            else "RRF ranking (independent CrossEncoder disabled for low-memory deployment)"
        ),
        "cross_encoder_enabled": settings.enable_cross_encoder_reranking,
        "answer_generation": f"{provider.title()} instruction model" if enabled else "Extractive evidence mode",
        "answer_provider": provider,
        "answer_model": model if enabled else None,
        "remote_generation_enabled": enabled,
        "remote_generation_requires_opt_in": True,
        "remote_generation_free_model_only": True,
        "provider_key_configured": bool(
            settings.groq_api_key if provider == "groq" else settings.openrouter_api_key
        ),
        "local_summarization_models": [
            "sshleifer/distilbart-cnn-12-6",
            "google/pegasus-arxiv",
            "t5-small",
        ],
        "note": (
            "Remote synthesis requires explicit opt-in, a provider key, and an approved free-tier model. "
            "Groq supports openai/gpt-oss-120b and openai/gpt-oss-20b; OpenRouter supports "
            "openrouter/free or model IDs ending in :free. Otherwise the endpoint returns extracted evidence."
        ),
    }


@router.post("/answer", tags=["Research"])
async def research_answer(
    body: ResearchAnswerRequest,
    current_user: dict = Depends(get_current_user),
):
    query = body.query.strip()
    if not query:
        raise HTTPException(status_code=400, detail="Enter a research question.")

    workspace_id = body.workspace_id or current_user.get("workspace_id", DEMO_WORKSPACE_ID)
    if _is_generic_prompt(query):
        return {
            "query": query,
            "answer": "",
            "answer_type": "clarification",
            "needs_clarification": True,
            "message": "Add the actual subject to your question. For example: “How does investor psychology influence financial decision-making?”",
            "evidence": [],
            "passages": [],
            "matched_document_count": 0,
            "workspace_id": workspace_id,
            "answer_model": None,
        }

    merged_passages: dict[str, dict] = {}
    best_search_response: dict = {}
    for retrieval_query in _build_retrieval_queries(query):
        search_request = SearchRequest(
            query=retrieval_query,
            workspace_id=workspace_id,
            mode=body.mode,
            filters=body.filters,
            limit=min(body.limit, 40),
            offset=0,
        )
        result = await unified_search(search_request, current_user)
        if len(result.get("results", [])) > len(best_search_response.get("results", [])):
            best_search_response = result
        for rank, passage in enumerate(result.get("results", []), start=1):
            key = str(passage.get("id") or (
                passage.get("document_id"), passage.get("page"), passage.get("snippet")
            ))
            entry = merged_passages.get(key)
            if entry is None:
                entry = {**passage, "_fusion_score": 0.0}
                merged_passages[key] = entry
            # Reciprocal-rank fusion avoids comparing raw scores from different
            # query variants, whose score scales may not be directly comparable.
            entry["_fusion_score"] += 1.0 / (60 + rank)
            if float(passage.get("score") or 0) > float(entry.get("score") or 0):
                entry["score"] = passage.get("score")

    passages = sorted(
        merged_passages.values(),
        key=lambda item: item.get("_fusion_score", 0.0),
        reverse=True,
    )[:40]
    for passage in passages:
        passage.pop("_fusion_score", None)
    if not passages:
        return {
            "query": query,
            "answer": "",
            "answer_type": "no_evidence",
            "needs_clarification": False,
            "message": (
                "I couldn't find supporting passages in the documents currently indexed "
                "in this workspace. Check the document's processing status, then try a "
                "different wording or a more focused question."
            ),
            "evidence": [],
            "passages": [],
            "matched_document_count": 0,
            "workspace_id": workspace_id,
            "answer_model": None,
        }

    evidence = _answer_sentences(query, passages)
    # Search can return many passages from a highly ranked but unrelated source.
    # Select the most query-relevant excerpts before the 18-passage model limit.
    synthesis_passages = select_synthesis_passages(query, passages, limit=6)
    citation_sources = _citation_source_map(synthesis_passages)
    generated_answer, generation_message, actual_answer_model = await remote_answer_service.generate(
        query, synthesis_passages
    )
    if generated_answer:
        answer = generated_answer
        answer_type = "generative"
        answer_model = actual_answer_model
        message = generation_message
    else:
        answer, citation_sources = _extractive_citations(evidence)
        answer_type = "extractive"
        answer_model = None
        message = generation_message
        if evidence:
            message += " The response below is extracted evidence, not generated interpretation."

    return {
        "query": query,
        "answer": answer,
        "answer_type": answer_type,
        "needs_clarification": False,
        "message": message,
        "evidence": evidence,
        "citation_sources": citation_sources,
        "passages": passages,
        "matched_document_count": best_search_response.get("matched_document_count", 0),
        "comparison_requested": best_search_response.get("comparison_requested", False),
        "comparison_ready": best_search_response.get("comparison_ready", False),
        "workspace_id": workspace_id,
        "answer_model": answer_model,
        "generation_mode": answer_type,
    }


class DocumentComparisonRequest(BaseModel):
    """Compare only the explicitly selected, completed workspace documents."""
    query: str = Field(default="Compare the main arguments, evidence, methods, conclusions, and limitations.")
    workspace_id: str | None = None
    document_ids: list[str] = Field(min_length=2, max_length=8)
    mode: str = "hybrid"


@router.post("/compare", tags=["Research"])
async def compare_documents(
    body: DocumentComparisonRequest,
    current_user: dict = Depends(get_current_user),
):
    """Retrieve evidence independently per selected document, then compare it."""
    query = body.query.strip() or "Compare the main arguments, evidence, methods, conclusions, and limitations."
    workspace_id = body.workspace_id or current_user.get("workspace_id", DEMO_WORKSPACE_ID)
    selected_ids = list(dict.fromkeys(str(item) for item in body.document_ids if item))
    if len(selected_ids) < 2:
        raise HTTPException(status_code=422, detail="Select at least two different documents.")
    if len(selected_ids) > 8:
        raise HTTPException(status_code=422, detail="Compare up to eight documents at a time.")

    workspace_documents = demo_store.list_documents(workspace_id)
    available = {
        str(doc["id"]): doc for doc in workspace_documents
        if doc.get("status") == "COMPLETED" and doc.get("chunks_indexed", 0) > 0
    }
    unknown = [doc_id for doc_id in selected_ids if doc_id not in available]
    if unknown:
        raise HTTPException(
            status_code=422,
            detail="Every selected source must be a completed, indexed document in this workspace.",
        )

    per_source = []
    combined_passages = []
    for document_id in selected_ids:
        search_request = SearchRequest(
            query=query,
            workspace_id=workspace_id,
            mode=body.mode,
            filters={"document_ids": [document_id]},
            limit=12,
            offset=0,
        )
        result = await unified_search(search_request, current_user)
        source_passages = result.get("results", [])
        if source_passages:
            per_source.append({
                "document_id": document_id,
                "title": available[document_id].get("title") or available[document_id].get("file_name") or "Document",
                "passage_count": len(source_passages),
            })
            # Keep the remote synthesis context balanced across sources. The
            # answer service accepts at most 18 excerpts; two per selected source
            # guarantees representation for all eight allowed documents.
            combined_passages.extend(source_passages[:1])

    if len(per_source) < 2:
        return {
            "query": query,
            "answer": "",
            "answer_type": "insufficient_evidence",
            "message": "Relevant evidence was found in fewer than two selected documents. Try a broader comparison question or select other indexed sources.",
            "sources": per_source,
            "evidence": [],
            "passages": combined_passages,
            "matched_document_count": len(per_source),
            "workspace_id": workspace_id,
        }

    generated_answer, generation_message, answer_model = await remote_answer_service.generate(
        (
            "Compare the selected documents using the source excerpts only. "
            "Organize the response under: Overview; Shared ideas and agreements; "
            "Differences in emphasis, methods, scope, or conclusions; "
            "Contradictions (only when the sources make genuinely opposing claims); "
            "Unique contribution of each document; Evidence gaps. "
            "For every comparison claim cite evidence from each relevant document. "
            "Do not call differences contradictions unless the claims directly conflict. "
            "Do not infer a method, result, dataset, or limitation that is not in the excerpts. "
            "If evidence is insufficient for a category, say so.\n\nComparison question: " + query
        ),
        combined_passages,
    )
    evidence = _answer_sentences(query, combined_passages)
    citation_sources = _citation_source_map(combined_passages)
    if generated_answer:
        answer = generated_answer
        answer_type = "generative"
    else:
        answer = (
            "AI comparison synthesis is unavailable. The passages below are evidence retrieved "
            "independently from each selected document; they are not a generated comparison."
        )
        answer_type = "extractive"

    return {
        "query": query,
        "answer": answer,
        "answer_type": answer_type,
        "message": generation_message,
        "answer_model": answer_model,
        "sources": per_source,
        "evidence": evidence,
        "citation_sources": citation_sources,
        "passages": combined_passages,
        "matched_document_count": len(per_source),
        "workspace_id": workspace_id,
    }
