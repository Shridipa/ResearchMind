"""Hybrid retrieval with rank-based fusion and optional independent reranking."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Optional

from app.rag.bm25_index import BM25Index
from app.rag.chunking import DocumentChunk
from app.rag.embeddings import EmbeddingModel
from app.rag.reranker import Reranker
from app.rag.vector_store import FaissVectorStore


@dataclass
class RetrievalStats:
    semantic_score: float
    bm25_score: float
    final_score: float
    retrieval_mode: str = "hybrid_rrf"


def reciprocal_rank_fusion(
    semantic_results: list[tuple[DocumentChunk, float]],
    bm25_results: list[tuple[DocumentChunk, float]],
    *,
    semantic_weight: float = 0.65,
    bm25_weight: float = 0.35,
    rank_constant: int = 60,
) -> list[tuple[DocumentChunk, float, float, float]]:
    """Fuse ranked lists without comparing incomparable raw score scales.

    Returns (chunk, normalized_rrf_score, semantic_score, bm25_score).
    The normalized score is 1.0 when a chunk ranks first in both lists.
    """
    merged: dict[str, dict] = {}

    for rank, (chunk, score) in enumerate(semantic_results, start=1):
        item = merged.setdefault(
            chunk.chunk_id,
            {"chunk": chunk, "semantic": 0.0, "bm25": 0.0, "rrf": 0.0},
        )
        item["semantic"] = float(score)
        item["rrf"] += semantic_weight / (rank_constant + rank)

    for rank, (chunk, score) in enumerate(bm25_results, start=1):
        item = merged.setdefault(
            chunk.chunk_id,
            {"chunk": chunk, "semantic": 0.0, "bm25": 0.0, "rrf": 0.0},
        )
        item["bm25"] = float(score)
        item["rrf"] += bm25_weight / (rank_constant + rank)

    ideal_score = max(semantic_weight, bm25_weight) / (rank_constant + 1)
    fused = [
        (
            item["chunk"],
            min(item["rrf"] / ideal_score, 1.0),
            item["semantic"],
            item["bm25"],
        )
        for item in merged.values()
    ]
    fused.sort(key=lambda row: row[1], reverse=True)
    return fused


class HybridRetriever:
    """Combine dense and sparse candidate rankings using reciprocal-rank fusion."""

    def __init__(
        self,
        embedder: EmbeddingModel,
        vector_store: FaissVectorStore,
        bm25_index: BM25Index,
        reranker: Optional[Reranker] = None,
        semantic_weight: float = 0.65,
        bm25_weight: float = 0.35,
        use_reranking: bool = True,
    ) -> None:
        if semantic_weight < 0 or bm25_weight < 0 or semantic_weight + bm25_weight <= 0:
            raise ValueError("Retrieval weights must be non-negative and sum to more than zero.")
        total = semantic_weight + bm25_weight
        self.embedder = embedder
        self.vector_store = vector_store
        self.bm25_index = bm25_index
        self.reranker = reranker
        self.semantic_weight = semantic_weight / total
        self.bm25_weight = bm25_weight / total
        self.use_reranking = use_reranking

    def retrieve(
        self,
        query: str,
        top_k: int = 5,
        paper_ids: Optional[list[str]] = None,
        retrieval_mode: str = "hybrid",
    ) -> list[tuple[DocumentChunk, float, RetrievalStats]]:
        if top_k <= 0:
            return []
        if retrieval_mode == "semantic":
            return self._retrieve_semantic(query, top_k, paper_ids)
        if retrieval_mode == "bm25":
            return self._retrieve_bm25(query, top_k, paper_ids)
        return self._retrieve_hybrid(query, top_k, paper_ids)

    def _retrieve_semantic(self, query, top_k, paper_ids):
        results = self.vector_store.search(self.embedder.encode([query]), top_k, paper_ids)
        return [
            (chunk, score, RetrievalStats(float(score), 0.0, float(score), "semantic"))
            for chunk, score in results
        ]

    def _retrieve_bm25(self, query, top_k, paper_ids):
        results = self.bm25_index.search(query, top_k, paper_ids)
        output = []
        for chunk, score in results:
            normalized = min(max(float(score) / 10.0, 0.0), 1.0)
            output.append((chunk, normalized, RetrievalStats(0.0, normalized, normalized, "bm25")))
        return output

    def _retrieve_hybrid(self, query, top_k, paper_ids):
        candidate_k = max(top_k * 3, top_k)
        semantic_results = self.vector_store.search(
            self.embedder.encode([query]), candidate_k, paper_ids
        )
        bm25_results = self.bm25_index.search(query, candidate_k, paper_ids)
        fused = reciprocal_rank_fusion(
            semantic_results,
            bm25_results,
            semantic_weight=self.semantic_weight,
            bm25_weight=self.bm25_weight,
        )

        if self.use_reranking and self.reranker:
            reranked = self.reranker.rerank(
                query, [(chunk, score) for chunk, score, _, _ in fused], top_k
            )
            original = {chunk.chunk_id: (semantic, bm25) for chunk, _, semantic, bm25 in fused}
            mode = "hybrid_cross_encoder" if self.reranker.is_enabled else "hybrid_rrf"
            return [
                (
                    chunk,
                    score,
                    RetrievalStats(
                        original[chunk.chunk_id][0],
                        original[chunk.chunk_id][1],
                        float(score),
                        mode,
                    ),
                )
                for chunk, score in reranked
            ]

        return [
            (chunk, score, RetrievalStats(semantic, bm25, score, "hybrid_rrf"))
            for chunk, score, semantic, bm25 in fused[:top_k]
        ]
