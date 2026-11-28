# Agent guidelines

## Commits

Follow [Conventional Commits](https://www.conventionalcommits.org/): `<type>(<optional scope>): <summary>`.

- Types: `feat`, `fix`, `docs`, `test`, `refactor`, `perf`, `chore`, `build`.
- Scope is the area touched: `readme`, `docs`, `adr`, `bench`, `retrieval`, `compose`.
- Summary in the imperative, lowercase, no trailing period, under about 72 characters.
- Breaking changes: add `!` after the type or a `BREAKING CHANGE:` footer.
- PR titles use the same format, since PRs are squash-merged.
- Example: `feat(retrieval): add hybrid rank fusion query`.

## Checks

There is no CI, to avoid Actions charges on this private repo. A pre-push hook starts Postgres and runs `make lint` and `make test`. Enable it once per clone with `make hooks`. Docker must be running to push.

## Issue tracker

Issues are tracked in GitHub Issues on mfaks/postgres-rag-retrieval-bench, managed with the `gh` CLI. See `docs/agents/issue-tracker.md`.

## Triage labels

Uses the five default triage labels (needs-triage, needs-info, ready-for-agent, ready-for-human, wontfix). See `docs/agents/triage-labels.md`.

## Scope and methodology

Scope is `docs/adr/0001-replicate-contextual-retrieval.md`, the only ADR in force. Read `docs/methodology.md` before choosing infrastructure or designing an experiment, and record deviations as new ADRs in `docs/adr/`, starting at 0002.

## Domain docs

Single-context: one `GLOSSARY.md` and `docs/adr/` at the repo root. See `docs/agents/domain.md`.
