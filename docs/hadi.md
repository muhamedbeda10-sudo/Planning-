# Hadi in the planner
Way: existing. No page, rule, calculation or deployment was changed for Hadi. The pages to go by are the newest `skills/hadi/` of the Hadi repository (0.18.0 on 2026-12-26).
Asks: `docs/asks.md`. Rules: `00_README.md`, with every decision in `01_Decisions_Log.csv`. Work and specs: GitHub Issues. The nesting lab: `docs/nesting/`. The road to a release: `docs/release.md`.
`docs/product.md`, `docs/design.md`, `docs/system.md`, `docs/tasks/` and `docs/tests.md` are not written yet. The first large work, page or repair that needs one writes it; a small change needs none of them.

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
| 2026-12-26 | The check before a merge (`hadi-gate`) is taken out; the tests, the build and the independent review stay (A006, D229) | The rule on GitHub that would have required it | The owner's answer on a card in the project's conversation. Hadi itself asks for the check no longer since 0.18.0. The rows of 2026-12-24 above are settings of that check and ended with it |

## The check that was here
`hadi-gate` judged each merge from 2026-12-24 (pull request 122, D224) to 2026-12-26. Its record stays in `docs/line/`: L001 is what was built before it, L002 to L006 what went through it. Nobody writes there any more.

Nothing on GitHub stands in its place: no rule holds the merge button, so who merges looks at the two jobs of `image.yml` and at the reader's answer. A rule on `main` that requires those two jobs would hold up a pull request of `.md` files alone for ever, since they do not run there.

To bring it back: `git checkout ca660af -- .github/hadi-gate.mjs .github/hadi-gate.json .github/workflows/hadi-gate.yml`, with the part of `CLAUDE.md` of that version, on a pull request whose title carries `[skip ci]` (without it the merge releases the same planner again and restarts it), merged with GitHub's button. Not with "Revert": its commit would carry `[skip ci]` too, and the tests would not start on it.
