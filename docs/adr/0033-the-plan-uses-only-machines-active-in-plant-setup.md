# The plan puts work only on the machines active in Plant setup

Review 10-12, PLN-3 (#256). Builds on the planner's machine list (then Plant setup's; since ADR 0110 the planner's own `02_Machines/machines.csv`, its `active` column).

The plan build had its machines written in (Bodor 1 and 2, Hegstar, Saw, Fin machine): a machine switched off in Plant setup still got half the nests, and the only sign was Capacity 0. Now the planner reads Plant setup fresh at every build and passes each plan code's active flag to the engine (`PLAN_MACHINES`, kept in the build folder as `machines.json` and in its build record):

- the Bodor assignment uses only the active Bodors; one active Bodor takes the whole day. With none active, both are kept so the plan is still made and its release check fails;
- a part either Hegstar or Saw can make goes to the other one when its own is off;
- release item 3 fails on every row on a machine Plant setup has inactive, so such a plan cannot be released. A machine with no plan code in Plant setup (today the Saw) is only an information line, so the build does not stop on a list not filled in yet; active plan codes the build cannot use yet (a new laser) are noted the same way;
- a failed read stops the build; Production Control not connected, or no plan codes at all, means every machine as before;
- Generate nesting keeps the preview's list, so the nested plan is the plan the preview showed.

## Considered Options

- Fail release on a machine with no plan code too: rejected for now, the Saw has none and every plan would stop.
- Lower the day's capacity when one Bodor is off: left for later; the plan shows one Bodor's hours in the release report's Bodor hours line.

## Consequences

A new laser in Plant setup still gets no work until the engine knows its code; the release report says so. Turning a Bodor off moves its work to the other one, which can then carry more than 22 hours a day.
