"""Offline retrieval metrics for a small, auditable relevance benchmark."""
from __future__ import annotations

import math
from collections.abc import Mapping, Sequence


def recall_at_k(ranked_ids: Sequence[str], relevant_ids: set[str], k: int = 10) -> float:
    if not relevant_ids or k <= 0:
        return 0.0
    return len(set(ranked_ids[:k]) & relevant_ids) / len(relevant_ids)


def reciprocal_rank(ranked_ids: Sequence[str], relevant_ids: set[str]) -> float:
    if not relevant_ids:
        return 0.0
    for rank, item_id in enumerate(ranked_ids, start=1):
        if item_id in relevant_ids:
            return 1.0 / rank
    return 0.0


def ndcg_at_k(ranked_ids: Sequence[str], relevant_ids: set[str], k: int = 10) -> float:
    if not relevant_ids or k <= 0:
        return 0.0

    def gain(rank: int) -> float:
        return 1.0 / math.log2(rank + 1)

    dcg = sum(gain(rank) for rank, item_id in enumerate(ranked_ids[:k], start=1) if item_id in relevant_ids)
    ideal_count = min(len(relevant_ids), k)
    ideal_dcg = sum(gain(rank) for rank in range(1, ideal_count + 1))
    return dcg / ideal_dcg if ideal_dcg else 0.0


def evaluate_retrieval(
    rankings: Mapping[str, Sequence[str]],
    relevance: Mapping[str, set[str]],
    k: int = 10,
) -> dict[str, float | int]:
    """Compute macro Recall@k, MRR, and nDCG@k over labelled queries."""
    query_ids = [query_id for query_id in rankings if relevance.get(query_id)]
    if not query_ids:
        return {
            "query_count": 0,
            f"recall@{k}": 0.0,
            "mrr": 0.0,
            f"ndcg@{k}": 0.0,
        }

    return {
        "query_count": len(query_ids),
        f"recall@{k}": sum(
            recall_at_k(rankings[qid], relevance[qid], k) for qid in query_ids
        ) / len(query_ids),
        "mrr": sum(
            reciprocal_rank(rankings[qid], relevance[qid]) for qid in query_ids
        ) / len(query_ids),
        f"ndcg@{k}": sum(
            ndcg_at_k(rankings[qid], relevance[qid], k) for qid in query_ids
        ) / len(query_ids),
    }
