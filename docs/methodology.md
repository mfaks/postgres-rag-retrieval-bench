# Methodology

Read this before choosing infrastructure or designing an experiment. Scope and the reasons for it are in `docs/adr/0003-replicate-contextual-retrieval.md`. Terms are defined in `GLOSSARY.md`. Record deviations as new ADRs in `docs/adr/`, starting at 0004.

## Question

In the Postgres a team already runs, how much does each Contextual Retrieval technique add in retrieval quality, and what does it cost in latency and dollars?

Everything here is a hypothesis. Reports state what was measured, including results that contradict the published numbers.

## Data

- Codebase dataset from the Claude cookbook (MIT), commit `8ad5de647d4f0f50c95d74aabc8aa20a3f70cdd3`, files `capabilities/contextual-embeddings/data/codebase_chunks.json` and `evaluation_set.jsonl`. 90 files from 9 repositories, 737 chunks, 248 queries. Most queries have one golden chunk, 28 have 2 to 7. Primary.
- BEIR SciFact: about 5k abstracts, 300 test queries, qrels. Test split only. Secondary, for techniques 1, 3 and 5.
- Downloads go to `data/<dataset>/` (gitignored).

## Techniques

Each technique is measured against the same Postgres table, in the pinned `pgvector/pgvector` image with no other extensions.

1. Vector: pgvector HNSW, cosine distance on L2-normalized vectors. `m = 16`, `ef_construction = 64`, `ef_search = 200`.
2. Contextual vector: an LLM writes a short context for each chunk from its whole document. The context is prepended to the chunk before embedding.
3. Hybrid: vector and full-text search (`websearch_to_tsquery`, GIN, `ts_rank_cd`), 150 candidates each, fused with the cookbook's formula (score = 0.8 / vector rank + 0.2 / keyword rank, ranks from 1) in one SQL query.
4. Contextual hybrid: technique 3 over contextual chunks. Full-text search indexes the chunk and its context.
5. Hybrid + rerank: the top 100 results of technique 3, reordered by `BAAI/bge-reranker-base` (revision pinned) in Python.
6. Contextual hybrid + rerank: technique 5 over contextual chunks.
7. Optional, summary index: an LLM writes one summary per document. Retrieve documents by summary, then return their chunks.

Techniques 2, 4, 6 and 7 run on the codebase dataset only.

## Models

- Every hosted call goes through OpenRouter with `OPENROUTER_API_KEY` from `.env`.
- Main embedding model: `mongodb/voyage-4`, for the whole ladder.
- Model sweep on techniques 1 and 2, codebase dataset only: `BAAI/bge-small-en-v1.5` (local), `mongodb/voyage-4`, `google/gemini-embedding-001`.
- Context and summary writer: `anthropic/claude-haiku-5.5` with prompt caching.

## Metrics

- Codebase: Pass@5, Pass@10, Pass@20, as the cookbook computes them (per query, the share of golden chunks in the top k, averaged).
- SciFact: nDCG@10 and recall@20 against qrels.
- Bootstrap 95% confidence intervals over queries for every quality number.
- Latency: p50 per technique, at least 3 timing repeats. Techniques 5 and 6 include the hybrid query and the reranking step. Record the reranker device.
- Cost: one-off indexing cost and per-query cost in dollars, from API token counts.
- Reference: the cookbook's published Pass@k per stage, and BM25 nDCG@10 for SciFact from the BEIR paper. Quoted, not rerun.

## Rules

- LLM outputs go to `cache/llm/` (committed) and embeddings to `cache/embeddings/` (gitignored), each with model name, run date and token counts. Never call a hosted model when the cache has the answer. Embedding and context writing are not in the measured path.
- Each run writes `results/<run_id>/` with one CSV of per-query results and its own `env.json` (from `bench.env.write_env`). `run_id` is the UTC start time. Never pre-aggregate.
- Same table, same machine and a pinned image tag for every technique.
- Warm the cache before timing. State whether the data fits in memory.
- Check HNSW once against an exact scan, so vector quality is not an index artefact. Report the result in one README sentence.

## Known limitations to carry into the README

- `ts_rank_cd` is not BM25, so keyword and hybrid scores are not a like-for-like match with the cookbook's Elasticsearch BM25.
- The reranker is local and reranks fused results. The cookbook uses Cohere over contextual vector results.
- Reranking only reorders the top 100 hybrid results, so it cannot recover documents hybrid search missed.
- The cookbook embeds with `voyage-2`. This project uses `voyage-4`, so baseline numbers can differ from the cookbook's.
- Hosted embedding models cannot be pinned. Results are tied to the run date.
- Single node, small corpora. Results describe this scale only.
- Docker Desktop on macOS adds a VM layer to latency. Note it when it applies.
