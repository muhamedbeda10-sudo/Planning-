# Architecture decisions

This file is the one place for how ADRs work; other docs point here.

- One file per decision: `NNNN-slug.md`; the next number is the highest here + 1.
- Write one only when the decision is hard to reverse, surprising without context, and a real trade-off. A title and a paragraph is enough; add "Considered Options" or "Consequences" only when they say something.
- When a decision changes, write a new ADR that says `Supersedes ADR NNNN`, names the old approach in its Considered Options, and carries over the old one's `Formerly` line; then delete the old file (git keeps it).
- Older code comments and test names cite `D` numbers from the retired decision log: `grep -r D133 docs/adr` finds the ADR that replaced it. A D number with no ADR is history: `git show 6cb85a2:planner/01_Decisions_Log.csv`.
