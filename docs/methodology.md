# Methodology

Read this before choosing infrastructure or designing an experiment. Scope and the reasons for it are in `docs/adr/0003-replicate-contextual-retrieval.md`. Terms are defined in `GLOSSARY.md`. Record deviations as new ADRs in `docs/adr/`.

## Question

In the Postgres a team already runs, how much does each Contextual Retrieval technique add in retrieval quality, and what does it cost in latency and dollars?

Everything here is a hypothesis. Reports state what was measured, including results that contradict the published numbers.

## Data

- Codebase dataset from the Claude cookbook: 737 chunks from 9 codebases, 248 queries, one golden chunk per query. Primary.
- BEIR SciFact: about 5k abstracts, 300 test queries, qrels. Test split only. Secondary, for techniques 1, 3 and 5.

## Techniques

Each technique is measured against the same Postgres table, in the pinned `pgvector/pgvector` image with no other extensions.

1. Vector: pgvector HNSW, cosine distance on L2-normalized vectors. `m = 16`, `ef_construction = 64`, `ef_search = 200`.
2. Contextual vector: an LLM writes a short context for each chunk from its whole document. The context is prepended to the chunk before embedding.
3. Hybrid: vector and full-text search (`websearch_to_tsquery`, GIN, `ts_rank_cd`), 150 candidates each, merged by weighted RRF (k = 60, 0.8 vector, 0.2 keyword) in one SQL query.
4. Contextual hybrid: technique 3 over contextual chunks. Full-text search indexes the chunk and its context.
5. Hybrid + rerank: the top 100 results of technique 3, reordered by `BAAI/bge-reranker-base` (revision pinned) in Python.
6. Contextual hybrid + rerank: technique 5 over contextual chunks.
7. Optional, summary index: an LLM writes one summary per document. Retrieve documents by summary, then return their chunks.

Techniques 2, 4, 6 and 7 run on the codebase dataset only.

## Models

- Embeddings and LLM calls go through OpenRouter, or Voyage's own API for Voyage models. The key lives in `.env`.
- One main embedding model for the whole ladder.
- Model sweep on techniques 1 and 2, codebase dataset only: `BAAI/bge-small-en-v1.5` (local), one Voyage model, one more hosted model.
- Context and summary writer: Claude Haiku with prompt caching, or a cheaper model if the budget needs it.

## Metrics

- Codebase: Pass@5, Pass@10, Pass@20.
- SciFact: nDCG@10 and recall@20 against qrels.
- Bootstrap 95% confidence intervals over queries for every quality number.
- Latency: p50 per technique, at least 3 timing repeats. Techniques 5 and 6 include the hybrid query and the reranking step. Record the reranker device.
- Cost: one-off indexing cost and per-query cost in dollars, from API token counts.
- Reference: the cookbook's published Pass@k per stage, and BM25 nDCG@10 for SciFact from the BEIR paper. Quoted, not rerun.

## Rules

- Cache every LLM output and embedding with model name, version or date, and token counts. The eval must rerun from the cache with no API key. Embedding and context writing are not in the measured path.
- Same table, same machine and a pinned image tag for every technique. Record hardware in `results/env.json` per run.
- Warm the cache before timing. State whether the data fits in memory.
- Check HNSW once against an exact scan, so vector quality is not an index artefact. Report the result in one README sentence.
- One script writes one CSV of per-query results. Never pre-aggregate.

## Known limitations to carry into the README

- `ts_rank_cd` is not BM25, so keyword and hybrid scores are likely a lower bound against the cookbook's Elasticsearch BM25.
- The reranker is local, not the cookbook's Cohere model.
- Reranking only reorders the top 100 hybrid results, so it cannot recover documents hybrid search missed.
- Hosted embedding models cannot be pinned. Results are tied to the run date.
- Single node, small corpora. Results describe this scale only.
- Docker Desktop on macOS adds a VM layer to latency. Note it when it applies.
