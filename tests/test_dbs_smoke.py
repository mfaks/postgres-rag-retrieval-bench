"""Insert one row in each DB and vector-search it. Needs `make up`."""

import time

import asyncpg
import pymongo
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


def test_mongo_insert_and_search():
    client = pymongo.MongoClient(
        "mongodb://root:bench@localhost:27017/?authSource=admin&directConnection=true"
    )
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
    deadline = time.time() + 120  # mongot builds the index asynchronously
    while time.time() < deadline:
        try:
            hits = list(coll.aggregate(pipeline))
        except pymongo.errors.OperationFailure:
            hits = []
        if hits:
            break
        time.sleep(2)
    assert [h["_id"] for h in hits] == [1]
