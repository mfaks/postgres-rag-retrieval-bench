"""Unit and Postgres integration tests for `bench.retrieval`. Needs `make up`."""

import numpy as np
import pytest

from bench.data import Chunk
from bench.retrieval import (
    connect,
    init_schema,
    load_chunks,
    normalize_vector,
    search_hybrid,
    search_vector,
)


def _sample_chunks() -> list[Chunk]:
    return [
        Chunk(
            chunk_id="doc_1_chunk_0",
            doc_id="doc_1",
            original_uuid="uuid-1",
            original_index=0,
            content="General logging utilities for application diagnostics.",
        ),
        Chunk(
            chunk_id="doc_1_chunk_1",
            doc_id="doc_1",
            original_uuid="uuid-1",
            original_index=1,
            content="Retry backoff handler for transient network failures.",
        ),
        Chunk(
            chunk_id="doc_2_chunk_0",
            doc_id="doc_2",
            original_uuid="uuid-2",
            original_index=0,
            content="Error code TS-999 indicates an expired session token.",
        ),
    ]


def test_normalize_vector() -> None:
    vec = normalize_vector([3.0, 4.0, 0.0])
    assert vec.dtype == np.float32
    assert float(np.linalg.norm(vec)) == pytest.approx(1.0)
    assert vec.tolist() == pytest.approx([0.6, 0.8, 0.0])

    with pytest.raises(ValueError, match="zero vector"):
        normalize_vector([0.0, 0.0, 0.0])


async def test_search_vector_raw_and_contextual() -> None:
    conn = await connect()
    try:
        await init_schema(conn, embedding_dim=3)
        chunks = _sample_chunks()
        raw_embs = [
            [1.0, 0.0, 0.0],
            [0.0, 1.0, 0.0],
            [0.0, 0.0, 1.0],
        ]
        ctx_embs = [
            [0.0, 0.0, 1.0],
            [1.0, 0.0, 0.0],
            [0.0, 1.0, 0.0],
        ]
        await load_chunks(conn, chunks, raw_embs, contextual_embeddings=ctx_embs)

        raw_hits = await search_vector(conn, [1.0, 0.0, 0.0], k=2, contextual=False)
        ctx_hits = await search_vector(conn, [1.0, 0.0, 0.0], k=2, contextual=True)

        assert raw_hits[0] == ("uuid-1", 0)
        assert ctx_hits[0] == ("uuid-1", 1)
    finally:
        await conn.close()


async def test_search_hybrid_weighted_rank_fusion() -> None:
    conn = await connect()
    try:
        await init_schema(conn, embedding_dim=3)
        chunks = _sample_chunks()
        # Relative to query vector [1, 0, 0]:
        #   chunk 0 -> vec_rank 1 (score 0.8/1 = 0.80, no keyword match)
        #   chunk 1 -> vec_rank 2 (score 0.8/2 = 0.40, no keyword match)
        #   chunk 2 -> vec_rank 3, kw_rank 1 (score 0.8/3 + 0.2/1 = 0.467 > 0.40)
        embs = [
            [1.0, 0.0, 0.0],
            [0.9, 0.4, 0.0],
            [0.7, 0.7, 0.0],
        ]
        await load_chunks(conn, chunks, embs)

        vec_only = await search_vector(conn, [1.0, 0.0, 0.0], k=3)
        hybrid = await search_hybrid(conn, "Error code TS-999", [1.0, 0.0, 0.0], k=3)

        assert vec_only == [("uuid-1", 0), ("uuid-1", 1), ("uuid-2", 0)]
        assert hybrid == [("uuid-1", 0), ("uuid-2", 0), ("uuid-1", 1)]
    finally:
        await conn.close()


async def test_search_hybrid_contextual_fts_and_empty_keyword_fallback() -> None:
    conn = await connect()
    try:
        await init_schema(conn, embedding_dim=3)
        chunks = _sample_chunks()
        embs = [
            [1.0, 0.0, 0.0],
            [0.9, 0.4, 0.0],
            [0.7, 0.7, 0.0],
        ]
        # Only contextual_content for chunk 2 mentions "DiffExecutor".
        ctx_texts = [
            chunks[0].content,
            chunks[1].content,
            "From DiffExecutor in differential.rs. " + chunks[2].content,
        ]
        await load_chunks(conn, chunks, embs, contextual_contents=ctx_texts)

        # Raw hybrid misses "DiffExecutor" in FTS -> preserves pure vector order.
        raw_hits = await search_hybrid(conn, "DiffExecutor", [1.0, 0.0, 0.0], k=3, contextual=False)
        assert raw_hits == [("uuid-1", 0), ("uuid-1", 1), ("uuid-2", 0)]

        # Contextual hybrid matches "DiffExecutor" in contextual_tsv -> boosts chunk 2.
        ctx_hits = await search_hybrid(conn, "DiffExecutor", [1.0, 0.0, 0.0], k=3, contextual=True)
        assert ctx_hits == [("uuid-1", 0), ("uuid-2", 0), ("uuid-1", 1)]

        # Zero FTS matches still returns vector-ranked results cleanly.
        fallback = await search_hybrid(conn, "zzzznonexistenttoken", [1.0, 0.0, 0.0], k=3)
        assert fallback == [("uuid-1", 0), ("uuid-1", 1), ("uuid-2", 0)]
    finally:
        await conn.close()
