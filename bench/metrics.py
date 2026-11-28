"""Retrieval quality metrics: Pass@k and bootstrap confidence intervals."""

from collections.abc import Collection, Sequence

import numpy as np

from bench.data import ChunkKey


def pass_at_k_query(
    retrieved_keys: Sequence[ChunkKey],
    golden_keys: Collection[ChunkKey],
    k: int,
) -> float:
    """Share of a query's golden chunks found in the top k retrieved chunks."""
    if k <= 0:
        raise ValueError(f"k must be positive, got {k}")
    golden = set(golden_keys)
    if not golden:
        raise ValueError("golden_keys must not be empty")
    top_k = set(retrieved_keys[:k])
    return len(top_k & golden) / len(golden)


def pass_at_k(per_query_scores: Sequence[float]) -> float:
    """Mean Pass@k across all queries."""
    if not per_query_scores:
        raise ValueError("per_query_scores must not be empty")
    return float(np.mean(per_query_scores))


def bootstrap_ci(
    scores: Sequence[float],
    n_resamples: int = 10_000,
    alpha: float = 0.05,
    seed: int = 42,
) -> tuple[float, float]:
    """Percentile bootstrap confidence interval for the mean of per-query scores."""
    if not scores:
        raise ValueError("scores must not be empty")
    if n_resamples <= 0:
        raise ValueError(f"n_resamples must be positive, got {n_resamples}")
    if not 0 < alpha < 1:
        raise ValueError(f"alpha must be between 0 and 1, got {alpha}")

    arr = np.asarray(scores, dtype=np.float64)
    rng = np.random.default_rng(seed)
    idx = rng.integers(0, len(arr), size=(n_resamples, len(arr)))
    means = arr[idx].mean(axis=1)
    low, high = np.percentile(means, [100 * alpha / 2, 100 * (1 - alpha / 2)])
    return float(low), float(high)
