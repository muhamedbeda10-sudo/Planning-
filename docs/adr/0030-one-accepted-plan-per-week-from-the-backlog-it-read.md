# One accepted plan per week, accepted only on the backlog it was built from

Review 10-12, PLN-1 (#254). Formerly D082 (only one nested build of a preview is accepted).

Accepting a plan records its units as open demand and settles the backlog it took. Two previews of one week (say by_model and complete_sets) could both be accepted, so the week's units sat in open demand twice and the next plan cut them twice; a plan built before another plan was accepted, or before new actual cuts came in, settled a backlog that was no longer there. The planner now refuses an accept, in the accept's own write transaction, when:

- another plan of the same week is already accepted: the same demand file and week sheet (the sheet picked, else the one the scheduler read, `sched_params.json`). A demand file with no week sheet is not compared by name, since it may keep its name every week. This covers D082's nested builds of one preview, which share their source;
- the backlog changed since the build: what `backlog_in.csv` and `backlog_pieces_in.csv` hold is not what the database gives now (a plan accepted meanwhile, actual cuts that moved, a conflict settled). The fix is a new build from New plan; Generate nesting on the old preview reuses its old backlog.

Production Control's accept card asks the planner first (`/api/plan/accept_check`) and is not offered while the planner would refuse; the accept checks again.

## Considered Options

- Keep only D082's check (siblings of one preview): rejected, it missed two previews of the same week.
- Re-plan at accept, settling against the backlog as it is now: rejected, the plan on paper would no longer be the plan accepted.
- Compare only the rows that changed in number, ignoring due dates and kinds: rejected for now, any change in open units either plans a part twice or loses one; the refusal says what to do.

## Consequences

A plan built while the previous plan's actual cuts are still moving may be refused at accept and must be built again. An accepted plan cannot be taken back yet (un-accept is a follow-up issue), so the refusal is the only guard against the wrong one.
