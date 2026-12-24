# Hadi in the planner
Hadi 0.17.1. Way: existing. Only the check before a merge is put in (L002); no page, rule, calculation or deployment was changed for it.
The line: `docs/line/`. Asks: `docs/asks.md`. Checklists: `docs/checks/`. Rules: `00_README.md`, with every decision in `01_Decisions_Log.csv`. Work and specs: GitHub Issues. The nesting lab: `docs/nesting/`.
`docs/product.md`, `docs/design.md`, `docs/system.md`, `docs/tasks/` and `docs/tests.md` are not written yet. The road to a release is `docs/release.md`. The first batch, page or repair that needs one writes it; a short change needs none of them.

## Before the gates
What was planned and built before this check has no times and no yeses in `docs/line/`, and none were made up. It is one piece, **L001**, whose stations 1 to 5 are left out. A new batch on the planner as it stands may come from it (`--from L001`). A batch that changes the flow or a rule passes those stations itself and does not lean on L001.

## Decisions
| Date | Decided | Refused | Why |
|---|---|---|---|
| 2026-12-24 | The check before a merge is put into every application, the planner too | Waiting until Production Control is rebuilt | The owner's word |
| 2026-12-24 | The yes that counts is that of `muhamedbeda10-sudo` | | The owner of the repository |
| 2026-12-24 | Assumed: no standing rule to go on without the owner (`goOn` is off) | | The owner asks to see the plan of a large change and to say yes once |
| 2026-12-24 | A merge counts as a release (`mergeReleases` is on), from the first day | Turning it on after the switch | Before the switch (24-12, `docs/deploy.md`) a merge here built and tested only; since then it reaches the factory. It only makes the check stricter, and set now it needs no change to the check, and no yes, on the day of the switch. For merges before the switch the date under "Released" in `report` is only the day of the merge |
| 2026-12-24 | The two jobs of `image.yml`, by their names, must have run and ended well on the version that is merged (`checks`) | Leaving them out since a pull request of `.md` files alone does not start them | One that never ran is not green. For papers alone start that workflow by hand on the branch, never on `main` (`CLAUDE.md`). A job that is renamed is renamed here too: `init --checks`, with the owner's yes |
| 2026-12-24 | Settings for a public repository (`public` is on) | The event `pull_request_target` | GitHub blocks it in public repositories since 2026-12-02. When the repository is made private: `init --public no` |
| 2026-12-24 | `01_Decisions_Log.csv` counts as a paper (`papers`) | The CSV files of the library as papers | A row there records a decision and changes no plan; the library's files do |

## How the check came on `main`
- It went in after the nesting lab and the live planner's code (D222). Before that every merge that touches a file other than `.md` would have built the old planner and pushed it as `atc-planner:latest`, and the check would have refused that branch: no piece, and 40 findings of deleted tables and columns.
- That one pull request was merged with GitHub's button: the `merge` command reads its settings from `main`, where they were not yet. From the next one on the command is used.
- **Left for the owner:** the button on GitHub stays open until a rule closes it. When one pull request has shown the result `hadi-gate`: Settings > Rules > Rulesets, a rule on `main` that requires a pull request and the status check `hadi-gate` with GitHub Actions as its source. Earlier it would block every pull request, since nothing has written that result yet.

## Go back
Take out `.github/hadi-gate.mjs`, `.github/hadi-gate.json` and `.github/workflows/hadi-gate.yml`. Nothing of the planner reads them. The check judges its own removal too: a short piece, `decide permission` with a text that names `hadi-gate`, and the owner's comment. A rule that requires `hadi-gate` is taken away first, or it blocks every pull request.
