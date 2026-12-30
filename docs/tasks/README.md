# The screens on the Hadi library
Ask A007, decision D230. The owner's yes to this plan: 2026-12-29, on a card. Read by one who did not write it before the card. Each release goes out by itself, with the version before to go back to; none changes a calculation, a rule, the database, an API address or a file that is given out.

| No. | Task | Release | State | After |
|---|---|---|---|---|
| T001 | What stands on every screen, read before and after (`97_App/web/tools/screens.mjs`) | 1 | done | |
| T002 | The frame: menu, first line, search, message, ATC's look, light and dark | 1 | done | T001 |
| T003 | Plans: what wants a decision, the list, a plan beside it | 2 | done | T002 |
| T004 | A plan: what stands over every tab, and Overview | 2 | done | T002 |
| T005 | A plan: Days | 3 | done | T004 |
| T006 | A plan: Actual cuts | 3 | done | T004 |
| T007 | A plan: Nesting | 4 | done | T004 |
| T008 | Free nesting | 4 | done | T002 |
| T009 | New plan, divided anew: inputs beside the preview; what-if, manual | 5 | done | T007 |
| T010 | Nesting lab | 6 | done | T007 |
| T011 | Settings, stories, bell, round, what is new, words that are out of date | 6 | done | T009 |
| T012 | The kit of before goes, `styles.css` in place of the two sheets | 6 | done | T010, T011 |

## For every task
Done when:
- each line that `screens.mjs diff` shows as gone has its new place in `docs/design.md`, or the reason why it went;
- the figures on the page are those of the version before on the same plan, and the files it gives out are the same, byte for byte;
- the names kept in the browser and the parameters of the addresses (`path`, `tab`, `day`, `method`) work as before;
- it was tried in light and dark, on a desk and on a phone, with nothing cut, and no error in the browser;
- two people saving (D225) end as before, where the page saves.

# The sheet laser, from the drawing to the machine
Planned by: Fable. Read by: Opus, a reader that wrote none of it (in the planning conversation, before the card).
Asks A011 to A013 (numbers taken again at the merge). The owner's yes: not yet; nothing below is in use before its release. Each release is built in the conversation that measured its part, on Opus, and read on Opus by one who did not build it. The plans on the planner are trial data: no release moves, converts or deletes them, and none has to keep an old plan's look.

Words: a **project** is a model with its combined drawing. **Today's data** is `10_TX_Library/` as the plan reads it now. A **block** is what one nesting holds: a day, a laser, a material, a thickness and a sheet size. A **way** is how a block is laid: a kit of 1, 2 or 3 units that is repeated, one sheet that is repeated, the free layout, each with the layout of the rest.

| No. | Task | Release | State | After | Ask, rules |
|---|---|---|---|---|---|
| T013 | The image opens DWG | 1 | waiting (the yes) | | A011, R1 |
| T014 | A combined drawing is read: parts by thickness, what is left out, what is open | 1 | waiting (the yes) | | A011, R2 to R5 |
| T015 | The store of projects: the file, its list, the answers, the versions | 1 | waiting (the yes) | T014 | A011, R6, R7 |
| T016 | What the drawing does not say is proposed from today's data | 1 | waiting (the yes) | T015 | A011, R8, R9 |
| T017 | The page Projects: the list, a project beside it, Needs an answer, Confirm | 1 | waiting (the yes) | T015, T016 | A011, A013 |
| T018 | Try nesting: one or several projects laid without a plan, stop, again, delete | 2 | waiting (release 1; pull request 142) | T017 | A012, A013, R10 |
| T019 | The cutting files of a trial | 2 | waiting (release 1; pull request 142) | T018 | A011, R10 |
| T020 | The ways of a block, and the choice between them | 3 | waiting (the yes; the whole-week figures) | | A012, R11 to R14 |
| T021 | The choice is told: the way taken and the figures of the others, on a plan and on a trial | 3 | waiting | T020 | A012 |
| T022 | The plan reads a confirmed project | 4 | waiting (release 1) | T015 | A011, R15 to R17 |
| T023 | A model known only by its drawing can be planned | 4 | waiting | T022 | A011, R18 |
| T024 | The menu and the weekly round follow the way from the drawing to the machine | 5 | waiting (releases 1, 2) | T019 | A013 |
| T025 | Free nesting and Nesting lab leave the menu; every function of theirs has its place or its reason | 5 | waiting | T024 | A013, R19 |

## Rules of this plan
Each becomes a row of `01_Decisions_Log.csv` in the release that brings it. Real figures and names are on the owner's card, not here (this repository is public).

| | Rule | Example (made up) |
|---|---|---|
| R1 | A DWG is opened by LibreDWG `dwg2dxf`, a program of its own in the image, at a pinned version, with its licence (GPL 3 or later) and the address of its source beside it. No new cost. A file it cannot open is refused with the reason and "save it as DXF and upload that"; nothing is kept | A DWG of an unknown version: refused, nothing stored |
| R2 | A part stands under a thickness when the heading above it in its column and the nearest heading agree. Where they differ it is open, with both. No heading that names a material: MS. A material with no thickness: asked once | A body under "8 mm" by column and "3 mm" by nearness: open |
| R3 | A heap of joined lines with very many loose ends is a picture, and an outline larger than every sheet is a frame: both are shown as "left out", never dropped unseen, and a person can take one back in | An isometric view of 600 lines: one "left out" entry |
| R4 | An outline that does not close is no part. It is pointed at with its gap. It is closed only by a person's press, and only up to 0.5 mm; a wider one is repaired in the drawing | A gap of 0.3 mm: one press. 0.8 mm: refused |
| R5 | The combined drawing that was uploaded is what is cut (it replaces D212, by which the drawing per thickness was right). The model and the units in its title are read and shown; they decide nothing | |
| R6 | A project's file, its list and its answers are kept by version under `97_App/data/projects/<model>/<version>/`, never in git. An upload makes a new version and changes none; an earlier one can be made the one in use again. A plan and a trial name the version they were made from | Version 2 uploaded: a plan built on version 1 still says 1 |
| R7 | An upload is held to the size limit of every upload (30 MB), to a time limit, and is read in a process of its own, one at a time. The model's number is checked against its pattern and never becomes a path by itself (H002). Two screens answering one project: the later save of the same answer is refused and shows the other (H001, H009) | |
| R8 | Pieces for a unit, and the assembly, are never taken from a drawing. They are proposed from today's data by size, thickness and material, the model's own rows first, then the same part in other models, each with where it came from. A proposal counts only once a person confirmed the list. What has no proposal is typed once | 29 of 31 proposed, 2 typed |
| R9 | A sheet part that today's data holds for the model and the drawing does not show is never dropped by itself: it stands under Needs an answer with "Keep" and "Leave out", one by one or all together. A kept one is cut from today's data as before | 9 kinds: Keep all |
| R10 | A trial is laid as a block of a plan is, and its cutting files come from the one export (`nest_dxf.write_all`, pull request 142): no second export. A trial writes to no plan, backlog or machine | |
| R11 | The fixed rules do not change with the way: the gap, the edge, turning, the units of a program, the validator's checks. A way that would need one to give is not laid | |
| R12 | Every block is laid in each way that fits it, the projects of the block together, and with the programs already made earlier in the week tried too. One is taken: the fewest sheets; among those the fewest programs; among those the shortest cut; then the smaller kit. A block on a day that gave pieces to an earlier day takes no sheet more than today (#479) | 26 sheets in 21 programs against 26 in 4: the second |
| R12a | New with the repeated sheet: a program that is cut several times takes pieces of a later day into its free room only when every run of it takes the same ones | A sheet cut 12 times and a later day that needs 5 of a part: none of that part is taken |
| R13 | The search is held to a time for a block; when it ends, the best way laid so far is taken and the block says so | |
| R14 | Release 3 goes out only when a whole real week, nested before and after on the same plan with its pieces of later days, has no more sheets and fewer different layouts, counted on the sheets as they are cut in the end. The figures stand in its pull request | |
| R15 | For a model with a confirmed project the plan's sheet parts are the project's (shape, thickness, material, pieces for a unit, assembly), with the kept parts of R9; its profiles, saw and fin rows stay from today's data. A model without one is planned as today. Nothing of today's data is deleted | |
| R16 | The shapes the plan nests for such a model are the drawing's own, made into points finely enough (0.01 mm) for the export to find the arcs again | |
| R17 | The release check compares the plan with the source in force for each model, and names it | |
| R18 | A model that only a drawing knows is planned for the sheet laser alone; the plan and the page say that its profiles and fins are not in it | |
| R19 | Gone from the screens with release 5: the entries Free nesting and Nesting lab (their addresses lead to Projects), the tab Copilot (never switched on), the tab Parts and sheets (its answers are Needs an answer of a project; a sheet size is added in a trial's settings). Their code on the server and their data stay; the way back is the version before | |

## For every task of this plan
Done when, beside its own lines: tried on a temporary copy with the solver in its place (`docs/tests.md`; a copy without it nests with rectangles and does not fail); light and dark, a desk and a phone, nothing cut, no error in the browser; a press repeated and two screens at once end as the rule says; the story of the page and `docs/design.md` say what the page now is; no drawing, name or figure of the factory in the repository (the tests write their own drawings).

## T013 · The image opens DWG
How: a stage of the `Dockerfile` builds `dwg2dxf` at a pinned tag and commit, as Nestbolt is; the licence and the source address are copied beside it; `image.yml` checks that it runs.
Done when:
- the image job runs `dwg2dxf --version`. Test: the step in `image.yml`.
- without the program a DWG is refused with R1's words and a DXF is still read. Test: `dwg refused without the converter`.

## T014 · A combined drawing is read
How: in `nestlab/geometry`: headings by column and by nearness (R2), pictures and frames (R3), open outlines with place and gap (R4), the title's model and units (R5). A second reading of the same file gives the same list.
Done when:
- a drawing the test writes, with three columns under three headings, gives each part its thickness; one part set between two headings is open with both. Tests: `column heading`, `headings differ`.
- a heap of loose lines and a frame are listed as left out and are no parts. Tests: `picture left out`, `frame left out`.
- a gap of 0.3 mm is listed with its place; closed by the call it becomes a part; 0.8 mm is refused. Test: `gap closed on a press only`.

## T015 · The store of projects
How: `97_App/core/projects.py`, with its addresses in `app.py` (upload, list, one project, an answer, confirm, use a version). Data as R6. The reading runs as a program of its own (as `core/nest_lab.py` does), and `/api/busy` holds an update back while one runs.
Done when:
- an upload over the limit, a file that is no drawing, and a model number that is no model are refused with the reason, and nothing is kept. Tests: `upload refused`, in the browser `refused file`.
- a second upload is version 2 and version 1 opens unchanged; "use version 1" makes it the one in use. Test: `versions`.
- the same answer saved from two screens: the second is refused and shows the first. Test: `two answers`.
- a list is confirmed only when nothing is open; the refusal names what is. Test: `confirm refused while open`.

## T016 · What the drawing does not say is proposed
How: R8 and R9 as one function over today's data (`core/library.py` reads it; nothing is written there).
Done when:
- a part of the size, thickness and material of one row of its model gets that row's pieces and assembly, marked "from this model"; two rows that fit leave it open with both. Tests: `proposed from the model`, `two rows fit`.
- a row of today's data with no part in the drawing is listed under R9. Test: `in the data, not drawn`.

## T017 · The page Projects
How: `web/app/projects/`, with the library's pieces only (D230). The list (project, drawing and version, parts read, what waits, what the plan reads); a project opens beside the list: the drawing with its parts coloured by thickness and what was left out in grey; beside it only what needs an answer, each with its answers as buttons; what is settled is one counted line that opens the whole table; Different from today's data; Confirm; Earlier versions. Empty, reading, failed and refused each say what to do. The menu gets Projects after Plans.
Done when:
- from an upload to a confirmed list with two answers: counted in presses in the browser test `upload to confirmed`.
- a project with nothing open shows no question and one line. In the browser: `nothing open`.
Question: none.

## T018 · Try nesting
How: a trial takes one or several projects with their units, or one part with its pieces, and lays them by the plan's own nesting as a free nesting does (`core/free_nest.py`, `plan_build/plan/free_nest.py`), the shapes and counts from the project in use (R16), from today's data for a model without one. The list of trials with stop, again and delete (the addresses the live-trial conversation adds). A trial opens with its figures, each thickness and its drawings; two ticked stand side by side.
Done when:
- a trial of a confirmed project names its version and lays every piece of its list times its units. Test: `trial pieces`.
- while a plan is built a trial waits or is refused as a free nesting is today, and the other way round. Test: `one at a time`.

## T019 · The cutting files of a trial
How: R10. The files, their ZIP and index as a free nesting gives them.
Done when:
- the files of a trial are those `nest_dxf.write_all` writes for the same layout. Test: `trial files`.
- the lab's own export (`nestlab/place/export.py`) is called by no page and no plan. Test: the guard of `test_one_way_guards.py`.

## T020 · The ways of a block, and the choice
How: the choice between the ways has one place, `nestlab/produce/strategy.py`, over the lab's placers and its one validator. `plan_build/plan/nesting.py` calls it for each block and keeps what belongs to the day (#479, NR30, NR36); a trial calls the same. The lab's `produce` becomes part of a plan with this release and by this plan's yes: the guard `NestingLabApart` of `test_one_way_guards.py` is changed to say exactly which modules a plan may call, and the files still come from `nest_dxf.write_all` (R10). This call was not tried when the plan was written: its first task is to try it on one block, and to say so if it does not hold. The settings of the nesting get nothing new to pick: the choice is by the figures.
Done when:
- on blocks the test makes, where the best way is known, that way is taken; a tie in sheets goes to the fewer programs. Tests: `way taken`, `tie on sheets`.
- a block of two models is laid with both on a sheet where that needs no more sheets. Test: `mixed block`.
- a block that may take no extra sheet takes none. Test: `no extra sheet kept`.
- a program cut several times takes a later day's pieces only as R12a says. Test: `same pieces every run`.
- a kit never holds more units than the rule of a program allows (NR43). Test: `kit within the rule`.
- R14, in the pull request.
Question: none. The kit is 1 to 3 units, as the owner said; a larger kit, and one sheet more where it saves five programs or more, are proposals with their figures, and hang on the owner's answer to the card about the sheet allowance, which is open.

## T021 · The choice is told
How: `nest_blocks.csv` holds for each block the way taken and the sheets and programs of each other way; the plan's Nesting and a trial show them in the block beside the list.
Done when: the figures on the page are the file's. Test: `ways shown`.

## T022 · The plan reads a confirmed project
How: R15 to R17 in the one reader (`plan_build/plan/parts_source.py`) and where the nesting takes its shapes; the build copies the project's list into the plan folder, so a later version changes no built plan. The app writes the list where the engine reads it: the engine imports nothing of the lab (the guard holds).
Done when:
- the same demand built with and without a confirmed project differs only in that model's sheet parts; the difference is in the pull request, on made-up rows. Test: `source by model`.
- a new version of the project changes no plan that was built. Test: `plan keeps its version`.
- the release check names the source of each model and passes on a plan from a project. Test: `check by source`.

## T023 · A model known only by its drawing
How: R18 in the runner and the scheduler.
Done when: a demand line of such a model is planned on the laser and the plan says what is not in it; without a confirmed project the line is refused as an unknown model is today. Tests: `drawing only`, `unknown model`.

## T024 · The menu and the weekly round
How: the menu: Plans, Projects, New plan; Settings at the foot. The round: Drawing, Demand, Check, Accept, Nest, Cutting files, Actual cuts.
Done when: the round leads from a project that waits to its page and on; in the browser `round`.

## T025 · Free nesting and Nesting lab leave the menu
How: R19. Before it, every function of the two pages (the list in the live-trial conversation's tour) is set against Projects, one by one: there, or gone with its reason in `docs/design.md`.
Done when:
- `/free-nest/` and `/nesting-lab/` lead to Projects. In the browser: `old addresses`.
- `screens.mjs diff` shows no function gone without its line.
