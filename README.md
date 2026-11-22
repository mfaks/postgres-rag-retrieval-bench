# postgres-rag-retrieval-bench

A replication of Anthropic's Contextual Retrieval in the Postgres a team already runs. How much does each technique add in retrieval quality, and what does it cost in latency and dollars?

Status: in progress. No results yet.

## What this replicates

[Introducing Contextual Retrieval](https://www.anthropic.com/news/contextual-retrieval) (Anthropic, September 19, 2024) argues that embeddings alone miss exact matches. Its example is a query for "Error code TS-999": an embedding model finds content about error codes in general but can miss the exact `TS-999` match. The post adds three fixes: an LLM-written context for each chunk before indexing, BM25 beside embeddings with rank fusion, and a reranker. Measured as 1 − recall@20 across codebases, fiction, arXiv papers and science papers, the full pipeline cut retrieval failures from 5.7% to 1.9%. The post reports that the gains stack.

This project rebuilds that ladder one step at a time, inside one stock Postgres, so the gain and the cost of each step can be read off separately.

| Anthropic's design | This project |
|---|---|
| BM25 for exact matches | Postgres full-text search (`tsvector`, GIN, `ts_rank_cd`). Not true BM25. |
| Embeddings (cookbook: `voyage-2`) | pgvector HNSW over `voyage-4`, plus a sweep with `gemini-embedding-001` and local `bge-small-en-v1.5` |
| Weighted rank fusion (0.8 / 0.2) | The same formula, in one SQL query |
| Contextual chunks written by Claude Haiku | Claude Haiku 5.5 with prompt caching |
| Cohere reranker over contextual vector results | Local cross-encoder (`bge-reranker-base`) over the top 100 fused results |
| Pass@k on a codebase dataset (cookbook) | The same dataset and metric, plus nDCG@10 and recall@20 on BEIR SciFact |

**Not covered.** A second database, answer generation, RAG frameworks, hosted rerankers, true BM25, and scale beyond one node.

## Sources and inspiration

- [Introducing Contextual Retrieval](https://www.anthropic.com/news/contextual-retrieval) (Anthropic, 2024): the findings this project tests.
- [Enhancing RAG with Contextual Retrieval](https://platform.claude.com/cookbook/capabilities-contextual-embeddings-guide) (Claude cookbook): the runnable version of the post. It uses 737 chunks from 90 files in 9 repositories, and 248 queries, and reports Pass@5/10/20 at each stage: baseline, contextual embeddings, contextual BM25 hybrid and reranking. It also gives the cost of contextualizing chunks with prompt caching.
- [Retrieval Augmented Generation guide](https://github.com/anthropics/claude-cookbooks/blob/main/capabilities/retrieval_augmented_generation/guide.ipynb) (Claude cookbook): a RAG eval over the Claude docs with 100 synthetic questions. It scores retrieval (precision, recall, MRR) separately from end-to-end answers, then adds summary indexing and reranking with Claude.
- [A New Document Summary Index for LLM-powered QA Systems](https://www.llamaindex.ai/blog/a-new-document-summary-index-for-llm-powered-qa-systems-9a32ece2f9ec) (LlamaIndex): an LLM writes a summary for each document, retrieval matches the query against the summaries, and the matching document's chunks are returned.
- [BEIR](https://arxiv.org/abs/2104.08663): the SciFact dataset and the published BM25 reference numbers.

## Design

- **Data:** the cookbook's codebase dataset (737 chunks from 90 files, 248 queries, MIT license) as the primary set. BEIR SciFact (about 5k abstracts, 300 test queries) as a second domain for the steps that need no document context.
- **Ladder:** vector → contextual vector → hybrid → contextual hybrid → hybrid + rerank → contextual hybrid + rerank, and optionally a document summary index. Each step changes one thing.
- **Metrics:** Pass@5/10/20 (codebase), nDCG@10 and recall@20 (SciFact), with bootstrap confidence intervals; p50 query latency; indexing and per-query cost in dollars.
- **Reproducibility:** LLM outputs are committed under `cache/llm/`. Embeddings are cached locally and cost well under $1 to rebuild with an OpenRouter key.

Details are in [`docs/methodology.md`](docs/methodology.md). The scope decision is in [`docs/adr/0003-replicate-contextual-retrieval.md`](docs/adr/0003-replicate-contextual-retrieval.md).

## Run

```sh
make hooks  # once per clone: run lint and tests before every push
make up     # start Postgres with pgvector and record the environment
make test   # unit tests and a database smoke test
```

## Limitations

- Keyword search uses `ts_rank_cd`, not BM25, so keyword and hybrid scores are likely a lower bound against the cookbook.
- The reranker is local and reranks fused results. The cookbook uses Cohere over contextual vector results.
- The cookbook embeds with `voyage-2`, which OpenRouter does not serve. This project uses `voyage-4`.
- Reranking only reorders the top 100 hybrid results, so it cannot recover documents hybrid search missed.
- Hosted embedding models cannot be pinned. Results are tied to the run date.
- Single node and small corpora. Results describe this scale only.
- Docker Desktop on macOS adds a VM layer to latency.
