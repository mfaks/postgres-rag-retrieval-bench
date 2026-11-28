# Domain docs

How agents use this repo's domain documentation.

## Before exploring, read these

- `GLOSSARY.md` at the repo root.
- `docs/adr/`. ADR 0001 is the only ADR in force and defines the scope.
- `docs/methodology.md` for the operational rules.

The repo is single-context. Code lives in `bench/`, tests in `tests/`.

## Use the glossary's vocabulary

When your output names a domain concept (in an issue title, a commit, a test name, a column name), use the term as defined in `GLOSSARY.md`. For example, write "technique", not "method", and "rank fusion", not "RRF".

If the concept you need is not in the glossary, either you are inventing language the project does not use, or there is a real gap. Add a gap to the glossary with the `mattpocock-skills:domain-modeling` skill.

## Flag ADR conflicts

If your output contradicts ADR 0001, say so explicitly instead of overriding it silently:

> _Contradicts ADR 0001 (rank fusion weights), but worth reopening because…_

Record an accepted change as a new ADR, starting at 0002.
