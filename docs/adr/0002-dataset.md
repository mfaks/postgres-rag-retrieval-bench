# 0002. Use `KShivendu/dbpedia-entities-openai-1M`, subsampled, as the vector source

Status: accepted (final split pending the pilot, see Open)

## Decision

All vectors come from `KShivendu/dbpedia-entities-openai-1M` on Hugging Face (MIT on the card): 1536-dim `text-embedding-ada-002` embeddings of DBpedia entities. The loader draws a seeded random sample across all 26 shards, which is the entity text from `BeIR/dbpedia-entity` (cc-by-sa-4.0). The requirements are in the **Data** section of `docs/methodology.md` (build guide Phase 1).

## Why

- Only candidate B meets every requirement: an explicit license, 1536 dims (the guide's schema, no pgvector `halfvec` workaround), and a footprint that fits 4 CPU / 8g with cache headroom.
- No embedding model runs in the measured path.
- pgvector has been benchmarked on this data before (README link; the blog was not read).

## Considered options

Checked 2026-10-18 against the dataset cards. Sizes are float32 heap plus HNSW index in pgvector, with an assumed 150 B per vector of graph (unverified).

| | A: Qdrant `text-embedding-3-small` 100K | B: KShivendu ada-002 1M (chosen) | C: Qdrant `text-embedding-3-large` 1M |
|---|---|---|---|
| URL | `huggingface.co/datasets/Qdrant/dbpedia-entities-openai3-text-embedding-3-small-1536-100K` | `huggingface.co/datasets/KShivendu/dbpedia-entities-openai-1M` | `huggingface.co/datasets/Qdrant/dbpedia-entities-openai3-text-embedding-3-large-3072-1M` |
| License | none declared | MIT | Apache-2.0 |
| Vectors | 100K | 1M | 1M |
| Dimension | 1536 | 1536 | 3072 (plus an ada-002 1536 column) |
| Parquet size | 1.65 GB | 9.5 GB, 26 shards | 24.8 GB, 63 shards |
| Heap + index | 1.24 GB at 100K | 3.8 GB at 300K | 9.3 GB at 500K |
| Verdict | exactly the minimum, no room to split; lineage unverified | fits | 3072 dims exceed pgvector's 2,000-dim index limit; over 8g at 500K; its 1536 column duplicates B |

The Cohere `wikipedia-22-12-simple-embeddings` set (about 486K x 768) was the natural fit but is unreachable on Hugging Face (401). The ANN-Benchmarks GloVe sets were not assessed.

## Decisions

- **Model and dimension.** Keep 1536. The run manifest records the model as `text-embedding-ada-002`.
- **License.** Accept the MIT label on a derived work, with the chain unverified. Credit DBpedia/BeIR and OpenAI in the results. **The repo never redistributes the vectors**, only derived results.
- **Realism.** The dataset supplies vectors only. Memory semantics come from the synthetic session layer. State in the README that entity text is not agent-memory-like.
- **Pipeline order.** The loader runs these steps in this order:
  1. Load the full set.
  2. Validate row count and dimension. Fail the run on a mismatch.
  3. Record norm stats (and the duplicate-id count) on the raw vectors.
  4. Draw a seeded random sample across all shards, oversampled by about 4% over the target total (about 312K for the 300K default).
  5. Drop exact duplicate vectors and record the count. Duplicates create ties in exact top-k and make recall ambiguous.
  6. Trim to the target size with the same seed.
  7. L2-normalize all vectors, as the Data section requires.
  8. Split and assign sessions.

  The seed, the norm stats and the dropped count go in the manifest.
- **Fallback.** If B fails validation, reopen the search. Do not use C's ada-002 column (25 GB for the same vectors).
- **Split.** Disjoint base, held-out and query sets by seeded shuffle. Provisional: 200K base, 95K held-out, 5K query (300K total). Base stays at 200K. If the pilot shows the held-out pool is too small, grow the total (up to about 400K), not shrink base.
- **Sessions.** About 1,000 sessions with Zipf (s = 1.0) sizes over base and held-out vectors in proportion. E2's heavy session is the largest and its light session is the median-ranked one, both fixed by seed. The loader computes the actual heavy and light sizes and records them in the manifest. They are not hard-coded here.
- **Agent sessions.** `pick_sessions(n_agents)` samples existing base sessions weighted by size, without replacement, with a fixed seed. Agents search and write their own session's memories, which is the agent-memory pattern being measured. Fresh sessions start empty and would break filtered-search realism.
- **Held-out pool.** One global pool. Each agent draws a disjoint slice of floor(pool / agents) and writes under its own picked session. A run fails fast if an agent's planned writes exceed its slice. Held-out vectors carry session labels (Phase 1), but they are **unused at write time** and live only in the manifest.
- **Ground truth.** Exact top-k (k = 10) per (session, query), computed offline over base only. It is not recomputed per run.
- **Reset rule.** Every run starts from the base state: delete rows with id above the max base id, so held-out vectors are reused across runs and repeats. Deletes alone leave dead index entries, so reset is also: pgvector, `VACUUM` (reindex if bloat remains); Mongo, wait until the search index is queryable and caught up. Both then check the row count. If cleanup is too slow, rebuild from a snapshot.

## Deviations from `docs/methodology.md` and the build guide

- **Warm-up by ops.** The methodology says to discard the first minute. Closed-loop E3 runs are sized by ops per agent so that agents x write ratio x ops fits the held-out pool, and warm-up is the first fraction of each agent's ops. A time-based minute would consume too much of the pool. The fraction is set by the pilot.
- **Reset rule.** Neither document defines one. See above.
- **Clean-base rule.** Recall is measured only in E1/E2, which run on a clean base with no writes. E3 measures latency at the matched-recall parameters and E4 checks the probe's own id, so inserted held-out rows never affect recall. The methodology does not state that E1/E2 run without writes. This ADR makes it a rule.

## Limits

- Ada-002 vectors of DBpedia entity text, a 2023 model. Recall behavior may differ from real agent memories.
- The MIT label is the uploader's claim. The README's `num_bytes` metadata is wrong, so the files are validated on load.
- OpenAI's terms-of-use page returned 403, so only the docs statement on output ownership was read.
- The 150 B per vector HNSW overhead is an assumption.
- Measured by the loader (seed 42, default split): raw norms range 0.9999998 to 1.0000001, so the files are already unit norm. There are 0 duplicate ids and 0 duplicate vectors in the 312K sample. The heavy session has 26,718 base and 12,691 held-out vectors; the light session has 53 base and 25 held-out.

## Open

- **Split sizes are configurable.** #3 implements them in `config/experiments.yaml`, with defaults of 300K total, 200K base, 95K held-out and 5K query. The pilot at the start of #7 may change the config and amend this ADR.
- **The pilot sets the final split.** It measures the real write rate for the largest E3 point (128 agents, write ratio 0.8) and sizes ops per agent, the warm-up fraction and the held-out pool from it. With the guide's roughly 50 ms exponential think time, the largest point may exceed 95K held-out vectors.
- **The pilot also records peak container memory.** At a 400K total the table reaches about 390K rows during the largest run, about 5 GB by the estimate above. If memory is tight, shorten the measured window or lower the top agent count before growing the dataset.
