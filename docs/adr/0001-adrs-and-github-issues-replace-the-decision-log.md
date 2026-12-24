# ADRs and GitHub Issues replace the decision log and handoff files

Until 10 Dec 2026 every decision was a numbered row (D001-D233) in `planner/01_Decisions_Log.csv`, and every approved plan was a handoff file (H1, H2, ...). Both came from the spreadsheet era: the CSV mixed lasting architecture with one-off fixes and report tweaks, and handoff files went stale outside any tracker. We now record only decisions that are hard to reverse, surprising, and a real trade-off, as ADRs in `docs/adr/`; plans and work items are GitHub Issues on the project board, closed by the PR that does them; terms live in the root `GLOSSARY.md`; shipped changes go in `CHANGELOG.md`.

## Consequences

- The CSV and `docs/handoffs/` are deleted. The rules still in force were rewritten as ADRs 0002-0025, each naming the D numbers it replaces; how to find an old D number is in `README.md`.
- The code says *what* the app does; an ADR says *why*.

_No rule test: a process or hosting decision, nothing in the code computes it._
