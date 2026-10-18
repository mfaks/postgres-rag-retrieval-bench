# 0001. Run MongoDB as a single `mongodb-atlas-local` container

Status: accepted

## Decision

Mongo runs as one container, `mongodb/mongodb-atlas-local:8.3.8-20261014T135244Z`, with the same limits as pgvector (4 CPU / 8g; 2 CPU / 4g in CI via `docker-compose.ci.yml`). `/data/db` and `/data/mongot` are both persisted.

## Why

- The build guide (`spec.pdf`, local only) specifies it. It bundles mongod and **mongot** as a single-node replica set, so **Backend** setup is one service and one port.
- The fairness story is simple: each system is one container with an identical budget. mongod and mongot share Mongo's 4 CPUs while Postgres gives all 4 to one process. State this when reporting results.
- Pinned to an exact tag (not `latest`) so runs are reproducible. Image digests are recorded in `results/env.json`.

## Why not the split images

An earlier version of this PR used `mongodb-community-server` + `mongodb-community-search` with a keyfile, a one-shot replica-set init, a generated mongot password file and a mongot config mounted over the image's hardcoded path. It worked but was a lot of plumbing to maintain. It also forced a different fairness reading (equal totals across two containers) than the guide's. No benchmark claim needs the split topology.

## Limits

- **Single node, dev/test only.** Not a production topology. Production MongoDB often runs mongot on dedicated search nodes; this setup does not model that.
- Vector search is eventually consistent via mongot's change-stream sync. That is the point of E4, but it means "container healthy" does not mean "index queryable". The smoke test waits on the index's `queryable` flag.
- mongot pauses initial sync above 85% disk use by default. CI frees runner disk rather than loosening that threshold.
- The tag is a dev/test build; bump it deliberately and re-run the smoke test.

## Deviations from `docs/methodology.md`

- `results/env.json` is written by `make up`, not at the start of every run, because `bench.run` does not exist yet. Move the call into the runner when it lands.
- Docker Desktop on macOS adds a VM layer; note it in results produced there.
- `make up` returns before any search index is queryable. Benchmarks must poll `list_search_indexes()` first, as the smoke test does.
