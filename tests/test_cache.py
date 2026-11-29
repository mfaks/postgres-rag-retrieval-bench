"""Offline unit tests for OpenRouter client and JSONL cache-first layer."""

import json
from pathlib import Path

import httpx
import pytest

from bench.cache import (
    _read_jsonl,
    get_or_create_contexts,
    get_or_create_embeddings,
    get_or_create_rerank,
)
from bench.data import Chunk, Document


def test_contexts_cache_groups_by_doc_hits_and_resumes(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("OPENROUTER_API_KEY", "test-key")
    calls: list[dict] = []

    def handler(request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content)
        calls.append(body)
        chunk_block = body["messages"][0]["content"][1]["text"]
        return httpx.Response(
            200,
            json={
                "choices": [{"message": {"content": f"ctx for {len(calls)}: {chunk_block[:20]}"}}],
                "usage": {"prompt_tokens": 100, "completion_tokens": 20},
            },
        )

    docs = [
        Document(doc_id="doc_1", original_uuid="u1", content="full doc 1"),
        Document(doc_id="doc_2", original_uuid="u2", content="full doc 2"),
    ]
    # Intentionally interleave doc_1 and doc_2 chunks to verify grouping by doc_id.
    chunks = [
        Chunk(chunk_id="c1", doc_id="doc_1", original_uuid="u1", original_index=0, content="a"),
        Chunk(chunk_id="c2", doc_id="doc_2", original_uuid="u2", original_index=0, content="b"),
        Chunk(chunk_id="c3", doc_id="doc_1", original_uuid="u1", original_index=1, content="c"),
    ]

    with httpx.Client(transport=httpx.MockTransport(handler)) as client:
        first = get_or_create_contexts(docs, chunks, cache_dir=tmp_path, client=client)
        assert len(calls) == 3
        # doc_1 chunks should be sent back-to-back so prompt caching hits on the document.
        doc_texts = [c["messages"][0]["content"][0]["text"] for c in calls]
        assert doc_texts[0] == doc_texts[1]
        assert calls[0]["messages"][0]["content"][0]["cache_control"] == {"type": "ephemeral"}

        # Second call hits cache with 0 network calls.
        second = get_or_create_contexts(docs, chunks, cache_dir=tmp_path, client=client)
        assert len(calls) == 3
        assert second == first

        # Adding one new chunk makes only 1 additional API call.
        extra = Chunk(
            chunk_id="c4", doc_id="doc_2", original_uuid="u2", original_index=1, content="d"
        )
        third = get_or_create_contexts(docs, [*chunks, extra], cache_dir=tmp_path, client=client)
        assert len(calls) == 4
        assert set(third.keys()) == {"c1", "c2", "c3", "c4"}

    rows = _read_jsonl(next(tmp_path.glob("*.jsonl")))
    assert len(rows) == 4
    assert all("run_date" in row and "usage" in row for row in rows)


def test_embeddings_cache_dedups_batches_and_reorders(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("OPENROUTER_API_KEY", "test-key")
    calls: list[list[str]] = []

    def handler(request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content)
        batch = body["input"]
        calls.append(batch)
        # Return embeddings in reverse index order to verify sorting by `index`.
        data = [
            {"index": i, "embedding": [float(len(text)), float(i)]}
            for i, text in reversed(list(enumerate(batch)))
        ]
        return httpx.Response(200, json={"data": data, "usage": {"total_tokens": 10}})

    texts = ["alpha", "beta", "alpha", "gamma"]
    with httpx.Client(transport=httpx.MockTransport(handler)) as client:
        first = get_or_create_embeddings(texts, cache_dir=tmp_path, batch_size=2, client=client)
        # 3 unique texts with batch_size=2 -> 2 batches: ["alpha", "beta"] and ["gamma"].
        assert calls == [["alpha", "beta"], ["gamma"]]
        assert first[0] == first[2]
        assert first[0][0] == float(len("alpha"))
        assert first[1][0] == float(len("beta"))
        assert first[3][0] == float(len("gamma"))

        # Second call hits cache with 0 additional HTTP requests.
        second = get_or_create_embeddings(texts, cache_dir=tmp_path, batch_size=2, client=client)
        assert len(calls) == 2
        assert second == first


def test_rerank_cache_miss_and_hit(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("OPENROUTER_API_KEY", "test-key")
    call_count = 0

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal call_count
        call_count += 1
        return httpx.Response(
            200,
            json={
                "results": [
                    {"index": 0, "relevance_score": 0.2},
                    {"index": 2, "relevance_score": 0.9},
                    {"index": 1, "relevance_score": 0.5},
                ],
                "usage": {"search_units": 1},
            },
        )

    keys = [("u1", 0), ("u1", 1), ("u2", 0)]
    docs = ["doc a", "doc b", "doc c"]

    with httpx.Client(transport=httpx.MockTransport(handler)) as client:
        first = get_or_create_rerank(
            query_id=7,
            query_text="find doc c",
            candidate_keys=keys,
            candidate_texts=docs,
            technique="hybrid_rerank",
            cache_dir=tmp_path,
            client=client,
        )
        assert call_count == 1
        assert first == [("u2", 0), ("u1", 1), ("u1", 0)]

        second = get_or_create_rerank(
            query_id=7,
            query_text="find doc c",
            candidate_keys=keys,
            candidate_texts=docs,
            technique="hybrid_rerank",
            cache_dir=tmp_path,
            client=client,
        )
        assert call_count == 1
        assert second == first


def test_embeddings_truncates_on_400_context_limit(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("OPENROUTER_API_KEY", "test-key")

    def handler(request: httpx.Request) -> httpx.Response:
        batch = json.loads(request.content)["input"]
        if any(len(text) > 100 for text in batch):
            return httpx.Response(400, json={"error": {"message": "context length exceeded"}})
        data = [{"index": i, "embedding": [float(len(t))]} for i, t in enumerate(batch)]
        return httpx.Response(200, json={"data": data, "usage": {"total_tokens": 5}})

    texts = ["short", "x" * 150]
    with httpx.Client(transport=httpx.MockTransport(handler)) as client:
        vecs = get_or_create_embeddings(texts, cache_dir=tmp_path, batch_size=2, client=client)
        assert vecs[0] == [5.0]
        assert vecs[1][0] <= 100.0
