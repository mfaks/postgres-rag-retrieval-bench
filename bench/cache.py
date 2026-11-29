"""Cache-first JSONL stores for LLM contexts, embeddings, and rerank results."""

import hashlib
import json
from collections import defaultdict
from collections.abc import Sequence
from pathlib import Path
from typing import Any

import httpx

from bench.data import Chunk, ChunkKey, Document
from bench.openrouter import (
    CONTEXT_MODEL,
    MAIN_EMBED_MODEL,
    RERANK_MODEL,
    embed_texts,
    rerank,
    today_utc,
    write_context,
)

LLM_CACHE_DIR = Path("cache/llm")
EMBED_CACHE_DIR = Path("cache/embeddings")
RERANK_CACHE_DIR = Path("cache/rerank")


def _model_slug(model: str) -> str:
    """Turn a provider/model string into a filesystem-safe filename stem."""
    return model.replace("/", "__")


def _text_hash(text: str) -> str:
    """Return the SHA-256 hex digest of a text string."""
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def _read_jsonl(path: Path) -> list[dict[str, Any]]:
    """Read all non-empty JSON lines from `path`, or return [] if missing."""
    if not path.exists():
        return []
    return [
        json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()
    ]


def _append_jsonl(path: Path, record: dict[str, Any]) -> None:
    """Append one JSON record as a single line to `path`."""
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8") as f:
        f.write(json.dumps(record) + "\n")


def get_or_create_contexts(
    documents: Sequence[Document],
    chunks: Sequence[Chunk],
    model: str = CONTEXT_MODEL,
    cache_dir: Path = LLM_CACHE_DIR,
    client: httpx.Client | None = None,
) -> dict[str, str]:
    """Return {chunk_id: context}, calling OpenRouter only for uncached chunks."""
    path = cache_dir / f"{_model_slug(model)}.jsonl"
    cached = {row["chunk_id"]: row["context"] for row in _read_jsonl(path)}

    doc_by_id = {doc.doc_id: doc.content for doc in documents}
    chunks_by_doc: dict[str, list[Chunk]] = defaultdict(list)
    for chunk in chunks:
        if chunk.chunk_id not in cached:
            chunks_by_doc[chunk.doc_id].append(chunk)

    for doc_id, doc_chunks in chunks_by_doc.items():
        doc_content = doc_by_id[doc_id]
        for chunk in doc_chunks:
            context, usage = write_context(
                doc_content=doc_content,
                chunk_content=chunk.content,
                model=model,
                client=client,
            )
            _append_jsonl(
                path,
                {
                    "chunk_id": chunk.chunk_id,
                    "original_uuid": chunk.original_uuid,
                    "original_index": chunk.original_index,
                    "context": context,
                    "model": model,
                    "run_date": today_utc(),
                    "usage": usage,
                },
            )
            cached[chunk.chunk_id] = context

    return cached


def _embed_with_truncation(
    text: str,
    model: str,
    client: httpx.Client | None,
) -> tuple[list[float], dict[str, Any]]:
    """Embed one text, progressively truncating on HTTP 400 (context length exceeded)."""
    candidate = text
    while True:
        try:
            vectors, usage = embed_texts([candidate], model=model, client=client)
            return vectors[0], usage
        except httpx.HTTPStatusError as exc:
            if exc.response.status_code != 400 or len(candidate) < 64:
                raise
            candidate = candidate[: int(len(candidate) * 0.8)]


def get_or_create_embeddings(
    texts: Sequence[str],
    model: str = MAIN_EMBED_MODEL,
    cache_dir: Path = EMBED_CACHE_DIR,
    batch_size: int = 64,
    client: httpx.Client | None = None,
) -> list[list[float]]:
    """Return embeddings aligned with `texts`, calling OpenRouter only for uncached texts."""
    path = cache_dir / f"{_model_slug(model)}.jsonl"
    cached = {row["text_hash"]: row["embedding"] for row in _read_jsonl(path)}

    missing: list[tuple[str, str]] = []
    seen_missing: set[str] = set()
    for text in texts:
        h = _text_hash(text)
        if h not in cached and h not in seen_missing:
            missing.append((h, text))
            seen_missing.add(h)

    for start in range(0, len(missing), batch_size):
        batch = missing[start : start + batch_size]
        run_date = today_utc()
        try:
            vectors, usage = embed_texts([t for _, t in batch], model=model, client=client)
            for i, ((text_hash, _), vec) in enumerate(zip(batch, vectors, strict=True)):
                _append_jsonl(
                    path,
                    {
                        "text_hash": text_hash,
                        "embedding": vec,
                        "model": model,
                        "run_date": run_date,
                        "usage": usage if i == 0 else {},
                    },
                )
                cached[text_hash] = vec
        except httpx.HTTPStatusError as exc:
            if exc.response.status_code != 400:
                raise
            for text_hash, text in batch:
                vec, item_usage = _embed_with_truncation(text, model=model, client=client)
                _append_jsonl(
                    path,
                    {
                        "text_hash": text_hash,
                        "embedding": vec,
                        "model": model,
                        "run_date": run_date,
                        "usage": item_usage,
                    },
                )
                cached[text_hash] = vec

    return [cached[_text_hash(text)] for text in texts]


def get_or_create_rerank(
    query_id: int,
    query_text: str,
    candidate_keys: Sequence[ChunkKey],
    candidate_texts: Sequence[str],
    technique: str,
    model: str = RERANK_MODEL,
    top_n: int | None = None,
    cache_dir: Path = RERANK_CACHE_DIR,
    client: httpx.Client | None = None,
) -> list[ChunkKey]:
    """Return reranked ChunkKeys for one query, calling OpenRouter only on cache miss."""
    path = cache_dir / f"{_model_slug(model)}_{technique}.jsonl"
    cached: dict[int, list[ChunkKey]] = {
        int(row["query_id"]): [(u, int(idx)) for u, idx, _ in row["results"]]
        for row in _read_jsonl(path)
    }
    if query_id in cached:
        return cached[query_id]

    ranked, usage = rerank(
        query_text=query_text,
        documents=candidate_texts,
        model=model,
        top_n=top_n,
        client=client,
    )
    results = [[candidate_keys[idx][0], candidate_keys[idx][1], score] for idx, score in ranked]
    _append_jsonl(
        path,
        {
            "query_id": query_id,
            "technique": technique,
            "model": model,
            "run_date": today_utc(),
            "results": results,
            "usage": usage,
        },
    )
    return [(u, idx) for u, idx, _ in results]
