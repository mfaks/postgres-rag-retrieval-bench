# Methodology

Read this before choosing infrastructure or designing an experiment. Terms are defined in `GLOSSARY.md`. Record deviations as ADRs in `docs/adr/`.

## Question

For RAG retrieval in a stock Postgres, how do keyword, vector and hybrid search compare on retrieval quality and latency, and does the answer change with the dataset?

Everything here is a hypothesis. Reports state what was measured, including results that contradict expectations.

## Data

- BEIR SciFact (about 5k docs, 300 test queries) and FiQA (57,638 docs, 648 test queries). Each ships a corpus, queries and qrels. Use the test split only.
- Embed the corpus and queries once with sentence-transformers (`BAAI/bge-small-en-v1.5`). Pin the model revision, cache the vectors and record both. Embedding is not in the measured path.

## Methods

Each method is one SQL query against the same table, in the `pgvector/pgvector` image with no other extensions.

1. Keyword: Postgres full-text search with `websearch_to_tsquery`, a GIN index and `ts_rank_cd`. This is not true BM25.
2. Vector: pgvector HNSW, cosine distance on L2-normalized vectors. Fixed settings: `m = 16`, `ef_construction = 64`, `ef_search = 100`.
3. Hybrid: methods 1 and 2 merged by reciprocal rank fusion (k = 60, equal weights) in one query.
4. Hybrid + rerank: the top 100 results of method 3, reordered by a local cross-encoder (`BAAI/bge-reranker-base`, revision pinned). Reranking runs in Python, outside Postgres. See ADR 0002.

## Metrics

- Quality: nDCG@10 (the BEIR standard) and recall@20 (comparable with Anthropic's 1 − recall@20), computed against qrels, with bootstrap 95% confidence intervals over queries.
- Latency: p50 per method, from at least 3 timing repeats. For method 4, latency includes the hybrid query and the reranking step. Record the reranker device.
- Reference: published BM25 nDCG@10 for both datasets from the BEIR paper, quoted, not rerun.

## Rules

- Same table, same machine and a pinned image tag for every method. Record hardware in `results/env.json` per run.
- Warm the cache before timing. State whether the data fits in memory.
- Check HNSW once against an exact scan on FiQA, so vector quality is not an index artefact. Report the result in one README sentence.
- One script writes one CSV of per-query results. Never pre-aggregate.

## Known limitations to carry into the README

- `ts_rank_cd` is not BM25, so keyword scores are likely a lower bound.
- Single node, small corpora. Results describe this scale only.
- One embedding model. Another model can change the vector and hybrid numbers.
- Docker Desktop on macOS adds a VM layer to latency. Note it when it applies.
