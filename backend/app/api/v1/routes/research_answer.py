"""Research answer endpoints for the Knowledge Explorer."""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from pydantic import Field

from app.auth.dependencies import get_current_user
from app.core.config import settings
from app.api.v1.enterprise_routes import (
    DEMO_WORKSPACE_ID,
    SearchRequest,
    _answer_sentences,
    unified_search,
)
from app.services.remote_answer_service import remote_answer_service

router = APIRouter()


class ResearchAnswerRequest(SearchRequest):
    limit: int = Field(default=30, ge=1, le=100)


def _is_generic_prompt(query: str) -> bool:
    """Only clarify exact suggestion-chip prompts, never questions with a named subject."""
    import re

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


@router.get("/models", tags=["Research"])
async def research_model_status(current_user: dict = Depends(get_current_user)):
    """Expose the actual active model configuration without revealing credentials."""
    remote_enabled = bool(settings.enable_remote_answer_generation and settings.openrouter_api_key)
    configured_model = settings.openrouter_model.strip()
    configured_model_is_free = configured_model == "openrouter/free" or configured_model.endswith(":free")
    return {
        "embedding_model": settings.embedding_model,
        "keyword_retrieval": "BM25",
        "vector_index": "FAISS",
        "reranker": "Embedding cosine similarity (same embedding model)",
        "cross_encoder_enabled": False,
        "answer_generation": f"{provider.title()} instruction model" if remote_enabled else "Extractive evidence mode",
        "answer_provider": provider,\n        "answer_model": configured_model if remote_enabled else None,
        "remote_generation_enabled": remote_enabled and configured_model_is_free,
        "remote_generation_requires_opt_in": True,
        "remote_generation_free_model_only": True,\n        "provider_key_configured": provider_key_configured,
        "local_summarization_models": [
            "sshleifer/distilbart-cnn-12-6",
            "google/pegasus-arxiv",
            "t5-small",
        ],
        "note": (
            "The Knowledge Explorer answer endpoint uses a generative model only when "
            "remote generation is explicitly enabled, an API key is configured, and "
            "a supported free-tier model is selected. Groq supports openai/gpt-oss-120b and openai/gpt-oss-20b; "
            "OpenRouter supports openrouter/free or model IDs ending in :free. Otherwise it returns source-extractive evidence."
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

    search_request = SearchRequest(
        query=query,
        workspace_id=workspace_id,
        mode=body.mode,
        filters=body.filters,
        limit=body.limit,
        offset=0,
    )
    search_response = await unified_search(search_request, current_user)
    passages = search_response.get("results", [])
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
    generated_answer, generation_message, actual_answer_model = await remote_answer_service.generate(query, passages)
    if generated_answer:
        answer = generated_answer
        answer_type = "generative"
        answer_model = actual_answer_model
        message = generation_message
    else:
        # A deterministic fallback remains available even if remote inference is
        # disabled, rate-limited, or temporarily unavailable.
        if evidence:
            answer_lines = ["Key evidence retrieved from your uploaded documents:"]
            for item in evidence:
                citation = (
                    f'{item["title"]}, p. {item["page"]}'
                    if item.get("page")
                    else item["title"]
                )
                answer_lines.append(f'• “{item["sentence"]}” ({citation})')
            answer = "\n\n".join(answer_lines)
        else:
            answer = ""
        answer_type = "extractive"
        answer_model = None
        message = generation_message if not evidence else (
            generation_message + " The response below is extracted evidence, not generated interpretation."
        )

    return {
        "query": query,
        "answer": answer,
        "answer_type": answer_type,
        "needs_clarification": False,
        "message": message,
        "evidence": evidence,
        "passages": passages,
        "matched_document_count": search_response.get("matched_document_count", 0),
        "comparison_requested": search_response.get("comparison_requested", False),
        "comparison_ready": search_response.get("comparison_ready", False),
        "workspace_id": workspace_id,
        "answer_model": answer_model,
        "generation_mode": answer_type,
    }
