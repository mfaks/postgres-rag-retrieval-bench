"""Tests for dataset loading and downloaded corpus integrity."""

import json
from pathlib import Path

import pytest

from bench.data import (
    CHUNKS_FILE,
    DEFAULT_DATA_DIR,
    EVAL_FILE,
    Chunk,
    Document,
    Query,
    load_corpus,
    load_queries,
)


def test_load_corpus_and_queries_fixture(tmp_path: Path) -> None:
    chunks_path = tmp_path / CHUNKS_FILE
    chunks_path.write_text(
        json.dumps(
            [
                {
                    "doc_id": "doc_1",
                    "original_uuid": "uuid-a",
                    "content": "full doc a",
                    "chunks": [
                        {"chunk_id": "doc_1_chunk_0", "original_index": 0, "content": "chunk a0"},
                        {"chunk_id": "doc_1_chunk_1", "original_index": 1, "content": "chunk a1"},
                    ],
                },
                {
                    "doc_id": "doc_2",
                    "original_uuid": "uuid-b",
                    "content": "full doc b",
                    "chunks": [
                        {"chunk_id": "doc_2_chunk_0", "original_index": 0, "content": "chunk b0"},
                    ],
                },
            ]
        ),
        encoding="utf-8",
    )

    eval_path = tmp_path / EVAL_FILE
    eval_path.write_text(
        "\n".join(
            [
                json.dumps({"query": "q1", "golden_chunk_uuids": [["uuid-a", 1]]}),
                json.dumps({"query": "q2", "golden_chunk_uuids": [["uuid-a", 0], ["uuid-b", 0]]}),
                "",
            ]
        ),
        encoding="utf-8",
    )

    docs, chunks = load_corpus(chunks_path)
    queries = load_queries(eval_path)

    assert docs == [
        Document(doc_id="doc_1", original_uuid="uuid-a", content="full doc a"),
        Document(doc_id="doc_2", original_uuid="uuid-b", content="full doc b"),
    ]
    assert chunks == [
        Chunk(
            chunk_id="doc_1_chunk_0",
            doc_id="doc_1",
            original_uuid="uuid-a",
            original_index=0,
            content="chunk a0",
        ),
        Chunk(
            chunk_id="doc_1_chunk_1",
            doc_id="doc_1",
            original_uuid="uuid-a",
            original_index=1,
            content="chunk a1",
        ),
        Chunk(
            chunk_id="doc_2_chunk_0",
            doc_id="doc_2",
            original_uuid="uuid-b",
            original_index=0,
            content="chunk b0",
        ),
    ]
    assert chunks[1].key == ("uuid-a", 1)
    assert queries == [
        Query(query_id=0, text="q1", golden_chunks=(("uuid-a", 1),)),
        Query(query_id=1, text="q2", golden_chunks=(("uuid-a", 0), ("uuid-b", 0))),
    ]


@pytest.mark.skipif(
    not (DEFAULT_DATA_DIR / CHUNKS_FILE).exists(),
    reason="dataset not downloaded",
)
def test_downloaded_dataset_integrity() -> None:
    docs, chunks = load_corpus()
    queries = load_queries()

    assert len(docs) == 90
    assert len(chunks) == 737
    assert len(queries) == 248

    corpus_keys = {chunk.key for chunk in chunks}
    assert len(corpus_keys) == 737

    for query in queries:
        assert query.golden_chunks
        for key in query.golden_chunks:
            assert key in corpus_keys
