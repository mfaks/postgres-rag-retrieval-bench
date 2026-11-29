"""Run the Contextual Retrieval ladder and embedding sweep against Postgres."""

import argparse
import asyncio
import csv
import statistics
import time
from collections.abc import Awaitable, Callable, Sequence
from datetime import UTC, datetime
from pathlib import Path

import asyncpg
import httpx

from bench.cache import (
    get_or_create_contexts,
    get_or_create_embeddings,
    get_or_create_rerank,
)
from bench.data import Chunk, ChunkKey, Document, Query, download_dataset, load_corpus, load_queries
from bench.env import write_env
from bench.metrics import pass_at_k_query
from bench.openrouter import (
    CONTEXT_MODEL,
    MAIN_EMBED_MODEL,
    RERANK_MODEL,
    SWEEP_EMBED_MODEL,
    rerank,
)
from bench.retrieval import connect, init_schema, load_chunks, search_hybrid, search_vector

CSV_FIELDS = (
    "embed_model",
    "technique",
    "query_id",
    "pass_at_5",
    "pass_at_10",
    "pass_at_20",
    "sql_ms",
    "rerank_ms",
)
RERANK_CANDIDATES = 100
TOP_K = 20


def _make_run_id(prefix: str = "") -> str:
    stamp = datetime.now(UTC).strftime("%Y-%m-%dT%H-%M-%SZ")
    return f"{prefix}{stamp}"


def _smoke_subset(
    documents: Sequence[Document],
    chunks: Sequence[Chunk],
    queries: Sequence[Query],
    n_queries: int = 2,
) -> tuple[list[Document], list[Chunk], list[Query]]:
    """Keep the first `n_queries` and only the documents/chunks referenced by them."""
    sub_queries = list(queries[:n_queries])
    needed_uuids = {uuid for q in sub_queries for uuid, _ in q.golden_chunks}
    sub_docs = [doc for doc in documents if doc.original_uuid in needed_uuids]
    sub_doc_ids = {doc.doc_id for doc in sub_docs}
    sub_chunks = [chunk for chunk in chunks if chunk.doc_id in sub_doc_ids]
    return sub_docs, sub_chunks, sub_queries


async def _time_sql(
    fn: Callable[[], Awaitable[list[ChunkKey]]],
    repeats: int,
) -> tuple[list[ChunkKey], float]:
    """Run an async SQL retrieval call `repeats` times; return (result, p50_ms)."""
    times_ms: list[float] = []
    result: list[ChunkKey] = []
    for _ in range(repeats):
        t0 = time.perf_counter()
        result = await fn()
        times_ms.append((time.perf_counter() - t0) * 1000.0)
    return result, float(statistics.median(times_ms))


async def _warmup_postgres(
    conn: asyncpg.Connection,
    queries: Sequence[Query],
    query_embeddings: Sequence[list[float]],
    n_warmup: int = 5,
) -> None:
    """Warm Postgres shared buffers and GIN indexes before timing queries."""
    for query, qvec in zip(queries[:n_warmup], query_embeddings[:n_warmup], strict=True):
        await search_vector(conn, qvec, TOP_K, contextual=False)
        await search_vector(conn, qvec, TOP_K, contextual=True)
        await search_hybrid(conn, query.text, qvec, TOP_K, contextual=False)
        await search_hybrid(conn, query.text, qvec, TOP_K, contextual=True)


async def _evaluate_model(
    conn: asyncpg.Connection,
    embed_model: str,
    chunks: Sequence[Chunk],
    contextual_contents: Sequence[str],
    queries: Sequence[Query],
    client: httpx.Client,
    sql_repeats: int,
    run_rerank: bool,
    time_rerank: bool,
    rerank_sample: int,
) -> list[dict[str, object]]:
    """Load one embedding model into Postgres and evaluate its techniques."""
    raw_texts = [c.content for c in chunks]
    query_texts = [q.text for q in queries]

    print(f"[{embed_model}] embeddings: raw chunks ({len(raw_texts)})...")
    raw_embs = get_or_create_embeddings(raw_texts, model=embed_model, client=client)
    print(f"[{embed_model}] embeddings: contextual chunks ({len(contextual_contents)})...")
    ctx_embs = get_or_create_embeddings(contextual_contents, model=embed_model, client=client)
    print(f"[{embed_model}] embeddings: queries ({len(query_texts)})...")
    query_embs = get_or_create_embeddings(query_texts, model=embed_model, client=client)

    embedding_dim = len(raw_embs[0])
    await init_schema(conn, embedding_dim=embedding_dim)
    await load_chunks(
        conn,
        chunks,
        raw_embs,
        contextual_contents=contextual_contents,
        contextual_embeddings=ctx_embs,
    )
    await _warmup_postgres(conn, queries, query_embs)

    raw_text_by_key = {c.key: c.content for c in chunks}
    ctx_text_by_key = {
        c.key: ctx_text for c, ctx_text in zip(chunks, contextual_contents, strict=True)
    }

    rows: list[dict[str, object]] = []

    def record(
        technique: str,
        query: Query,
        retrieved: Sequence[ChunkKey],
        sql_ms: float,
        rerank_ms: float | None = None,
    ) -> None:
        rows.append(
            {
                "embed_model": embed_model,
                "technique": technique,
                "query_id": query.query_id,
                "pass_at_5": pass_at_k_query(retrieved, query.golden_chunks, 5),
                "pass_at_10": pass_at_k_query(retrieved, query.golden_chunks, 10),
                "pass_at_20": pass_at_k_query(retrieved, query.golden_chunks, 20),
                "sql_ms": round(sql_ms, 3),
                "rerank_ms": "" if rerank_ms is None else round(rerank_ms, 3),
            }
        )

    # Rows 1-4: SQL-only techniques
    sql_techniques = (
        ("vector", False, False),
        ("contextual_vector", True, False),
        ("hybrid", False, True),
        ("contextual_hybrid", True, True),
    )
    for technique, contextual, is_hybrid in sql_techniques:
        print(f"[{embed_model}] running {technique}...")
        for query, qvec in zip(queries, query_embs, strict=True):
            if is_hybrid:
                keys, sql_ms = await _time_sql(
                    lambda q=query, v=qvec, ctx=contextual: search_hybrid(
                        conn, q.text, v, TOP_K, contextual=ctx
                    ),
                    repeats=sql_repeats,
                )
            else:
                keys, sql_ms = await _time_sql(
                    lambda v=qvec, ctx=contextual: search_vector(conn, v, TOP_K, contextual=ctx),
                    repeats=sql_repeats,
                )
            record(technique, query, keys, sql_ms)

    # Rows 5-6: Hybrid + rerank (main embedding model only)
    if run_rerank:
        rerank_techniques = (
            ("hybrid_rerank", False, raw_text_by_key),
            ("contextual_hybrid_rerank", True, ctx_text_by_key),
        )
        for technique, contextual, text_by_key in rerank_techniques:
            print(f"[{embed_model}] running {technique}...")
            for idx, (query, qvec) in enumerate(zip(queries, query_embs, strict=True)):
                candidates, sql_ms = await _time_sql(
                    lambda q=query, v=qvec, ctx=contextual: search_hybrid(
                        conn, q.text, v, RERANK_CANDIDATES, contextual=ctx
                    ),
                    repeats=sql_repeats,
                )
                candidate_texts = [text_by_key[key] for key in candidates]
                reranked = get_or_create_rerank(
                    query_id=query.query_id,
                    query_text=query.text,
                    candidate_keys=candidates,
                    candidate_texts=candidate_texts,
                    technique=technique,
                    model=RERANK_MODEL,
                    top_n=TOP_K,
                    client=client,
                )
                rerank_ms: float | None = None
                if time_rerank and idx < rerank_sample:
                    t0 = time.perf_counter()
                    rerank(
                        query_text=query.text,
                        documents=candidate_texts,
                        model=RERANK_MODEL,
                        top_n=TOP_K,
                        client=client,
                    )
                    rerank_ms = (time.perf_counter() - t0) * 1000.0
                record(technique, query, reranked, sql_ms, rerank_ms=rerank_ms)

    return rows


async def run_benchmark(
    models: Sequence[str],
    results_dir: Path,
    sql_repeats: int = 3,
    smoke: bool = False,
    time_rerank: bool = False,
    rerank_sample: int = 50,
) -> Path:
    """Execute the full benchmark (or smoke subset) and write raw per-query CSV + env.json."""
    chunks_path, eval_path = download_dataset()
    documents, chunks = load_corpus(chunks_path)
    queries = load_queries(eval_path)

    if smoke:
        documents, chunks, queries = _smoke_subset(documents, chunks, queries, n_queries=2)
        sql_repeats = 1
        print(f"Smoke mode: {len(documents)} docs, {len(chunks)} chunks, {len(queries)} queries")

    run_id = _make_run_id(prefix="smoke_" if smoke else "")
    run_dir = results_dir / run_id
    run_dir.mkdir(parents=True, exist_ok=True)
    write_env(run_dir / "env.json")

    all_rows: list[dict[str, object]] = []
    with httpx.Client() as client:
        print(f"Fetching/loading contexts with {CONTEXT_MODEL} ({len(chunks)} chunks)...")
        contexts = get_or_create_contexts(documents, chunks, model=CONTEXT_MODEL, client=client)
        contextual_contents = [f"{contexts[c.chunk_id]}\n\n{c.content}" for c in chunks]

        conn = await connect()
        try:
            for embed_model in models:
                model_rows = await _evaluate_model(
                    conn=conn,
                    embed_model=embed_model,
                    chunks=chunks,
                    contextual_contents=contextual_contents,
                    queries=queries,
                    client=client,
                    sql_repeats=sql_repeats,
                    run_rerank=(embed_model == MAIN_EMBED_MODEL),
                    time_rerank=time_rerank,
                    rerank_sample=rerank_sample,
                )
                all_rows.extend(model_rows)
        finally:
            await conn.close()

    csv_path = run_dir / "per_query.csv"
    with csv_path.open("w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=CSV_FIELDS)
        writer.writeheader()
        writer.writerows(all_rows)

    print(f"Wrote {len(all_rows)} rows to {csv_path}")
    return run_dir


def main() -> None:
    parser = argparse.ArgumentParser(description="Run the Contextual Retrieval Postgres benchmark.")
    parser.add_argument(
        "--models",
        nargs="+",
        default=[MAIN_EMBED_MODEL, SWEEP_EMBED_MODEL],
        help="Embedding models to evaluate.",
    )
    parser.add_argument(
        "--sql-repeats",
        type=int,
        default=3,
        help="Number of SQL timing repeats per query (median is recorded).",
    )
    parser.add_argument(
        "--smoke",
        action="store_true",
        help="Run a 2-query end-to-end smoke check before committing to all 737 chunks.",
    )
    parser.add_argument(
        "--time-rerank",
        action="store_true",
        help="Measure live rerank network latency once on the first --rerank-sample queries.",
    )
    parser.add_argument(
        "--rerank-sample",
        type=int,
        default=50,
        help="Number of queries to time live rerank latency on when --time-rerank is set.",
    )
    parser.add_argument(
        "--results-dir",
        type=Path,
        default=Path("results"),
        help="Directory where results/<run_id>/ will be created.",
    )
    args = parser.parse_args()
    asyncio.run(
        run_benchmark(
            models=args.models,
            results_dir=args.results_dir,
            sql_repeats=args.sql_repeats,
            smoke=args.smoke,
            time_rerank=args.time_rerank,
            rerank_sample=args.rerank_sample,
        )
    )


if __name__ == "__main__":
    main()
