from app.rag.chunking import DocumentChunk
from app.rag.hybrid_retriever import reciprocal_rank_fusion
from app.rag.retrieval_evaluation import (
    evaluate_retrieval,
    ndcg_at_k,
    recall_at_k,
    reciprocal_rank,
)
from app.rag.reranker import Reranker


def _chunk(chunk_id: str) -> DocumentChunk:
    return DocumentChunk(
        chunk_id=chunk_id,
        paper_id="doc-1",
        title="Test document",
        page=1,
        text=f"Passage {chunk_id}",
    )


def test_rrf_combines_independent_rankings_without_duplicate_chunks():
    a, b, c = _chunk("a"), _chunk("b"), _chunk("c")
    fused = reciprocal_rank_fusion(
        [(a, 0.9), (b, 0.8)],
        [(b, 12.0), (c, 10.0)],
        semantic_weight=0.65,
        bm25_weight=0.35,
    )

    ids = [row[0].chunk_id for row in fused]
    assert len(ids) == len(set(ids)) == 3
    assert ids[0] == "a"
    assert 0.0 < fused[0][1] <= 1.0
    assert next(row for row in fused if row[0].chunk_id == "b")[3] == 12.0


def test_rrf_keeps_bm25_only_candidates_above_legacy_evidence_threshold():
    chunk = _chunk("bm25-only")
    fused = reciprocal_rank_fusion([], [(chunk, 100.0)])
    assert fused[0][1] > 0.45


def test_rrf_is_not_sensitive_to_raw_bm25_score_scale():
    a, b = _chunk("a"), _chunk("b")
    first = reciprocal_rank_fusion([(a, 0.9), (b, 0.8)], [(b, 1000.0), (a, 1.0)])
    second = reciprocal_rank_fusion([(a, 0.9), (b, 0.8)], [(b, 1.0), (a, 0.001)])
    assert [x[0].chunk_id for x in first] == [x[0].chunk_id for x in second]


def test_disabled_cross_encoder_preserves_fused_ranking():
    reranker = Reranker(use_cross_encoder=False)
    candidates = [(_chunk("first"), 0.9), (_chunk("second"), 0.4)]
    assert [x[0].chunk_id for x in reranker.rerank("query", candidates, 2)] == [
        "first", "second"
    ]
    assert reranker.is_enabled is False


def test_retrieval_metrics_are_calculated_against_relevance_labels():
    ranked = ["irrelevant", "relevant-b", "relevant-a"]
    relevant = {"relevant-a", "relevant-b"}
    assert recall_at_k(ranked, relevant, 3) == 1.0
    assert reciprocal_rank(ranked, relevant) == 0.5
    assert 0.0 < ndcg_at_k(ranked, relevant, 3) <= 1.0

    report = evaluate_retrieval(
        {"q1": ranked, "q2": ["x", "y"]},
        {"q1": relevant, "q2": {"y"}},
        k=3,
    )
    assert report["query_count"] == 2
    assert report["recall@3"] == 1.0
    assert 0.0 < report["mrr"] <= 1.0
    assert 0.0 < report["ndcg@3"] <= 1.0


def test_retrieval_metrics_handle_empty_relevance_sets():
    assert recall_at_k(["a"], set(), 5) == 0.0
    assert reciprocal_rank(["a"], set()) == 0.0
    assert evaluate_retrieval({"q": ["a"]}, {"q": set()}, 5)["query_count"] == 0
