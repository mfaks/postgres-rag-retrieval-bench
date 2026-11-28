"""Postgres schema and SQL retrieval queries (vector and weighted-fusion hybrid)."""

import os
from collections.abc import Sequence

import asyncpg
import numpy as np
from pgvector.asyncpg import register_vector

from bench.data import Chunk, ChunkKey

DEFAULT_DATABASE_URL = "postgresql://bench:bench@localhost:5432/bench"
DEFAULT_CANDIDATES = 150
VECTOR_WEIGHT = 0.8
KEYWORD_WEIGHT = 0.2


def normalize_vector(vec: Sequence[float] | np.ndarray) -> np.ndarray:
    """Return an L2-normalized float32 vector."""
    arr = np.asarray(vec, dtype=np.float32)
    norm = float(np.linalg.norm(arr))
    if norm == 0.0:
        raise ValueError("cannot L2-normalize a zero vector")
    return arr / norm


async def connect(database_url: str | None = None) -> asyncpg.Connection:
    """Connect to Postgres, enable pgvector, and register the vector codec."""
    url = database_url or os.environ.get("DATABASE_URL", DEFAULT_DATABASE_URL)
    conn = await asyncpg.connect(url)
    await conn.execute("CREATE EXTENSION IF NOT EXISTS vector")
    await register_vector(conn)
    return conn


async def init_schema(conn: asyncpg.Connection, embedding_dim: int) -> None:
    """Recreate the single `chunks` table with GIN indexes and no vector index."""
    if embedding_dim <= 0:
        raise ValueError(f"embedding_dim must be positive, got {embedding_dim}")

    await conn.execute("DROP TABLE IF EXISTS chunks")
    await conn.execute(
        f"""
        CREATE TABLE chunks (
            chunk_id TEXT PRIMARY KEY,
            doc_id TEXT NOT NULL,
            original_uuid TEXT NOT NULL,
            original_index INT NOT NULL,
            content TEXT NOT NULL,
            contextual_content TEXT NOT NULL,
            tsv TSVECTOR GENERATED ALWAYS AS (to_tsvector('english', content)) STORED,
            contextual_tsv TSVECTOR GENERATED ALWAYS AS (
                to_tsvector('english', contextual_content)
            ) STORED,
            embedding VECTOR({int(embedding_dim)}) NOT NULL,
            contextual_embedding VECTOR({int(embedding_dim)}) NOT NULL,
            UNIQUE (original_uuid, original_index)
        )
        """
    )
    await conn.execute("CREATE INDEX idx_chunks_tsv ON chunks USING GIN (tsv)")
    await conn.execute(
        "CREATE INDEX idx_chunks_contextual_tsv ON chunks USING GIN (contextual_tsv)"
    )


async def load_chunks(
    conn: asyncpg.Connection,
    chunks: Sequence[Chunk],
    embeddings: Sequence[Sequence[float] | np.ndarray],
    contextual_contents: Sequence[str] | None = None,
    contextual_embeddings: Sequence[Sequence[float] | np.ndarray] | None = None,
) -> None:
    """Insert chunks and L2-normalized embeddings into `chunks`."""
    ctx_texts = (
        contextual_contents if contextual_contents is not None else [c.content for c in chunks]
    )
    ctx_embs = contextual_embeddings if contextual_embeddings is not None else embeddings

    rows = [
        (
            chunk.chunk_id,
            chunk.doc_id,
            chunk.original_uuid,
            chunk.original_index,
            chunk.content,
            ctx_text,
            normalize_vector(emb),
            normalize_vector(ctx_emb),
        )
        for chunk, ctx_text, emb, ctx_emb in zip(
            chunks, ctx_texts, embeddings, ctx_embs, strict=True
        )
    ]
    await conn.executemany(
        """
        INSERT INTO chunks (
            chunk_id, doc_id, original_uuid, original_index,
            content, contextual_content, embedding, contextual_embedding
        )
        VALUES ($1, $2, $3, $4, $5, $6, $7, $8)
        """,
        rows,
    )


async def search_vector(
    conn: asyncpg.Connection,
    query_embedding: Sequence[float] | np.ndarray,
    k: int,
    contextual: bool = False,
) -> list[ChunkKey]:
    """Exact cosine-distance nearest-neighbour search (no vector index)."""
    emb_col = "contextual_embedding" if contextual else "embedding"
    qvec = normalize_vector(query_embedding)
    rows = await conn.fetch(
        f"""
        SELECT original_uuid, original_index
        FROM chunks
        ORDER BY {emb_col} <=> $1, chunk_id
        LIMIT $2
        """,
        qvec,
        k,
    )
    return [(row["original_uuid"], row["original_index"]) for row in rows]


async def search_hybrid(
    conn: asyncpg.Connection,
    query_text: str,
    query_embedding: Sequence[float] | np.ndarray,
    k: int,
    contextual: bool = False,
    candidates: int = DEFAULT_CANDIDATES,
    vector_weight: float = VECTOR_WEIGHT,
    keyword_weight: float = KEYWORD_WEIGHT,
) -> list[ChunkKey]:
    """Weighted rank fusion of exact vector search and Postgres FTS in one SQL query."""
    emb_col = "contextual_embedding" if contextual else "embedding"
    tsv_col = "contextual_tsv" if contextual else "tsv"
    qvec = normalize_vector(query_embedding)
    rows = await conn.fetch(
        f"""
        WITH q AS (
            SELECT websearch_to_tsquery('english', $2) AS tsq
        ),
        vec AS (
            SELECT
                chunk_id,
                original_uuid,
                original_index,
                ROW_NUMBER() OVER (ORDER BY {emb_col} <=> $1, chunk_id) AS vec_rank
            FROM chunks
            ORDER BY {emb_col} <=> $1, chunk_id
            LIMIT $3
        ),
        kw AS (
            SELECT
                c.chunk_id,
                c.original_uuid,
                c.original_index,
                ROW_NUMBER() OVER (
                    ORDER BY ts_rank_cd(c.{tsv_col}, q.tsq) DESC, c.chunk_id
                ) AS kw_rank
            FROM chunks c, q
            WHERE c.{tsv_col} @@ q.tsq
            ORDER BY ts_rank_cd(c.{tsv_col}, q.tsq) DESC, c.chunk_id
            LIMIT $3
        )
        SELECT
            COALESCE(vec.original_uuid, kw.original_uuid) AS original_uuid,
            COALESCE(vec.original_index, kw.original_index) AS original_index
        FROM vec
        FULL OUTER JOIN kw ON vec.chunk_id = kw.chunk_id
        ORDER BY
            (COALESCE($4::double precision / vec.vec_rank, 0.0)
             + COALESCE($5::double precision / kw.kw_rank, 0.0)) DESC,
            COALESCE(vec.original_uuid, kw.original_uuid),
            COALESCE(vec.original_index, kw.original_index)
        LIMIT $6
        """,
        qvec,
        query_text,
        candidates,
        vector_weight,
        keyword_weight,
        k,
    )
    return [(row["original_uuid"], row["original_index"]) for row in rows]
