# Hadi in the planner
Hadi 0.16.0. Way: existing. Only the check before a merge is put in (L002); no page, rule, calculation or deployment was changed for it.
The line: `docs/line/`. Asks: `docs/asks.md`. Checklists: `docs/checks/`. Rules: `00_README.md`, with every decision in `01_Decisions_Log.csv`. Work and specs: GitHub Issues. The nesting lab: `docs/nesting/`.
`docs/product.md`, `docs/design.md`, `docs/system.md`, `docs/tasks/` and `docs/tests.md` are not written yet. The first batch, page or repair that needs one writes it; a short change needs none of them.

## Before the gates
What was planned and built before this check has no times and no yeses in `docs/line/`, and none were made up. It is one piece, **L001**, whose stations 1 to 5 are left out. A new batch on the planner as it stands may come from it (`--from L001`). A batch that changes the flow or a rule passes those stations itself and does not lean on L001.

## Decisions
| Date | Decided | Refused | Why |
|---|---|---|---|
| 2026-12-24 | The check before a merge is put into every application, the planner too | Waiting until Production Control is rebuilt | The owner's word |
| 2026-12-24 | The yes that counts is that of `muhamedbeda10-sudo` | | The owner of the repository |
| 2026-12-24 | Assumed: no standing rule to go on without the owner (`goOn` is off) | | The owner asks to see the plan of a large change and to say yes once |
| 2026-12-24 | A merge is not a release (`mergeReleases` is off) | | The live planner is still built from Production-Control. After the switch (`docs/deploy.md`, still on the branch of the nesting lab) a merge does reach the factory: then `init --merge-releases` |
| 2026-12-24 | Settings for a public repository (`public` is on) | The event `pull_request_target` | GitHub blocks it in public repositories since 2026-12-02. When the repository is made private: `init --public no` |

## When the check goes on `main`
Only on the owner's word, in this order:
1. **After the branch of the nesting lab** (`claude/modest-archimedes-4giflu`, D222). The `image.yml` that is on `main` now builds the old planner and pushes it as `atc-planner:latest` with every merge that touches a file other than `.md`; the one on that branch pushes nothing until the switch. If the check went first, that branch would be refused as it stands: it has no piece, and its database files delete tables and columns (40 findings), which wait for the owner's own comment.
2. The row in `01_Decisions_Log.csv`, with the next free number of `main`, then the review of L002 once more (`start 8 --why "…"`, `pass 8`). `report` must show L002 with 6, 7 and 8 passed: the check does not judge the change that brings it in, and an open L002 on `main` would let a push of code without a piece pass, though not its merge. Put right here what is no longer so by then.
3. This one pull request is a draft until then and is merged with GitHub's button (squash): the `merge` command reads its settings from `main`, where they are not yet. From the next one on the command is used.
4. Afterwards, when one pull request has shown the result `hadi-gate`: Settings > Rules > Rulesets, a rule on `main` that requires a pull request and the status check `hadi-gate` with GitHub Actions as its source. Before that it would block every pull request, since nothing writes that result yet. Until it is there the check refuses only who merges with its own `merge` command.

## Go back
Take out `.github/hadi-gate.mjs`, `.github/hadi-gate.json` and `.github/workflows/hadi-gate.yml`. Nothing of the planner reads them.
