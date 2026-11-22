# Glossary

Terms as used in this repo. If code, issues or the README use a word differently, fix the word.

- **Corpus**: the 737 chunks of the codebase dataset, stored as rows in one Postgres table.
- **Chunk**: one indexed unit of text, a slice of one code file.
- **Document**: the code file a chunk came from. Contexts are written from the whole document.
- **Query**: a question from the dataset's evaluation set.
- **Golden chunk**: a chunk the dataset marks as correct for a query. Most queries have one, some have up to 7.
- **Technique**: one row of the ladder: vector, contextual vector, hybrid, contextual hybrid, hybrid + rerank, or contextual hybrid + rerank.
- **Ladder**: the six techniques in order, each adding one change to the one before.
- **Contextual chunk**: a chunk with a short LLM-written context prepended, explaining where it sits in its document. Embedded and keyword-indexed as one text.
- **Keyword**: Postgres built-in full-text search with `websearch_to_tsquery`, `tsvector`, a GIN index and `ts_rank_cd`. Not true BM25.
- **BM25**: the standard keyword ranking function. Not run here. The cookbook uses it via Elasticsearch.
- **Vector**: an exact nearest-neighbour scan with pgvector cosine distance. No vector index.
- **Hybrid**: keyword and vector result lists merged by weighted rank fusion.
- **Rank fusion**: the cookbook's formula. score = 0.8 / vector rank + 0.2 / keyword rank, ranks starting at 1, over 150 candidates from each list. Not RRF with k = 60.
- **Rerank**: `cohere/rerank-v3.5` scores each (query, chunk) pair from the top 100 hybrid results and reorders them.
- **Embedding sweep**: techniques 1 to 4 rerun with `voyage-4` and `bge-base-en-v1.5`, to see whether the gains depend on the model.
- **Pass@k**: per query, the share of its golden chunks found in the top k, averaged over queries. The cookbook's metric.
- **Step gain**: the change in Pass@k from one technique to the next. The number compared with the cookbook.
- **recall@20**: the metric behind the post's failure rate (1 − recall@20). Quoted from the post, not computed here.
