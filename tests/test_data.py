import numpy as np
import pyarrow as pa
import pyarrow.parquet as pq
import pytest

from bench.data import ground_truth, load_shards, prepare, recall_at_k

CFG = {
    "seed": 7,
    "expected_rows": 200,
    "dim": 8,
    "oversample": 0.5,
    "base": 60,
    "held_out": 30,
    "query": 10,
    "sessions": 5,
    "zipf_s": 1.0,
}


def _dataset(rows=200, dim=8, dup_ids=0):
    """Rows 150..199 duplicate rows 0..49, so the sample always contains exact duplicates."""
    rng = np.random.default_rng(0)
    vectors = rng.normal(size=(rows, dim)).astype(np.float32) * 3
    vectors[150:] = vectors[:50]
    ids = np.array([f"e{i}" for i in range(rows)])
    ids[:dup_ids] = "same"
    return ids, vectors


def test_recall_at_k_counts_overlap_over_truth_size():
    assert recall_at_k([1, 2, 3], [3, 2, 1], k=3) == 1.0
    assert recall_at_k([1, 9, 8, 7], [1, 2, 3, 4], k=4) == 0.25
    assert recall_at_k(np.array([5, 6]), np.array([7, 8]), k=2) == 0.0


def test_recall_at_k_only_counts_first_k_returned():
    assert recall_at_k([9, 1, 2], [1, 2], k=2) == 0.5


def test_recall_at_k_ignores_padding_in_truth():
    assert recall_at_k([4, 5, 6], [4, -1, -1], k=3) == 1.0


def test_recall_at_k_rejects_empty_truth():
    with pytest.raises(ValueError):
        recall_at_k([1], [-1, -1], k=2)


def test_ground_truth_is_exact_top_k_within_each_session():
    base = np.array([[1, 0], [0, 1], [0.6, 0.8], [0.8, 0.6]], dtype=np.float32)
    sessions = np.array([0, 0, 1, 0])
    query = np.array([[1, 0], [0, 1]], dtype=np.float32)
    gt = ground_truth(base, sessions, query, n_sessions=3, k=2)
    assert gt.shape == (3, 2, 2)
    assert gt[0, 0].tolist() == [0, 3]
    assert gt[0, 1].tolist() == [1, 3]
    # sessions smaller than k are padded with -1
    assert gt[1, 0].tolist() == [2, -1]
    assert gt[2, 1].tolist() == [-1, -1]


def test_ground_truth_breaks_score_ties_by_lower_id():
    # ids 0 and 1 tie for second place; argpartition alone returned [2, 1]
    base = np.array([[0, 1], [0, 1], [1, 0]], dtype=np.float32)
    query = np.array([[1, 0]], dtype=np.float32)
    gt = ground_truth(base, np.zeros(3, dtype=np.int32), query, n_sessions=1, k=2)
    assert gt[0, 0].tolist() == [2, 0]


@pytest.mark.parametrize("rows,dim", [(199, 8), (200, 7)])
def test_prepare_fails_on_row_count_or_dimension_mismatch(rows, dim):
    with pytest.raises(ValueError):
        prepare(*_dataset(rows, dim), CFG)


def test_prepare_returns_disjoint_unit_norm_sets_without_duplicates():
    sets, manifest = prepare(*_dataset(dup_ids=3), CFG)
    assert sets["base"].shape == (60, 8)
    assert sets["held_out"].shape == (30, 8)
    assert sets["query"].shape == (10, 8)
    everything = np.concatenate([sets["base"], sets["held_out"], sets["query"]])
    np.testing.assert_allclose(np.linalg.norm(everything, axis=1), 1, rtol=1e-6)
    # disjoint and duplicate-free: all 100 rows are distinct
    assert len(np.unique(everything, axis=0)) == 100
    assert manifest["sample_size"] == 150
    assert manifest["dropped_duplicates"] > 0
    assert manifest["duplicate_ids"] == 2
    assert manifest["seed"] == 7
    # raw rows are N(0, 1) * 3 in 8 dims, far from unit norm
    assert manifest["norm_stats"]["mean"] > 5
    assert set(manifest["norm_stats"]) == {"min", "max", "mean", "std"}


def test_prepare_fails_when_duplicates_leave_too_few_vectors():
    with pytest.raises(ValueError):
        prepare(*_dataset(), {**CFG, "oversample": 0.0})


def test_prepare_is_deterministic_by_seed():
    a, _ = prepare(*_dataset(), CFG)
    b, _ = prepare(*_dataset(), CFG)
    c, _ = prepare(*_dataset(), {**CFG, "seed": 8})
    np.testing.assert_array_equal(a["base"], b["base"])
    assert not np.array_equal(a["base"], c["base"])


def test_prepare_assigns_zipf_sessions_in_proportion_to_base_and_held_out():
    sets, manifest = prepare(*_dataset(), CFG)
    assert np.bincount(sets["base_sessions"], minlength=5).tolist() == [26, 13, 9, 7, 5]
    assert np.bincount(sets["held_out_sessions"], minlength=5).tolist() == [13, 7, 4, 3, 3]
    assert manifest["sessions"]["heavy"] == {"id": 0, "base_size": 26, "held_out_size": 13}
    # median-ranked of 5 sessions is rank 2
    assert manifest["sessions"]["light"] == {"id": 2, "base_size": 9, "held_out_size": 4}


def _shard(path, ids, vectors):
    table = pa.table({"_id": ids, "title": ["t"] * len(ids), "openai": vectors})
    pq.write_table(table, path)
    return path


def test_load_shards_concatenates_ids_and_vectors_in_shard_order(tmp_path):
    a = _shard(tmp_path / "a.parquet", ["x", "y"], [[1.0, 2.0, 3.0], [4.0, 5.0, 6.0]])
    b = _shard(tmp_path / "b.parquet", ["z"], [[7.0, 8.0, 9.0]])
    ids, vectors = load_shards([a, b])
    assert ids.tolist() == ["x", "y", "z"]
    assert vectors.dtype == np.float32
    assert vectors.tolist() == [[1, 2, 3], [4, 5, 6], [7, 8, 9]]


def test_load_shards_fails_on_ragged_vectors(tmp_path):
    a = _shard(tmp_path / "a.parquet", ["x", "y"], [[1.0, 2.0], [3.0, 4.0, 5.0]])
    with pytest.raises(ValueError):
        load_shards([a])
