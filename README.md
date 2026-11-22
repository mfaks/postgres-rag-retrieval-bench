# postgres-rag-retrieval-bench

For RAG retrieval in a stock Postgres, how do keyword, vector and hybrid search compare on retrieval quality and latency? And does the answer change with the data?

Status: in progress. No results yet.

## Anthropic's Contextual Retrieval is the model for this project

[Introducing Contextual Retrieval](https://www.anthropic.com/news/contextual-retrieval) (Anthropic, September 19, 2024) argues that embeddings alone miss exact matches. Its example is a query for "Error code TS-999": an embedding model finds content about error codes in general but can miss the exact `TS-999` match. The post's fix is to run BM25 beside embeddings, merge the two result lists with rank fusion, and optionally rerank. Measured as 1 − recall@20 and averaged over codebases, fiction, arXiv papers and science papers, its pipeline cut retrieval failures from 5.7% to 2.9% (contextual embeddings plus contextual BM25), and to 1.9% with reranking.

Every number in the post includes contextual chunks: an LLM writes 50 to 100 tokens of context for each chunk before indexing. The post gives no number for plain embeddings plus plain keyword search. That plain hybrid is what most teams can build today, inside the Postgres they already run. This project measures it.

| Anthropic's design | This project |
|---|---|
| BM25 for exact matches | Postgres built-in full-text search (`tsvector`, GIN, `ts_rank_cd`). Not true BM25. |
| Embeddings for semantic matches | pgvector HNSW over sentence-transformers embeddings |
| Rank fusion of both lists | Reciprocal rank fusion in one SQL query |
| 1 − recall@20 across four domains | nDCG@10 and recall@20 on two BEIR datasets with labelled relevance (qrels) |
| Contextual chunks written by an LLM | Not used: plain chunks only |
| Reranking the top 150 | Local cross-encoder (`bge-reranker-base`) reranks the top 100 hybrid results |

**What this project does not cover.** Contextual chunks, hosted rerankers, true BM25, embedding-model comparisons, answer generation, and scale beyond one node. It measures one retrieval layer of a RAG system, carefully. It does not reproduce Anthropic's pipeline.

## Design

- **Data:** BEIR SciFact (about 5k scientific abstracts, 300 test queries) and FiQA (57,638 financial posts, 648 test queries). Each ships relevance labels.
- **Methods:** keyword (full-text), vector (pgvector HNSW) and hybrid (RRF, k = 60), each one SQL query against the same table, plus hybrid + rerank (a local cross-encoder reorders the top 100 hybrid results).
- **Metrics:** nDCG@10 and recall@20 with bootstrap confidence intervals, and p50 query latency.
- **Reference:** published BM25 nDCG@10 for both datasets, from the [BEIR paper](https://arxiv.org/abs/2104.08663), quoted, not rerun.

Details are in [`docs/methodology.md`](docs/methodology.md). Decisions are in [`docs/adr/`](docs/adr/).

## Run

```sh
make up     # start Postgres with pgvector and record the environment
make test   # unit tests and a database smoke test
```

## Limitations

- Keyword search uses `ts_rank_cd`, not BM25, so keyword scores are likely a lower bound.
- One embedding model. Another model can change the vector and hybrid numbers.
- Reranking only reorders the top 100 hybrid results, so it cannot recover documents hybrid search missed.
- Single node and small corpora. Results describe this scale only.
- Docker Desktop on macOS adds a VM layer to latency.
