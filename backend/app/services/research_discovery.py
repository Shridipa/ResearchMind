"""External scholarly discovery powered by the OpenAlex public API.

This service returns bibliographic metadata only. It never mixes external
records into the user's uploaded-document evidence or answer citations.
"""
from __future__ import annotations

from typing import Any

import httpx

OPENALEX_API = "https://api.openalex.org/works"
OPENALEX_FIELDS = ",".join(
    [
        "id", "doi", "title", "publication_year", "publication_date",
        "authorships", "cited_by_count", "open_access", "primary_location",
        "type", "abstract_inverted_index", "topics",
    ]
)


def reconstruct_abstract(inverted_index: dict[str, list[int]] | None) -> str | None:
    """Rebuild OpenAlex's inverted-index abstract into readable text."""
    if not inverted_index:
        return None
    positioned: list[tuple[int, str]] = []
    for word, positions in inverted_index.items():
        for position in positions:
            if isinstance(position, int) and position >= 0:
                positioned.append((position, word))
    if not positioned:
        return None
    positioned.sort(key=lambda item: item[0])
    return " ".join(word for _, word in positioned)


def normalize_openalex_work(work: dict[str, Any]) -> dict[str, Any] | None:
    """Convert an OpenAlex work into a stable, source-labelled UI record."""
    title = (work.get("title") or "").strip()
    if not title:
        return None

    authors = []
    for authorship in work.get("authorships") or []:
        author = (authorship.get("author") or {}).get("display_name")
        if author:
            authors.append(author)

    open_access = work.get("open_access") or {}
    location = work.get("primary_location") or {}
    source = location.get("source") or {}
    topics = [
        topic.get("display_name")
        for topic in (work.get("topics") or [])[:3]
        if topic.get("display_name")
    ]

    return {
        "id": work.get("id"),
        "title": title,
        "year": work.get("publication_year"),
        "publication_date": work.get("publication_date"),
        "authors": authors[:6],
        "abstract": reconstruct_abstract(work.get("abstract_inverted_index")),
        "doi": work.get("doi"),
        "type": work.get("type"),
        "cited_by_count": work.get("cited_by_count") or 0,
        "is_open_access": bool(open_access.get("is_oa")),
        "open_access_url": open_access.get("oa_url"),
        "landing_page_url": location.get("landing_page_url"),
        "venue": source.get("display_name"),
        "topics": topics,
        "provider": "OpenAlex",
    }


async def discover_scholarly_works(query: str, limit: int = 8) -> list[dict[str, Any]]:
    """Search OpenAlex; return metadata without claiming it is uploaded evidence."""
    params = {
        "search": query,
        "per_page": limit,
        "select": OPENALEX_FIELDS,
        "sort": "relevance_score:desc",
    }
    headers = {"User-Agent": "ResearchMind/2.0 (scholarly-discovery)"}
    async with httpx.AsyncClient(timeout=httpx.Timeout(15.0), headers=headers) as client:
        response = await client.get(OPENALEX_API, params=params)
        response.raise_for_status()
        payload = response.json()

    records = []
    for work in payload.get("results") or []:
        normalized = normalize_openalex_work(work)
        if normalized:
            records.append(normalized)
    return records
