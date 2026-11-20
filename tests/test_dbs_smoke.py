"""Insert one row in pgvector and vector-search it. Needs `make up`."""

import asyncpg
from pgvector.asyncpg import register_vector

VEC = [1.0, 0.0, 0.0]


async def test_pgvector_insert_and_search():
    conn = await asyncpg.connect("postgresql://bench:bench@localhost:5432/bench")
    await conn.execute("CREATE EXTENSION IF NOT EXISTS vector")
    await register_vector(conn)
    await conn.execute("DROP TABLE IF EXISTS smoke")
    await conn.execute("CREATE TABLE smoke (id int, embedding vector(3))")
    await conn.execute("INSERT INTO smoke VALUES (1, $1)", VEC)
    row = await conn.fetchrow("SELECT id FROM smoke ORDER BY embedding <=> $1 LIMIT 1", VEC)
    await conn.close()
    assert row["id"] == 1
