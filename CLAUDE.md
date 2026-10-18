## Agent skills

### Issue tracker

Issues are tracked in GitHub Issues on mfaks/agentic-memory-db-pressure-benchmark, managed with the `gh` CLI. See `docs/agents/issue-tracker.md`.

### Triage labels

Uses the five default triage labels (needs-triage, needs-info, ready-for-agent, ready-for-human, wontfix). See `docs/agents/triage-labels.md`.

### Commits

Use [Conventional Commits](https://www.conventionalcommits.org): `type(scope): subject`, imperative and lowercase, no trailing period, subject under 72 chars. Types: `feat`, `fix`, `docs`, `test`, `refactor`, `perf`, `build`, `ci`, `chore`. Scope is the area touched (`readme`, `bench`, `service`, `mcp`, `backends`, `compose`). Breaking changes use `!` or a `BREAKING CHANGE:` footer. Reference the issue in the body or footer (`Refs #12`, `Closes #12`). PR titles follow the same format, since PRs are squash-merged.

Examples: `docs(readme): add reproduce section`, `feat(backends): add pgvector adapter`, `ci: run smoke test on pull requests`.

### Methodology

The build guide (`spec.pdf`) is gitignored and not present in clones or worktrees. Its requirements are in `docs/methodology.md`. Read it before choosing infrastructure or designing an experiment, and record deviations as ADRs in `docs/adr/`.

### Domain docs

Single-context: one `GLOSSARY.md` and `docs/adr/` at the repo root. See `docs/agents/domain.md`.
