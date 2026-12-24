# Notes for Claude

Read `00_README.md` (rules, cycle, folder map) and `01_Decisions_Log.csv` (every decision; a newer one overrides an older one) before changing anything. For TX work also read `10_TX_Library/README_TX.md`.

## Agent skills
Matt Pocock's skills (mattpocock/skills, pinned in `skills-lock.json`) live in `.claude/skills/`. Invoke by name: `/grill-me`, `/grill-with-docs`, `/to-spec`, `/to-tickets`, `/implement`, `/diagnosing-bugs`, `/retro`, `/to-questionnaire`, `/mp-code-review` (their `code-review`, renamed so the built-in `/code-review` keeps its name). It is an extra review: `/code-review` + `/simplify` before every merge stay the rule. Update: `npx skills@latest update -p`.

### Hadi's gates
Read `docs/hadi.md` first. `.github/hadi-gate.mjs` is Hadi's check before a merge, copied from Hadi 0.17.0: never edit it here. It judges from the day it is on `main`. The steps: `skills/hadi/gates.md` in the public repository `muhamedbeda10-sudo/Hadi-`, or the skill `hadi`.
- Every change of a file outside `docs/` that is not `.md` belongs to a piece in `docs/line/`, **the library's CSV files too** (they change the plans). Only `01_Decisions_Log.csv` is set as a paper. Open a piece with `node .github/hadi-gate.mjs new "<name>" --way short|page|repair|existing` and tell each step when it happens. A repair also needs `--fault L00x` or `--fault none`; a batch on the planner as it stands: `--way existing --from L001`.
- Each ask of the owner is a row in `docs/asks.md`, in neutral words: this repository is public. A short change answers each ask that lands in it by its number, with what was done and seen, in the notes of `pass 7` and of `pass 8`.
- Before a merge `node .github/hadi-gate.mjs check --pr <number>` (without `--pr` the owner's comments are not read); merge with `node .github/hadi-gate.mjs merge <number>` and in no other way. `/code-review` + `/simplify` before it stay the rule.
- Never write in `docs/line/` by hand, and never write the owner's comment on GitHub.

### Issue tracker
GitHub Issues of this repo. See `docs/agents/issue-tracker.md`.

### Domain docs
Single-context. Decisions are rows in `01_Decisions_Log.csv`, not ADRs. See `docs/agents/domain.md`.

## Branch
One branch: `main` (D197, Beda 08-12). Open every PR against `main`; there is no `dev`. Take the next decision number from `main`'s `01_Decisions_Log.csv` just before you merge.
