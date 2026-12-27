"""Research answer endpoints for the Knowledge Explorer."""
from __future__ import annotations

import re

from fastapi import APIRouter, Depends, HTTPException
from pydantic import Field

from app.auth.dependencies import get_current_user
from app.core.config import settings
from app.api.v1.enterprise_routes import DEMO_WORKSPACE_ID, SearchRequest, _answer_sentences, unified_search
from app.services.remote_answer_service import remote_answer_service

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
        "main contributions", "main argument", "key points", "overview",
        "summarise", "summarize", "analyze", "analyse", "comprehensive",
        "methods", "datasets", "results", "limitations", "themes",
    )
    if not any(signal in normalized for signal in broad_signals):
        return [query]

    # Keep expansions document-neutral. Paper-specific terms such as datasets and
    # experiments often pollute retrieval for books, manuals, and narrative reports.
    facets = [
        "central argument thesis purpose and key claims",
        "major themes key concepts and recurring ideas",
        "examples case studies events and supporting evidence",
        "conclusions implications caveats and unanswered questions",
    ]
    return [query] + [f"{query} {facet}" for facet in facets]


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
    return {
        "embedding_model": settings.embedding_model,
        "keyword_retrieval": "BM25",
        "vector_index": "FAISS",
        "reranker": "Embedding cosine similarity (same embedding model)",
        "cross_encoder_enabled": False,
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
    generated_answer, generation_message, actual_answer_model = await remote_answer_service.generate(
        query, passages
    )
    if generated_answer:
        answer = generated_answer
        answer_type = "generative"
        answer_model = actual_answer_model
        message = generation_message
    else:
        answer_lines = ["Key evidence retrieved from your uploaded documents:"]
        for item in evidence:
            citation = (
                f'{item["title"]}, p. {item["page"]}'
                if item.get("page") else item["title"]
            )
            answer_lines.append(f'• “{item["sentence"]}” ({citation})')
        answer = "\n\n".join(answer_lines) if evidence else ""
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
        "passages": passages,
        "matched_document_count": best_search_response.get("matched_document_count", 0),
        "comparison_requested": best_search_response.get("comparison_requested", False),
        "comparison_ready": best_search_response.get("comparison_ready", False),
        "workspace_id": workspace_id,
        "answer_model": answer_model,
        "generation_mode": answer_type,
    }
