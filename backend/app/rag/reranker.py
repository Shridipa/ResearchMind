"""Lightweight reranking without requiring the transformer stack at startup."""
from __future__ import annotations

from typing import Any, Optional

import numpy as np

from app.rag.chunking import DocumentChunk
from app.rag.embeddings import EmbeddingModel


class Reranker:
    """Rerank candidates with embeddings; load CrossEncoder only when explicitly enabled."""

    def __init__(
        self,
        embedder: EmbeddingModel,
        use_cross_encoder: bool = False,
        cross_encoder_model: str = "cross-encoder/ms-marco-MiniLM-L-6-v2",
    ) -> None:
        self.embedder = embedder
        self.use_cross_encoder = use_cross_encoder
        self.cross_encoder: Optional[Any] = None

        if use_cross_encoder:
            try:
                # Optional heavy dependency: do not import it for the free/lite profile.
                from sentence_transformers import CrossEncoder

                self.cross_encoder = CrossEncoder(cross_encoder_model)
            except Exception as exc:
                print(
                    "Warning: CrossEncoder unavailable; using embedding reranking: "
                    f"{exc}"
                )
                self.use_cross_encoder = False

    def rerank(
        self,
        query: str,
        candidates: list[tuple[DocumentChunk, float]],
        top_k: int = 5,
    ) -> list[tuple[DocumentChunk, float]]:
        if not candidates:
            return []
        if self.use_cross_encoder and self.cross_encoder is not None:
            return self._rerank_with_cross_encoder(query, candidates, top_k)
        return self._rerank_with_embeddings(query, candidates, top_k)

    def _rerank_with_embeddings(
        self,
        query: str,
        candidates: list[tuple[DocumentChunk, float]],
        top_k: int,
    ) -> list[tuple[DocumentChunk, float]]:
        query_vector = np.asarray(self.embedder.encode([query])[0], dtype=np.float32)
        texts = [chunk.text for chunk, _ in candidates]
        candidate_vectors = np.asarray(self.embedder.encode(texts), dtype=np.float32)

        query_norm = float(np.linalg.norm(query_vector))
        candidate_norms = np.linalg.norm(candidate_vectors, axis=1)
        denominator = candidate_norms * query_norm
        similarities = np.divide(
            candidate_vectors @ query_vector,
            denominator,
            out=np.zeros(len(candidates), dtype=np.float32),
            where=denominator > 0,
        )

        reranked = []
        for (chunk, original_score), similarity in zip(candidates, similarities):
            normalized_similarity = (float(similarity) + 1.0) / 2.0
            final_score = 0.7 * normalized_similarity + 0.3 * float(original_score)
            reranked.append((chunk, final_score))

        reranked.sort(key=lambda item: item[1], reverse=True)
        return reranked[:top_k]

    def _rerank_with_cross_encoder(
        self,
        query: str,
        candidates: list[tuple[DocumentChunk, float]],
        top_k: int,
    ) -> list[tuple[DocumentChunk, float]]:
        pairs = [[query, chunk.text] for chunk, _ in candidates]
        cross_scores = self.cross_encoder.predict(pairs)
        reranked = []
        for (chunk, original_score), cross_score in zip(candidates, cross_scores):
            final_score = 0.8 * float(cross_score) + 0.2 * float(original_score)
            reranked.append((chunk, final_score))
        reranked.sort(key=lambda item: item[1], reverse=True)
        return reranked[:top_k]
