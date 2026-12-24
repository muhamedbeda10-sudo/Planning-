# A thickness goes only on a laser that cuts it

Planner audit 12-12 (#461; #492). Builds on the planner's machine list (Plant setup's then; the planner's own `machines.csv` since ADR 0110) and ADR 0033 (the plan puts work only on the machines active there).

Beda 12-12: the 3 kW Bodor cuts plates up to 5 mm; the other Bodor cuts every thickness. Plant setup keeps each machine's thinnest and thickest plate and sends them to the planner, but the plan build received only the active flags. Its Bodor assignment shares a day's (model, thickness) nest groups by estimated load alone, so on W50 (by model) 9.9 sheets thicker than 5 mm (653 pieces) were on Bodor 1 and 23.8 sheets (1,984 pieces) on Bodor 2: whichever of the two is the 3 kW machine, the operator had to move that work by hand, and the day sheet of each Bodor was not what it can cut.

## Decision

1. **The limit is Plant setup's thickness range** of the machine ("Thinnest (mm)" / "Thickest (mm)"), read fresh at every build together with the active flag. The planner keeps no second list (`02_Machines/machines.csv` only fills the Machines table when Production Control is not connected).
2. **One record per plan code goes to the engine:** `PLAN_MACHINES = {plan code: {active, thk: [thinnest, thickest]}}`, an open end is null; kept in the build folder (`machines.json`) and the build record as before. The shape before this (`{plan code: active}`) is still read and means "no range": Generate nesting on a preview built before keeps that preview's list, so it nests the plan the preview showed.
3. **One helper answers "does this machine cut this thickness"** (`machines.cuts`); the assignment and the release check both ask it. No list, no plan code in Plant setup or no range typed means it does, so nothing changes until a range is typed.
4. **Assignment** (`plan.py`): a (model, thickness) nest group goes to the least loaded of the active Bodors that cut its thickness; the balance pass moves or swaps a group only onto a Bodor that cuts it. A model's thickness nest still stays on one Bodor (D007).
5. **No active Bodor cuts a thickness:** its groups stay planned on the active ones, a plan flag names each, and the release check fails. The plan is made and cannot be released, as ADR 0033 does for a day with no active Bodor.
6. **Release check item 3** fails on every laser row whose thickness is outside its machine's range (day, machine, thickness, rows). It is the proof on every build, nested or not, pulled-ahead rows included.
7. **Nesting is not changed:** a block is a day + machine + material + thickness + sheet size and keeps its rows' machine; the pull-ahead moves pieces only into a block of their own material and thickness.
8. **The minutes stay a share, not a limit.** The groups are split between the Bodors that cut them by the plan's estimated minutes per sheet, as before. Beda 12-12: the written cut times are not reliable. Here they only decide which laser cuts a group, never a day or a quantity, and no hours limit is built on them (D074 stands).

## Considered options

- **Write "the 3 kW Bodor cuts up to 5 mm" in the engine.** Rejected: the machine list owns the machines; another laser or another limit would need code.
- **A second switch beside `PLAN_MACHINES`** (`{plan code: range}`). Rejected: two lists about one machine, each kept in the folder and the build record, and a third with the next machine parameter (Beda brings them one by one).
- **Refuse the build when a thickness has no laser.** Rejected as in ADR 0033: the plan is made, the release check stops it and says why.
- **Lower the day's units when the thick work overloads the one laser that cuts it.** Left for later: it needs real cut times.

## Consequences

- Owner action: type "Thickest (mm)" = 5 on the 3 kW Bodor in Admin › Plant setup. Until then plans come out exactly as before.
- W50 (by model, six days) built with "Thickest" = 5 on one Bodor and no range on the other: every plate above 5 mm is on the Bodor that cuts everything (177 rows, 2,637 pieces, 33.7 sheets; none on the limited one). 262 of the plan's 1,033 rows changed machine and nothing else moved: same days, same 10,496 pieces, same 437.2 net sheets, a model's thickness nest still on one Bodor a day. Built again with its nesting (Repeat + fill: 48 blocks, 370 drawn sheets), the release check passes all 13 items and the 11 blocks above 5 mm, their pull-ahead rows included, are all on the Bodor that cuts everything.
- The week holds plates up to 20 mm. Built with "Thickest" = 16 on the other Bodor, its two 20 mm rows (models 78014E11M11 and 14002E13M13) have no laser: both are flagged and the release check blocks on item 3 ("does not cut 20 mm in Plant setup"), every other item passing. The Bodor that cuts everything needs no upper limit in Plant setup, or one of 20 mm and above.
- The Bodor that cuts every thickness carries all the thick work plus its share of the thin. The plan's Bodor hours line shows it, as information (D074).
- A plan or preview built before the range was typed keeps its machines, Generate nesting included (point 2): build a new plan to move the thick work.
- Transformers only (ADR 0026): LV and MB have no cutting planner.
