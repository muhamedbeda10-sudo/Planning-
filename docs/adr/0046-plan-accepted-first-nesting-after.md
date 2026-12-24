# A plan is accepted without its nesting; the nesting is built on it after, day by day

Beda 12-12 (thread "Fix app nesting quality rules", #428 / #429, on a card): "the plan alone, and the nesting after it". Until now the planner refused to accept a plan with no nesting ("Generate nesting first": a preview was never accepted), so a week's plan waited for a full nesting run (minutes per day) before its units, complete sets and due dates were the plan being cut.

## Decision

1. **Accept without nesting.** A scheduler (auto) build whose release check is OK is accepted with or without nesting: its days, units, complete sets and due dates become the plan being cut (open demand). The approval card of Production Control (`propose_accept_plan`) offers it the same way.
2. **Generate nesting on the plan makes a linked build.** The nesting build keeps the plan's days and quantities (it reuses the plan's backlog files and pinned scheduler, as before) and records `nest_of` = the plan's run id. It can be made for chosen days, one day at a time.
3. **One record: the plan's.** A nesting build is never accepted itself: the plan is. While the plan is accepted, its nesting answers for it: the actual cuts, the Actual cuts tab and the Machine plan's plan id are the plan's.
4. **Pieces cut ahead, per day, newest nesting.** The pieces a nesting pulls ahead from later days (`pulled_ahead.csv`, one row per cut day) are recorded on the plan (`open_demand_pieces`, source `nest <run ids>`): each day belongs to the newest done nesting that made it, recorded at the accept for nestings made before it and when each nesting finishes after it. A plan built nested in one run is not nested again (as before).
5. **Settled plans are not re-nested.** Once a later plan took the plan's backlog, Generate nesting is refused and a nesting finishing after that is not linked (said on the build): the next plan was built on those pieces. Live machine cuts arriving during the week do not stop it.

On Production Control, a planner plan brought onto the machines more than once (its preview, then its nestings) counts every import in its own window (an import replaces the older ones from its first day, as before).

## Considered options

- **Keep "nesting first".** Rejected: the plan (what to make, when) should not wait for the sheets; nesting only decides how each day is cut.
- **Re-accept the nested build in place of the plan.** Rejected: two records of one week's units, and an accept is one per plan (ADR 0030).

## Consequences

- Nesting never changes a day or a quantity of an accepted plan; only the pieces it cuts ahead of later days are recorded.
- A nesting that fails after the accept leaves the plan as it is; its error is on the build.
- Transformers only: LV and MB have no cutting planner (ADR 0026).
