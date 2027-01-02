# Hadi in the planner
Way: existing. The screens stand on the library (`hadi-ui` 0.26.8), moved from 2026-12-29 in six releases: `docs/tasks/README.md` (D230, A007). No rule, calculation or deployment changes with it. The pages to go by are the newest `skills/hadi/` of the Hadi repository.
Colours: Hadi's. (D252; the logo is ATC's, and a few hold a meaning: `97_App/web/lib/colours.test.ts`)
Agreed, gathered up to: 2027-01-02 (`01_Decisions_Log.csv` up to D266, `docs/asks.md` up to A057).
Newest seen: 0.26.9. The screens stay on 0.26.8 until a release of their own.
Asks: `docs/asks.md`. Rules: `00_README.md`, with every decision in `01_Decisions_Log.csv`. Work and specs: GitHub Issues. The nesting lab: `docs/nesting/`. The road to a release: `docs/release.md`.
`docs/product.md` and `docs/system.md` are not written: the move changes no feature and no rule, and what stands behind the screens is in `docs/adr/` and `00_README.md`. How the screens are divided and what stands in them: `docs/design.md`. What is tried before a release: `docs/tests.md`.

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
| 2026-12-29 | The whole of Hadi on all the screens, in six releases, by the plan on the card (A007, D230). ATC's logo and colours stay; the screens stay in English; the menu keeps its entries, their order and their names | The new look at once in one release; the look alone without the pieces | The owner's yes on the card. Small releases each have a way back, and the work of the day does not stop |
| 2026-12-29 | Another page may go on showing the planner in its frame (A008) | A header that forbids it | The owner's answer on a card |
| 2026-12-29 | Old and new pages side by side: `adopt.css` in the layer `hadi` for the frame, the old kit's styles only inside `.old`, `styles.scoped.css` in `hd-scope` for a page that has moved | `styles.css` from the first day | Agreed with the Hadi project; both extra sheets went with the last release |
| 2026-12-30 | A changed calculation: the laser hours count 8 minutes to load and unload a 1220 x 2440 sheet, on both lasers (A010, D232). Plans built before keep their hours. Back: empty `handling_min_sheet` in `02_Machines/machines.csv` | | The owner's yes by name, 2026-12-30; the one timed sheet of the plant computes what it took |
| 2026-12-30 | A plan is built on a press of Build; a change of an input only reads the demand file again (A013, D235) | The preview that built itself 1.2 seconds after each change | The efficiency plan, with the owner's yes: every change started a build of a minute or more, and the next one waited for it |
| 2026-12-30 | No page for the library's tables | The page that was built for it, before it went out | The owner's word: the drawings of a project come in as one file |
| 2026-12-30 | The sheet laser from the drawing to the machine (A016 to A018): a project's combined drawing, uploaded, is the source of its sheet parts; the best way of nesting is taken for each block, with one sheet more where it saves five programs or more; the pages Projects and Nest, and Free nesting and Nesting lab leave the menu. Agreed, not in use before its releases 1 to 5: `docs/tasks/README.md`, rules R1 to R24. It replaces, each with its release: D212 (the drawing per thickness was right), how a repeated and a free layout are weighed, the one way of nesting of ADR 0073 | Always the fewest sheets; a table of all parts; steps one after the other | The owner's yes on the card in the planning conversation. Planned on Fable, read twice on Opus |
| 2026-12-30 | A solid rectangle goes to the saw from the start, whatever its size; Laser / Saw / Not cut stands beside each part and is confirmed once, with the list (A031, D242). Assumed: a hole, a line on it, or a cut or a rounded corner deeper than 1 mm at its edges keeps it on the laser | A limit by its width | The owner's words of 2026-12-30: "any ordinary width and any size goes to the saw" |

## Parts chosen
Of the 22 pieces of "What every application takes".
- **Taken, 14:** signs, the first line, states, the card that explains, the panel beside the list, the bell (a build or a nesting that ended, actual cuts that wait), the story of each page, what to know first, the round (demand, check, accept, nest, actual cuts), drawings that answer, two side by side, the size of the words, the logo alive, what is new. The size of the words, the read marks of the bell and what is new are kept in the browser: one user, and no account in the planner.
- **In part, 2:** the assistant only where the nesting lab's copilot is (off until its key is there); what changed, only on a re-plan.
- **Not taken, 6:** the ring of actions (few actions on few rows); who holds what (nothing passes from hand to hand); time as rows (days by model is a heat map); a page of one's own and the wall (one person, one screen); the way in (the login stands before the planner and is not its own).

## The check that was here
`hadi-gate` judged each merge from 2026-12-24 (pull request 122, D224) to 2026-12-26. Its record stays in `docs/line/`: L001 is what was built before it, L002 to L006 what went through it. Nobody writes there any more.

Nothing on GitHub stands in its place: no rule holds the merge button, so who merges looks at the two jobs of `image.yml` and at the reader's answer. A rule on `main` that requires those two jobs would hold up a pull request of `.md` files alone for ever, since they do not run there.

To bring it back: `git checkout ca660af -- .github/hadi-gate.mjs .github/hadi-gate.json .github/workflows/hadi-gate.yml`, with the part of `CLAUDE.md` of that version, on a pull request whose title carries `[skip ci]` (without it the merge releases the same planner again and restarts it), merged with GitHub's button. Not with "Revert": its commit would carry `[skip ci]` too, and the tests would not start on it.
