# Notes for Claude

Read `00_README.md` (rules, cycle, folder map) and `01_Decisions_Log.csv` (every decision; a newer one overrides an older one) before changing anything. For TX work also read `10_TX_Library/README_TX.md`.

## Agent skills
Matt Pocock's skills (mattpocock/skills, pinned in `skills-lock.json`) live in `.claude/skills/`. Invoke by name: `/grill-me`, `/grill-with-docs`, `/to-spec`, `/to-tickets`, `/implement`, `/diagnosing-bugs`, `/retro`, `/to-questionnaire`, `/mp-code-review` (their `code-review`, renamed so the built-in `/code-review` keeps its name). It is an extra review: `/code-review` + `/simplify` before every merge stay the rule. Update: `npx skills@latest update -p`.

### Issue tracker
GitHub Issues of this repo. See `docs/agents/issue-tracker.md`.

### Domain docs
Single-context. Decisions are rows in `01_Decisions_Log.csv`, not ADRs. See `docs/agents/domain.md`.

## Branch
One branch: `main` (D197, Beda 08-12). Open every PR against `main`; there is no `dev`. Take the next decision number from `main`'s `01_Decisions_Log.csv` just before you merge.
