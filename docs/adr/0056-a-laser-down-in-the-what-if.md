# A laser down in the What-if

Planner audit 12-12 (#461; #496). Builds on ADR 0012 (the scheduler and its What-if), ADR 0033 (only machines active in Plant setup) and ADR 0054 (a thickness goes only on a laser that cuts it); uses the laser share and the laser time rule of #493 (ADR 0057).

Beda 12-12 ("make it do that normally"): the What-if runs the plan engine with the same rules, but knows nothing of the machines. When a laser stops, the planner has to guess how many units the other laser can take and type them as a day's capacity, and the plates only that laser cuts (over 5 mm when the 3 kW Bodor is limited) are still planned on those days. The What-if process did not even receive Plant setup's machines.

## Decision

1. **A What-if change "laser down"**: `scenario.laser_down = [{machine: plan code, from, to}]`, both days included, a Bodor's plan code (BOD1, BOD2). The engine checks it and stops the run with the reason on a wrong row.
2. **One rule** (`engine/scheduler/laser_down.py`): on a date, the lasers up are the Bodors the plan uses (active in Plant setup) less the ones down. A plate thickness one of those Bodors cuts (its Plant setup range) that no laser up cuts is **closed** that date. A thickness no active Bodor cuts even with every laser up is not closed: ADR 0054 plans it and flags it, so nothing waits for ever.
3. **A set waits, whole.** A set with a Bodor part of a closed thickness is not cut that date (`Problem.allowed`, beside the material shortage); the plan method places it on a day a laser can cut it, as it places a set held by a shortage. A set's laser thicknesses are those of its Bodor rows in the rates pass. Other sets are placed by the method as before; with nothing closed the plan is the same plan.
4. **The day's share leaves the down laser out.** What a laser up can cut stays on its day and goes to it by the build's share (`machines.share`, #493), given only the lasers up that day. A build that uses the What-if ("Use in the plan") does the same: the scheduler gets the same closed dates, and `make_demand.py` writes `laser_down.json` (plan day: plan codes down) for the plan build's share.
5. **The What-if gets Plant setup's machines** as a build does (`sched_params.machines`, given to the rates pass as `PLAN_MACHINES`), so the thickness ranges and the off machines count there too.
6. **Laser hours are shown, never a limit.** The What-if shows each laser's sheets and hours per day, before and after, with the time rule of #493, marked provisional until Beda validates the parameters. No unit moves because of hours (ADR 0012, D074). No hours are shown from the old minutes per sheet.
7. **Nesting is a tick.** Off by default; on, the What-if nests base and change with Repeat + fill by the plan's rough nesting (rectangles, each day's laser) and shows sheets per day and laser. The true-shape nest stays "Generate nesting" of a plan built with the change.
8. **The manual plan** checks a layout against the same closed dates (error "laser down").

## Considered options

- **Keep the capacity change by hand.** Rejected: Beda's ask; the planner had to guess a number the engine can work out.
- **Cut the thin parts of a held set on the other laser and the thick ones later.** Rejected: a unit would be cut over several days and a day's kits would be partial; the plan cuts complete sets a day (D025, D074).
- **Lower the day's units when the laser left is overloaded.** Left for later: it needs validated cut times; the hours are shown so the planner sees it.
- **Hours from the old minutes per sheet until #493 lands.** Rejected: Beda 12-12, no plan or figure on them.

## Consequences

- A laser down that leaves a laser able to cut every thickness moves no unit: only the share and the hours change.
- With the 6 kW Bodor down and the 3 kW limited to 5 mm, every set with a thicker plate waits for the 6 kW Bodor's return; the What-if lists them as moved and the closed thicknesses per date.
- Without a thickness range in Plant setup both Bodors cut everything, so one laser down closes nothing; both down closes every laser plate.
- Transformers only (ADR 0026): LV and MB have no cutting planner.
