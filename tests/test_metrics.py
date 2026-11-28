"""Tests for Pass@k and bootstrap confidence intervals."""

import pytest

from bench.data import ChunkKey
from bench.metrics import bootstrap_ci, pass_at_k, pass_at_k_query


def _cookbook_evaluate_retrieval(
    retrieved_lists: list[list[ChunkKey]],
    golden_lists: list[list[ChunkKey]],
    k: int,
) -> float:
    """Direct port of the Claude cookbook's `evaluate_retrieval` Pass@k calculation."""
    total_score = 0.0
    for retrieved, golden in zip(retrieved_lists, golden_lists, strict=True):
        top_k = retrieved[:k]
        num_retrieved_golden = sum(1 for item in golden if item in top_k)
        total_score += num_retrieved_golden / len(golden)
    return total_score / len(golden_lists)


def test_pass_at_k_matches_cookbook_port() -> None:
    retrieved_lists: list[list[ChunkKey]] = [
        [("d1", 0), ("d2", 0), ("d3", 0), ("d4", 0), ("d5", 0)],
        [("d2", 0), ("d3", 0), ("d1", 1), ("d4", 0), ("d5", 0)],
        [("d3", 0), ("d3", 1), ("d9", 0), ("d9", 1), ("d3", 2)],
        [("d9", 0), ("d9", 1), ("d9", 2), ("d9", 3), ("d9", 4)],
    ]
    golden_lists: list[list[ChunkKey]] = [
        [("d1", 0)],  # hit at rank 1
        [("d1", 1)],  # hit at rank 3
        [("d3", 0), ("d3", 1), ("d3", 2), ("d3", 3)],  # 2/4 at k=2, 3/4 at k=5
        [("d4", 0)],  # miss
    ]

    for k in (1, 2, 5, 10, 20):
        per_query = [
            pass_at_k_query(retrieved, golden, k)
            for retrieved, golden in zip(retrieved_lists, golden_lists, strict=True)
        ]
        assert pass_at_k(per_query) == pytest.approx(
            _cookbook_evaluate_retrieval(retrieved_lists, golden_lists, k)
        )


def test_pass_at_k_query_boundary_and_duplicates() -> None:
    retrieved: list[ChunkKey] = [("a", 0), ("b", 0), ("c", 0)]
    assert pass_at_k_query(retrieved, [("c", 0)], k=3) == 1.0
    assert pass_at_k_query(retrieved, [("c", 0)], k=2) == 0.0

    duplicated: list[ChunkKey] = [("a", 0), ("a", 0), ("b", 0)]
    assert pass_at_k_query(duplicated, [("a", 0)], k=3) == 1.0
    assert pass_at_k_query(duplicated, [("a", 0), ("c", 0)], k=3) == 0.5


def test_metrics_validation_errors() -> None:
    with pytest.raises(ValueError, match="k must be positive"):
        pass_at_k_query([("a", 0)], [("a", 0)], k=0)
    with pytest.raises(ValueError, match="golden_keys"):
        pass_at_k_query([("a", 0)], [], k=5)
    with pytest.raises(ValueError, match="per_query_scores"):
        pass_at_k([])
    with pytest.raises(ValueError, match="scores"):
        bootstrap_ci([])
    with pytest.raises(ValueError, match="n_resamples"):
        bootstrap_ci([1.0], n_resamples=0)
    with pytest.raises(ValueError, match="alpha"):
        bootstrap_ci([1.0], alpha=1.0)


def test_bootstrap_ci_properties() -> None:
    scores = [1.0, 0.0, 1.0, 0.5, 0.0, 1.0, 1.0, 0.0]
    low1, high1 = bootstrap_ci(scores, n_resamples=1000, seed=42)
    low2, high2 = bootstrap_ci(scores, n_resamples=1000, seed=42)
    mean = pass_at_k(scores)

    assert (low1, high1) == (low2, high2)
    assert 0.0 <= low1 <= mean <= high1 <= 1.0
    assert bootstrap_ci([0.5, 0.5, 0.5, 0.5], n_resamples=500, seed=42) == (0.5, 0.5)
