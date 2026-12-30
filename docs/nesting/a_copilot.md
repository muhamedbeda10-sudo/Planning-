# A1 to A4 | The copilot

Status: implemented (D220), checked by Claude without the network: no key of the API was at hand, so no question was put to the real model yet.
Code: `nestlab/copilot/`. This is stage 6.

## What it does

A planner says in Arabic or English what matters; the copilot chooses among approved settings, runs trials, compares and explains them. The same
trials can be made by hand, on the same service, and that does not need the API.

```bash
python -m nestlab.copilot settings.json parts MODEL                                          # by hand
python -m nestlab.copilot settings.json try MODEL 30 --png pictures
python -m nestlab.copilot settings.json compare ID ID
python -m nestlab.copilot settings.json chat --usd 0.5                                       # with the copilot
```

| | What | How |
|---|---|---|
| A1 | `Lab`: experiments | Checks a configuration against what a person approved (`settings.json`: rule profiles, sheet sizes, engines, decisions about open parts, limits), lays it in the background, stores its numbers, compares and ranks. The id comes from the settings, the rules, the engines and the shapes: the same trial is not laid twice, and changed data are another trial. Numbers and names are stored, no geometry. Several programs may use one folder: they see each other's trials and proposals, and do not lay one twice |
| A2 | `TOOLS`: 17 typed tools | Each one is a method of the lab with a closed schema, which is checked here again. A wrong call is an answer the model can read. No tool approves, changes a rule, decides about an open part, or reaches the plan. `propose_to_a_person` writes a proposal; `Lab.decide`, which is no tool, answers it |
| A3 | `Copilot`: the conversation | Knows no provider. Limits: cost of the conversation, calls for one question, trials. Every number of an answer is looked for in the results of the tools and the words of the user; one that is in neither is asked about once and then named in `Answer.unsourced`. Use and cost of every call can be logged, without texts |
| A4 | `Claude`: the provider | The Claude API (`claude-opus-5-6` unless another model is named). The only file with the package `anthropic`, which is not in `requirements.txt`: it is needed for the copilot alone. The key is read from the environment of the server |

## Who may do what

| | Copilot | Person |
|---|---|---|
| Choose an approved profile, sheet and engine; how the pieces are laid is chosen by neither (every way that fits is tried, the best one taken) | yes | yes |
| Run, compare, rank and explain trials | yes | yes |
| Use what a person decided about open parts | yes | yes |
| Decide about an open part, approve a profile or a sheet size | no | `settings.json` |
| Remember a preference | proposes | `decide` |
| Change a rule, release to production, correct data | proposes | carries it out outside the lab |

An approved proposal for a rule or a release changes nothing by itself.

## What is sent to the API

The rules of the copilot, the questions, and what the tools return: model names, part numbers, counts, sizes and results. No drawing, no outline, no key.
On a real model the largest answer of a tool was 5 KB (the parts), a comparison of three trials 2 KB.

A drawn part without a material or a count can be laid once a person wrote both in `settings.json` (`parts`: `accept`, `given`, `stock`).

## Parameters

| Parameter | Default |
|---|---|
| `Budget.usd`, `calls`, `experiments`: the conversation, one question, the conversation | $1.00, 16, 8 |
| `Approved.most_seconds`, `most_units` | 60 s of search for a layout, 1000 units |
| `Claude(model, effort, max_tokens)` | `claude-opus-5-6`, medium, 16000 |
| `PRICES`: $ for a million tokens, from the price list of 2026-12-10; a model that is not listed is counted at a high price | in `claude.py` |

The budget is checked before a call, so one answer can go past it.

## Tests and results

`tests/test_a_copilot.py`, 46 tests; 4 need the package `anthropic` and run its real client against a transport that answers inside the test.

| Criterion | Result |
|---|---|
| Everything of the lab by hand, without the API | pass |
| What is not approved is refused, by hand and through a tool | pass |
| No tool decides, and a proposal changes nothing | pass |
| An answer that was cut off or refused carries out nothing | pass |
| A number that no tool returned is found, in Arabic digits and joined to an Arabic word as well; the model's own words are no source | pass |
| Trials that make different pieces are not compared; what was not laid (stocks, parts, assemblies) is named with the result | pass |
| A trial whose rule profile is no longer approved is not recommended | pass |
| The conversation is only ever added to; thinking blocks go back unchanged | pass |
| API not there, key refused, too many requests: said, and the lab goes on | pass |
| On the most complete model of the library, 30 units in 4 mm through the tools: the same 38 / 32 sheets and 8 / 31 programs as in stage 5 | pass, by hand |
| A question to the real model | **not run**: no key |

## Remaining limitations

- How well the real model understands wishes and chooses trials is not known before it is tried with a key. That needs a small set of real questions with the
  answers a planner expects.
- The check of the numbers finds a number that is nowhere. It does not find a right number in the wrong place, and a small number can be
  in the results by chance.
- One conversation lives in one process and is not stored; experiments, proposals and preferences are.
- The folder of the experiments has to be on a file system that can hold files (`flock`); without that the lab says so and lays nothing. Windows was not tried.
- One trial is laid at a time. The lab cannot stop one, its search time is limited; the planner's screen can, because it lays each trial in a program of its own (`run ID`).
- For how many units the operator made a program is not in the files: only the utilisation can be compared.
- The planner's screen for it is in `screen.md` (D221).
