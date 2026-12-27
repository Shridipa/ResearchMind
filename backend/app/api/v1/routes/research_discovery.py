"""External scholarly discovery endpoint for Research Radar."""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
import httpx

from app.auth.dependencies import get_current_user
from app.services.research_discovery import discover_scholarly_works

router = APIRouter()


class ResearchDiscoveryRequest(BaseModel):
    query: str = Field(min_length=3, max_length=240)
    limit: int = Field(default=8, ge=1, le=10)


@router.post("/discover", tags=["Research"])
async def discover_research(
    body: ResearchDiscoveryRequest,
    current_user: dict = Depends(get_current_user),
):
    """Find external scholarly works; keep them separate from uploaded evidence."""
    query = body.query.strip()
    if len(query) < 3:
        raise HTTPException(status_code=422, detail="Enter at least three characters.")

    try:
        works = await discover_scholarly_works(query, limit=body.limit)
    except (httpx.HTTPError, ValueError) as exc:
        raise HTTPException(
            status_code=503,
            detail="External scholarly discovery is temporarily unavailable. Your uploaded-document search is unaffected.",
        ) from exc

    return {
        "query": query,
        "provider": "OpenAlex",
        "results": works,
        "result_count": len(works),
        "evidence_scope": "external_metadata",
        "message": "These are external scholarly records, not passages from your uploaded documents.",
    }
