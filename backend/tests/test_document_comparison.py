import pytest
from fastapi import HTTPException

from app.api.v1.enterprise_routes import SearchRequest
from app.api.v1.routes import research_answer


@pytest.mark.asyncio
async def test_comparison_rejects_documents_outside_completed_workspace(monkeypatch):
    monkeypatch.setattr(
        research_answer.demo_store,
        "list_documents",
        lambda workspace_id: [
            {"id": "doc-a", "status": "COMPLETED", "chunks_indexed": 3, "title": "A"}
        ],
    )

    request = research_answer.DocumentComparisonRequest(
        query="Compare the arguments",
        workspace_id="workspace-1",
        document_ids=["doc-a", "doc-b"],
    )
    with pytest.raises(HTTPException) as error:
        await research_answer.compare_documents(request, {"workspace_id": "workspace-1"})

    assert error.value.status_code == 422


@pytest.mark.asyncio
async def test_comparison_retrieves_each_selected_source_and_synthesizes_both(monkeypatch):
    docs = [
        {"id": "doc-a", "status": "COMPLETED", "chunks_indexed": 4, "title": "Book A"},
        {"id": "doc-b", "status": "COMPLETED", "chunks_indexed": 5, "title": "Report B"},
        {"id": "doc-c", "status": "COMPLETED", "chunks_indexed": 2, "title": "Unselected C"},
    ]
    monkeypatch.setattr(research_answer.demo_store, "list_documents", lambda workspace_id: docs)

    retrieved_ids = []

    async def fake_search(body, current_user):
        document_id = body.filters["document_ids"][0]
        retrieved_ids.append(document_id)
        return {
            "results": [{
                "id": document_id + "-chunk",
                "document_id": document_id,
                "title": next(doc["title"] for doc in docs if doc["id"] == document_id),
                "snippet": "A source passage with relevant evidence for comparison.",
                "page": 7,
                "score": 0.9,
            }]
        }

    async def fake_generate(query, passages):
        assert "Book A" in query or "Compare" in query
        assert {item["document_id"] for item in passages} == {"doc-a", "doc-b"}
        return "## Agreements\nBoth sources discuss the topic. [S1][S2]", "ok", "test-model"

    monkeypatch.setattr(research_answer, "unified_search", fake_search)
    monkeypatch.setattr(research_answer.remote_answer_service, "generate", fake_generate)

    request = research_answer.DocumentComparisonRequest(
        query="Compare their arguments",
        workspace_id="workspace-1",
        document_ids=["doc-a", "doc-b"],
    )
    result = await research_answer.compare_documents(request, {"workspace_id": "workspace-1"})

    assert retrieved_ids == ["doc-a", "doc-b"]
    assert result["matched_document_count"] == 2
    assert [source["document_id"] for source in result["sources"]] == ["doc-a", "doc-b"]
    assert result["answer_type"] == "generative"
    assert "[S1][S2]" in result["answer"]


@pytest.mark.asyncio
async def test_comparison_requires_evidence_from_two_sources(monkeypatch):
    docs = [
        {"id": "doc-a", "status": "COMPLETED", "chunks_indexed": 4, "title": "Book A"},
        {"id": "doc-b", "status": "COMPLETED", "chunks_indexed": 5, "title": "Report B"},
    ]
    monkeypatch.setattr(research_answer.demo_store, "list_documents", lambda workspace_id: docs)

    async def fake_search(body, current_user):
        if body.filters["document_ids"] == ["doc-a"]:
            return {"results": [{
                "id": "a1", "document_id": "doc-a", "title": "Book A",
                "snippet": "Relevant source passage for the comparison.", "page": 2, "score": 1.0,
            }]}
        return {"results": []}

    async def fail_generate(query, passages):
        raise AssertionError("Synthesis must not run with evidence from only one source")

    monkeypatch.setattr(research_answer, "unified_search", fake_search)
    monkeypatch.setattr(research_answer.remote_answer_service, "generate", fail_generate)

    request = research_answer.DocumentComparisonRequest(
        query="Compare the claims",
        workspace_id="workspace-1",
        document_ids=["doc-a", "doc-b"],
    )
    result = await research_answer.compare_documents(request, {"workspace_id": "workspace-1"})

    assert result["answer_type"] == "insufficient_evidence"
    assert result["matched_document_count"] == 1
