# A running plan keeps its days to come; every paper cut for the MO counts

Review 10-12, PLN-2 (#255); Beda 10-12 on a card (#293): the planner's backlog subtracts everything cut for the MO, inside or outside an accepted plan's window.

Building next week's plan while the accepted plan A still has days to cut credited A only with what was cut so far: all of A's remaining units became the new plan B's backlog, A's rows turned `carried`, and what A cut afterwards counted for nothing (the planner read open plans only, the app counted papers only inside A's window, which ended when B came onto the machines). The same units were planned twice.

Now:

- **A plan still running keeps its days to come.** When a plan reads the backlog, an accepted plan's rows give only what it owes for its days before that day (planned less cut less the units its workshop file puts on that day or later; overflow past its last day is owed at once). The build day is recorded (`backlog_as_of`) and the accept reads the backlog as of that day too, so ADR 0030's check compares like with like.
- **A carry can be partial.** The units B takes go on A's row as `carried_units`; the row stays open with the units of its days to come and keeps taking actual cuts, up to what it still holds (planned less carried). A row is `carried` only when a plan took all it had left; `carried_to_plan` names the latest plan that took units (the audit log has each carry).
- **Every paper for the MO counts, once.** Production Control sends, besides each plan's own units, each order's item's complete units across all the plans the planner asks about: every cutting paper with no window end, on any of their lines, each paper once: a line takes papers only from its own plan's start (a later plan's workbook already took off what was cut before it), a paper for an MO on none of these plans stays out, and pieces carried onto a plan from one of these plans are not counted again. The planner shares them out oldest plan first, earliest due first, so what one plan's rows cannot hold (units it handed on) is credited to the plan that took them. An older Production Control without that list leaves each plan its own units.
- Pieces cut ahead for a row whose plan still runs stay with it; they are not given to the new plan.

## Considered Options

- Only warn when the accepted plan still has days to come: rejected, the double plan still happens.
- Count each plan's papers without its window's end, plan by plan: rejected, a paper that fits two plans' lines would count for both.
- The Plan Tracker's cut to date per MO, with no plan lines: rejected for now, it counts cuts made before the plan's workbook was issued, which its balances already took off.
