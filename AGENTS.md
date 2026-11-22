# Agent guidelines

## Commits

Follow [Conventional Commits](https://www.conventionalcommits.org/): `<type>(<optional scope>): <summary>`.

- Types: `feat`, `fix`, `docs`, `test`, `refactor`, `perf`, `chore`, `build`.
- Scope is the area touched: `readme`, `bench`, `retrieval`, `compose`, `adr`.
- Summary in the imperative, lowercase, no trailing period, under about 72 characters.
- Breaking changes: add `!` after the type or a `BREAKING CHANGE:` footer.
- Reference the issue in the body or footer: `Refs #12`, `Closes #12`.
- PR titles use the same format, since PRs are squash-merged.
- Example: `feat(retrieval): add hybrid rrf query`.

## Checks

There is no CI, to avoid Actions charges on this private repo. A pre-push hook starts Postgres and runs `make lint` and `make test`. Enable it once per clone with `make hooks`. Docker must be running to push.
