# The Nesting lab screen

Status: done (D221), joined with the live planner's code (D222), on the branch only: not merged, not on the server. Checked by Claude in the browser (light, dark, phone); two code reviews, 20 findings fixed.
Code: `97_App/core/nest_lab.py` (service), `97_App/web/app/nesting-lab/`, `web/components/nestlab/`, `web/lib/nestLab*.ts`. Address: `/planning/nesting-lab/`.

A trial is numbers and drawings. Nothing on this screen writes to a plan, the backlog, the library or the machines, and it gives no cutting file: no exported
program was opened in the software of the cutting machine yet.

## What a person does there

1. **Trials**: pick a model, the units, one or more ways of nesting (one trial each), the thicknesses and assemblies; if wanted the sheet size, the kit, the search time
   and later units for the free room. Open a trial for its figures, each thickness and a drawing of every cutting program. Tick two or more to compare them by the
   goals that matter, in order; the first one is a recommendation.
2. **Parts and sheets**: a part the library is not sure of is used or left out by a named person; a sheet size the operator never cut is added. Until every open part of a
   model is decided, a trial of it is refused.
3. **Copilot**: the same lab in words, and the proposals that wait for a person. Off until the server has what it needs (below).

What was not laid (thicknesses, parts, assemblies) stands with the figures everywhere.

## How it works

- Each trial is laid by a program of its own (`python -m nestlab.copilot settings.json run ID`), one at a time, at a low priority, with no key in its environment. It can
  be stopped. It does not start while a plan is being built, and `/api/busy` says so while one runs, so an update waits for it. The other way round, a plan build and a free nesting are refused while a trial runs: stop it on the screen, or wait. A trial that waits is laid with the decisions it was checked with; `Again` takes those of now.
- The settings of the lab are made from the library: parts, shapes, rules (`tx_nest_rules.csv`), and the sheet sizes of the operator's programs (`tx_nest_util.csv`, confidence
  High or Medium, the most used first). On top come the decisions of people; one about a part the library does not hold any more is kept and not used.
- Data in `97_App/data/nest_lab/` (not in git): `decisions.json`, every decision with name and time in `decisions_log.jsonl`, `experiments/`, `pictures/`, `usage.jsonl`.
- `config.json`, `nest_lab`: `least_margin_mm`, `usd_per_conversation`, `usd_per_day`, and `model` if another than the default is wanted.
- The name of who decides is what a person types. It is a note, not a proof: the planner has one shared access and no accounts.

## To switch the copilot on

On the server: `pip install anthropic` and the variable `ANTHROPIC_API_KEY`. The key never goes to the browser, a file or a log. Without it all of 1 and 2 works.

## Checks

| Check | Result |
|---|---|
| `97_App/tests/test_nest_lab.py`: decisions, refusals, queue, stop, a program that breaks, pictures, comparison, copilot off and with a model that follows a script | pass (29) |
| `web/`: types, lint, tests, build | pass |
| The whole way in the browser: decide, start, open, compare, ask, approve | pass |
| Light, dark, phone (390 px): no sideways scrolling, nothing in the console | pass |
| The most complete model, 30 units in 4 mm: 38 / 32 sheets and 8 / 31 programs as in stage 5 | pass |
| Joined with the live planner's code (D222) | built, tested and tried in the browser again |
| A question to the real model; Windows | not run |

## Remaining limitations

- The server is still built from Production-Control's `planner/`, which has no Nesting lab. It gets there with the switch in `docs/deploy.md`.
- The drawings are made after the numbers. If the server ends in between, they are missing; the screen says so and can lay the trial again.
- A trial that was stopped is shown as not started after a restart of the server; it can be started again.
- A conversation is kept until the server restarts.
