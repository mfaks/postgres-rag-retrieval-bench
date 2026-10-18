"""Insert one row in each DB and vector-search it. Needs `make up`."""

import os
import time

import asyncpg
import pymongo
import pytest
from pgvector.asyncpg import register_vector

VEC = [1.0, 0.0, 0.0]
INDEX_TIMEOUT_S = float(os.environ.get("SMOKE_INDEX_TIMEOUT", "180"))


def _wait_queryable(coll, name):
    """mongot indexes asynchronously; fail with elapsed time if the index never turns queryable."""
    start = time.monotonic()
    while (elapsed := time.monotonic() - start) < INDEX_TIMEOUT_S:
        if any(i.get("queryable") for i in coll.list_search_indexes(name)):
            print(f"search index '{name}' queryable after {elapsed:.1f}s")
            return
        time.sleep(1)
    pytest.fail(
        f"search index '{name}' not queryable after {elapsed:.1f}s (timeout {INDEX_TIMEOUT_S:.0f}s)"
    )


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


def test_mongo_insert_and_search():
    client = pymongo.MongoClient("mongodb://localhost:27017/?directConnection=true")
    coll = client.bench.smoke
    coll.drop()
    coll.insert_one({"_id": 1, "embedding": VEC})
    coll.create_search_index(
        {
            "name": "smoke",
            "type": "vectorSearch",
            "definition": {
                "fields": [
                    {
                        "type": "vector",
                        "path": "embedding",
                        "numDimensions": 3,
                        "similarity": "cosine",
                    }
                ]
            },
        }
    )
    pipeline = [
        {
            "$vectorSearch": {
                "index": "smoke",
                "path": "embedding",
                "queryVector": VEC,
                "numCandidates": 10,
                "limit": 1,
            }
        }
    ]
    _wait_queryable(coll, "smoke")
    hits = list(coll.aggregate(pipeline))
    assert [h["_id"] for h in hits] == [1]
