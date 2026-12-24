# Orders first and oven days typed for one plan

Beda 12-12 (#517): "if I want a plan to work a certain way, with certain delivery times, and certain orders first, against the plan". Builds on ADR 0067 (the plan method Fit the nesting) and ADR 0012 (the scheduler: backlog first, cutting due = the oven day less the lead). The weekly sheet, the Plan Tracker and every other plan method are not changed.

Until now a plan could only say "these models first" (and no plan method read it for its order), and a delivery day could only change by editing the weekly sheet, which every other reader of the sheet then sees.

## Decision

1. **Two inputs of one plan, on its order lines** (an order line = model + SO + MO of the demand, the backlog's lines included), with the plan method **Fit the nesting** only:
   - **Orders first**: the lines cut before everything else, the backlog too, in the order picked.
   - **Typed oven day**: an oven loading day typed for a line, for this plan only.
2. **They are settings of the method** (`sched_params.fit.orders_first` / `fit.oven_days`, beside the sheets a day), not new plan parameters: they ride the plumbing the method already has (the build, the preview, the comparison, the What-if, Generate nesting's rebuild, the assistant's `fit`), and the runner refuses them with any other method, as it refuses the sheets a day.
3. **Orders first are a class of their own** ahead of the backlog class, in the order picked (`Problem.okey`). Every rule of the first class holds for them as it does for the backlog: placed first, the day's units, TN + TC on one day, shortages, a laser down. The sheets a day and the units cut ahead come after, as for any set.
4. **A typed oven day is read as the weekly sheet's day is**: the line's cutting is due that day less the lead days (`cut_due`, the one rule), in place of every cutting due the sheet gave the line. The orders are not changed: the sheet's own days stay in the plan's report beside the typed one.
5. **The plan says what they cost.** The same demand is planned once more without them, and the plan reports: each picked line with its units, the days it is cut on and its units cut after their cutting due, each typed day with its cutting due and the sheet's own, the units cut after their cutting due with and without the inputs, and the lines that have more late units because of them. A line with a typed oven day is late against that day in this plan and against the sheet's days in the plan without the inputs, and the card says so. Shown on the plan's card, in the build log, in the release check (information) and in the workbook's Build info.
6. **A typed oven day is a promise the plan tries, not a priority.** A day the plan cannot keep (its cutting due before the first day, or no room by then) shows as late units on that line; the line is not cut ahead of the others for it. An order that must be cut before the rest goes in Orders first. The typed day is the line's date everywhere this plan reads one: on a balance or backlog line the line stays backlog (cut before the week's lines) and takes its place among the backlog by the typed day's cutting due, in place of the sheet's.
7. **A list of the wrong shape stops the plan, in words**: a line listed twice, a day that is no date, more than 60 lines. A picked line the plan has nothing to cut for does not: the build leaves an order out when it is cut already (the app's open units) or its parts are not in the library, after New plan listed it, so the plan is made without that line and names it (`left_out`). The engine's rule judges (`fit_nesting.params` / `picks`); the screen and the assistant only pick.
8. **The assistant takes them by the order's MO** (the model or SO only when the MO is on more than one line), finds the planner's own line and shows it on the build card; an order it cannot find is said in words and no card is made. Only orders and days the person names.

## Considered options

- **New `sched_params` keys beside `fit`** (as the spec issue first sketched: `orders_first`, `due_overrides`). Rejected: every path that carries the method's settings (six of them) would need the same two keys again, and a key the engine reads for one method only belongs with that method's settings.
- **A cutting due date typed directly.** Rejected: Beda and the weekly sheet speak in oven days; a typed cutting date would be a second meaning of "due" beside the sheet's. The typed day goes through the sheet's own rule.
- **Reading "Models to cut first" for this.** Rejected: it names models, not orders, and stays what it is.
- **For Batch by model too.** Not now: Beda asked for extra methods and for the existing ones to plan exactly as before.

## Consequences

- A plan with these inputs is not the weekly sheet's plan: the assistant's comparison of the plan with the sheet (`compare_week_plans`) reads the sheet's own days and will show such a line as it is against the sheet.
- W50 through the app's runner (Fit the nesting, 90 sheets a day; two orders first, two typed oven days): both orders first are cut whole on the first day, the release check passes 13 of 13, the units cut after their cutting due are 1,123 against 1,154 without the inputs, and one other order line has 4 more late units. A typed oven day whose cutting due falls before the plan's first day shows every unit of its line late: the week is full, so the promise cannot be kept, and the plan says so.
- The price is a second solve of the same demand: a plan with picks takes about twice the scheduler's time (seconds); a plan without picks is unchanged, to the byte.
- The planner keeps no account of who built a plan (it never did); a build the assistant starts has its card and its approver in the app.
- Freezing the first day while the rest is planned again on recorded production (#518) comes after, on this method.
- Transformers only (ADR 0026): LV and MB have no cutting planner.
