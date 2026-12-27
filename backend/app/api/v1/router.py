import logging
import os

from fastapi import APIRouter

from app.api.v1.enterprise_routes import router as enterprise_router
from app.api.v1.routes import research_answer, research_discovery

logger = logging.getLogger(__name__)
api_router = APIRouter()

# The free Render instance has 512 MiB RAM. Keep the legacy ML endpoints
# out of its startup import path; they require the optional transformer stack.
if os.getenv("RESEARCHMIND_LITE_MODE", "false").lower() != "true":
    try:
        from app.api.v1.routes import benchmarks, chat, compare, flashcards, papers, literature

        api_router.include_router(papers.router, prefix="/papers", tags=["papers"])
        api_router.include_router(benchmarks.router, prefix="/benchmarks", tags=["benchmarks"])
        api_router.include_router(chat.router, prefix="/chat", tags=["chat"])
        api_router.include_router(flashcards.router, prefix="/flashcards", tags=["flashcards"])
        api_router.include_router(compare.router, prefix="/compare", tags=["compare"])
        api_router.include_router(literature.router, prefix="/literature-review", tags=["literature"])
    except ImportError as exc:
        logger.warning("Legacy RAG routes disabled (ML dependencies unavailable): %s", exc)
else:
    logger.info("Lite deployment: optional legacy ML routes are disabled")

api_router.include_router(enterprise_router, tags=["Enterprise"])
api_router.include_router(research_answer.router, prefix="/research", tags=["Research"])\napi_router.include_router(research_discovery.router, prefix="/research", tags=["Research"])
