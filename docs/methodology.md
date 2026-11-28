# Methodology

Read this before choosing infrastructure or designing an experiment. Scope and the reasons for it are in `docs/adr/0001-replicate-contextual-retrieval.md`. Terms are defined in `GLOSSARY.md`. Record deviations as new ADRs in `docs/adr/`, starting at 0002.

## Question

In the Postgres a team already runs, how much does each Contextual Retrieval technique add in retrieval quality, and what does it cost in latency and dollars?

Everything here is a hypothesis. Reports state what was measured, including results that contradict the published numbers.

## Data

- Codebase dataset from the Claude cookbook (MIT), commit `8ad5de647d4f0f50c95d74aabc8aa20a3f70cdd3`, files `capabilities/contextual-embeddings/data/codebase_chunks.json` and `evaluation_set.jsonl`. 90 files from 9 repositories, 737 chunks, 248 queries. Most queries have one golden chunk, 28 have 2 to 7.
- Downloads go to `data/codebase/` (gitignored).

## Techniques

Each technique runs against the same Postgres table, in the pinned `pgvector/pgvector` image with no other extensions.

1. Vector: exact scan, cosine distance on L2-normalized vectors, no vector index.
2. Contextual vector: an LLM writes a short context for each chunk from its whole document. The context is prepended to the chunk before embedding.
3. Hybrid: vector and full-text search (`websearch_to_tsquery`, GIN, `ts_rank_cd`), 150 candidates each, fused with the cookbook's formula (score = 0.8 / vector rank + 0.2 / keyword rank, ranks from 1) in one SQL query.
4. Contextual hybrid: technique 3 over contextual chunks. Full-text search indexes the chunk and its context.
5. Hybrid + rerank: the top 100 results of technique 3, reordered by `cohere/rerank-v3.5`.
6. Contextual hybrid + rerank: technique 5 over contextual chunks.

## Models

All through OpenRouter, with `OPENROUTER_API_KEY` from `.env`.

- Main embedding model: `mongodb/voyage-4`, for techniques 1 to 6.
- Embedding sweep on techniques 1 to 4: `mongodb/voyage-4`, `baai/bge-base-en-v1.5`.
- Context writer: `anthropic/claude-haiku-5.5` with prompt caching.
- Reranker: `cohere/rerank-v3.5`.

## Metrics

- Pass@5, Pass@10, Pass@20, as the cookbook computes them (per query, the share of golden chunks in the top k, averaged).
- Bootstrap 95% confidence intervals over queries for every Pass@k number.
- Report each step's gain next to the cookbook's gain for the same step. Absolute scores are not comparable.
- Latency: p50 of the SQL query per technique, at least 3 repeats. Rerank latency once, on 50 queries, network included.
- Cost: indexing cost and per-query cost in dollars, from API token and search counts.
- Reference: the cookbook's published Pass@k per stage. Quoted, not rerun.

## Rules

- A unit test checks Pass@k against a port of the cookbook's `evaluate_retrieval` on a fixture before any result is reported.
- Contexts go to `cache/llm/` and rerank results to `cache/rerank/` (both committed). Embeddings go to `cache/embeddings/` (gitignored). Record model name, run date and token or search counts. Never call a model when the cache has the answer. Embedding and context writing are not in the measured path.
- Each run writes `results/<run_id>/` with one CSV of per-query results and its own `env.json` (from `bench.env.write_env`). `run_id` is the UTC start time. Never pre-aggregate.
- Same table, same machine and a pinned image tag for every technique.
- Warm the Postgres cache before timing.

## Known limitations to carry into the README

- `ts_rank_cd` is not BM25, so keyword and hybrid scores are not a like-for-like match with the cookbook's Elasticsearch BM25.
- The reranker is `rerank-v3.5` over fused results. The cookbook uses `rerank-english-v3.0` over contextual vector results.
- Reranking only reorders the top 100 hybrid results, so it cannot recover chunks hybrid search missed.
- The cookbook embeds with `voyage-2`. This project uses `voyage-4`, so baseline numbers can differ.
- Hosted models cannot be pinned. Results are tied to the run date.
- One dataset of 737 chunks. Results describe this scale and domain only.
- Docker Desktop on macOS adds a VM layer to SQL latency. Rerank latency is mostly network.
