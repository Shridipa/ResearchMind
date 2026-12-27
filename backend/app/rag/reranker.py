"""Independent cross-encoder reranking, optional for memory-constrained deployments."""
from __future__ import annotations

import math
from typing import Any, Optional

from app.rag.chunking import DocumentChunk
from app.rag.embeddings import EmbeddingModel


class Reranker:
    """Use a query-document CrossEncoder when enabled; otherwise preserve RRF order.

    The fallback deliberately does not re-embed candidates with the retrieval
    embedder: doing so would repeat the same signal rather than independently
    rerank the candidates.
    """

    def __init__(
        self,
        embedder: EmbeddingModel | None = None,
        use_cross_encoder: bool = False,
        cross_encoder_model: str = "cross-encoder/ms-marco-MiniLM-L-6-v2",
    ) -> None:
        self.use_cross_encoder = use_cross_encoder
        self.cross_encoder_model = cross_encoder_model
        self.cross_encoder: Optional[Any] = None
        if use_cross_encoder:
            try:
                from sentence_transformers import CrossEncoder
                self.cross_encoder = CrossEncoder(cross_encoder_model, device="cpu")
            except Exception as exc:
                # Keep the service available if the optional model cannot load.
                print(f"Warning: CrossEncoder unavailable; preserving RRF order: {exc}")
                self.use_cross_encoder = False

    @property
    def is_enabled(self) -> bool:
        return self.use_cross_encoder and self.cross_encoder is not None

    def rerank(
        self,
        query: str,
        candidates: list[tuple[DocumentChunk, float]],
        top_k: int = 5,
    ) -> list[tuple[DocumentChunk, float]]:
        if not candidates or top_k <= 0:
            return []
        if not self.is_enabled:
            return sorted(candidates, key=lambda item: item[1], reverse=True)[:top_k]

        pairs = [[query, chunk.text] for chunk, _ in candidates]
        scores = self.cross_encoder.predict(pairs)
        reranked = []
        for (chunk, original_score), raw_score in zip(candidates, scores):
            # CrossEncoder outputs logits. Convert them to a bounded probability-like
            # score before combining with normalized RRF scores.
            raw = max(min(float(raw_score), 50.0), -50.0)
            cross_score = 1.0 / (1.0 + math.exp(-raw))
            final_score = 0.8 * cross_score + 0.2 * float(original_score)
            reranked.append((chunk, final_score))
        reranked.sort(key=lambda item: item[1], reverse=True)
        return reranked[:top_k]
