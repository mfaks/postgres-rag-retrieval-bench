# 0001. Pivot to hybrid retrieval in stock Postgres

Status: accepted

## Decision

The project stops comparing pgvector and MongoDB as agent memory under concurrent load. It now asks: for RAG retrieval in a stock Postgres, how do keyword, vector and hybrid search compare on quality and latency?

- One database: the `pgvector/pgvector` image, with no other extensions. Keyword search uses Postgres built-in full-text search, not BM25.
- Two BEIR datasets (SciFact, FiQA). Quality is scored against their qrels. No LLM is in the eval.
- Three methods: keyword, vector (HNSW) and hybrid (reciprocal rank fusion).
- Embeddings come from one local sentence-transformers model, so anyone can rerun without an API key.

Earlier ADRs (MongoDB Atlas Local, the DBpedia dataset, the database-layer-only scope) are deleted. Git history keeps them. The repo is renamed to `postgres-rag-retrieval-bench`.

## Why

- Anthropic's Contextual Retrieval post shows that keyword search plus embeddings beats embeddings alone, but every number it reports includes LLM-written chunk context. Plain hybrid search in the Postgres teams already run is unmeasured there.
- The previous plan needed two engines, a concurrent load generator, open-loop scheduling and resource parity. Most of that work went into making a two-engine latency comparison fair, not into the question.
- Labelled qrels make the eval deterministic and free to rerun.

## Not doing

- ParadeDB `pg_search` (true BM25): a new image and an unverified pgvector pairing. The README quotes published BM25 numbers instead.
- Rerankers, contextual chunks, a third dataset, HNSW sweeps, index size and build time, p99 latency.

## Consequences

- `bench/data.py`, its tests, the Mongo service, the CI compose override, the compose resource-limit tests, named configs and Parquet output are removed.
- Issues #4 to #9 are closed; #13 is rescoped.
