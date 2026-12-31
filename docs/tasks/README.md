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
Asks A016 to A018 in `docs/asks.md` (numbers taken again at the merge). Read at 5a42c39 and again at 16272bc; the findings of both readings are worked in. If the owner takes the proposal that pieces for a unit are written beside the part in the drawing, R8 changes and a task is added. The owner's yes: 2026-12-30, on the card in the planning conversation, with the answer "one sheet more where it saves five programs or more". Nothing below is in use before its release. Each release is built in the conversation that measured its part and read on Opus by one who did not build it. By the owner's word of 2026-12-30: the nesting engine, the reading of drawings, the files for the machine, calculations and the server's doors are built on Opus; screens, their tests and the papers on Sonnet at high effort, as tasks of their own (the column Built on). The plans on the planner are trial data: no release moves, converts or deletes them, and none has to keep an old plan's look.

Words: a **project** is a model with its combined drawing. **Today's data** is `10_TX_Library/` as the plan reads it now. A **block** is what one nesting holds: a day, a laser, a material, a thickness and a sheet size. A **way** is how a block is laid: a kit of 1, 2 or 3 units that is repeated, one sheet that is repeated, the free layout, each with the layout of the rest.

| No. | Task | Release | State | After | Ask, rules | Built on |
|---|---|---|---|---|---|---|
| T013 | The image opens DWG | 1 | done | | A016, R1 | Opus |
| T014 | A combined drawing is read: parts by thickness, what is left out, what is open | 1 | done | | A016, R2 to R5 | Opus |
| T015 | The store of projects: the file, its list, the answers, the versions | 1 | done | T014 | A016, R6, R7 | Opus |
| T016 | What the drawing does not say is proposed from today's data | 1 | done | T015 | A016, R8, R9 | Opus |
| T017 | The page Projects: the list, a project beside it, Needs an answer, Confirm | 1 | done | T015, T016 | A016, A018 | Sonnet |
| T018 | The page Nest: projects, units and loose parts laid without a plan, stop, again, delete | 2 | done; what it lacked came with release 5: the page's name, thicknesses and assemblies, the sheet of a thickness, two and more trials side by side, the operator's programs beside a trial, and R23 on the page. Later units for the free room became "the orders of the week that fill it" (asked 31-12), built after release 5 | T017 | A017, A018, R10 | Opus (server), Sonnet (page) |
| T019 | The cutting files of a trial | 2 | building | T018 | A016, R10 | Opus |
| T020 | The ways of a block, and the choice between them | 3 | ready | | A017, R11 to R14 | Opus |
| T021 | The choice is told: the way taken and the figures of the others, on a plan and on a trial | 3 | waiting | T018, T020 | A017 | Sonnet |
| T022 | The plan reads a confirmed project | 4 | building | T015, T016, T017 | A016, R15 to R17 | Opus |
| T023 | A model known only by its drawing can be planned | 4 | building | T022 | A016, R18 | Opus |
| T024 | The menu and the weekly round follow the way from the drawing to the machine; a build goes on into its nesting | 5 | done | T019, T022 | A018 | Sonnet |
| T025 | Free nesting and Nesting lab leave the menu; every function of theirs has its place or its reason | 5 | done | T024 | A018, R19 | Sonnet |
| T026 | Several drawings at once, and the counts of their parts by an Excel file | 4 | building | T015 | A035 | Opus |

## Rules of this plan
Each becomes a row of `01_Decisions_Log.csv` in the release that brings it. Real figures and names are on the owner's card, not here (this repository is public).

| | Rule | Example (made up) |
|---|---|---|
| R1 | A DWG is opened by LibreDWG `dwg2dxf`, a program of its own in the image, at a pinned version, with its licence (GPL 3 or later) and the address of its source beside it. No new cost. A file it cannot open is refused with the reason and "save it as DXF and upload that"; nothing is kept | A DWG of an unknown version: refused, nothing stored |
| R2 | A part stands under a thickness when the heading above it in its column and the nearest heading agree. The nearest is read straight to the headings, or from part to part up to a heading; one of the two is enough (assumed 2026-12-30: straight alone left 21 of 34 parts of a real drawing open), and where only the neighbours agree the page says so. Where neither agrees it is open, with both. No heading that names a material: MS. A material with no thickness: asked once. Asked too, though the headings agree, where every row of today's data of that size (the model's own, else the other models') has another thickness, and where a part stands far from every heading and from the parts that one leads to (its own may be missing: seen on 5 of 256 real drawings) | A body under "8 mm" by column and "3 mm" by nearness: open |
| R3 | A heap of joined lines with very many loose ends is a picture, and an outline larger than every sheet is a frame: both are shown as "left out", never dropped unseen, and a person can take one back in. Three outlines and more that touch are the faces of a view, left out in the same way. An outline larger than every sheet with little but round holes in it and no text is a plate: asked about. Lines on a part that close no outline are asked about once: they are only marks, or the drawing is repaired | An isometric view of 600 lines: one "left out" entry |
| R4 | An outline that does not close is no part. It is pointed at with its gap. It is closed only by a person's press, and only up to 0.5 mm; a wider one is repaired in the drawing | A gap of 0.3 mm: one press. 0.8 mm: refused |
| R5 | The combined drawing that was uploaded is what is cut (it replaces D212, by which the drawing per thickness was right). The model and the units in its title are read and shown; they decide nothing | |
| R6 | A project's file, its list and its answers are kept by version under `97_App/data/projects/<model>/<version>/`, never in git. An upload makes a new version and changes none; an earlier one can be made the one in use again. A plan and a trial name the version they were made from | Version 2 uploaded: a plan built on version 1 still says 1 |
| R7 | An upload is held to the size limit of every upload (30 MB), to a time limit, and is read in a process of its own, one at a time. The model's number is checked against its pattern and never becomes a path by itself (H002). Two screens answering one project: the later save of the same answer is refused and shows the other (H001, H009) | |
| R8 | Pieces for a unit, and the assembly, are never taken from a drawing. They are proposed from today's data by size, thickness and material, the model's own rows first, then the same part in other models, each with where it came from. A proposal counts only once a person confirmed the list. What has no proposal is typed once | 29 of 31 proposed, 2 typed |
| R9 | The drawing is the whole of the project (owner, 2026-12-30): a part that today's data holds and the drawing does not show is not planned, and nothing is filled in from today's data. An assembly (tank, cover, core frame; cable box where the data has one) of which nothing is drawn is said on the page and stops nothing. A model without a drawing works on today's data and is marked "needs a drawing". A part whose pieces nothing proposes is counted at the top of the page, and no list is confirmed while one has none | Nothing of the core drawn: one line, Confirm goes on |
| R10 | A trial is laid as a block of a plan is, and its cutting files come from the one export (`nest_dxf.write_all`, pull request 142): no second export. A trial writes to no plan, backlog or machine | |
| R11 | The fixed rules do not change with the way: the gap, the edge, turning, the validator's checks, and the sheet allowance as it is in the main version. The limit of 3 units a program and the changed allowance (A2, A3 of the efficiency plan) were stopped by the owner on 2026-12-30, as the coordinating conversation reports: no kit limit is assumed beyond the 1 to 3 units of this plan's own kits, and the repeated sheet has none. A way that would need one to give is not laid | |
| R12 | Every block is laid in each way that fits it, today's own way among them, the projects of the block together. (Trying the programs made earlier in the week too was taken out on 2026-12-30: 205 programs in place of 207 on a week, not worth its code.) One is taken: the fewest sheets; among those the fewest programs; among those the shortest cut; then the smaller kit (in free nesting and in plans since D250: the largest clean piece at an end of a sheet, then the way in rows, come before the shortest cut). One sheet more than the fewest is taken, inside the sheet allowance in force, only where it saves five programs or more (the owner's yes on the card, 2026-12-30). This replaces how a repeated and a free layout are weighed today (D180 and D209 as the code names them in `nest_modes.py`: Production-Control's numbers, not this log's rows) and ADR 0073's one way of nesting: where the free layout needs fewer sheets by more than that one, it now wins, with more programs. A block on a day that gave pieces to an earlier day takes no sheet more than today (#479) | 26 sheets in 21 programs against 26 in 4: the second |
| R12a | New with the repeated sheet: a program that is cut several times takes pieces of a later day into its free room only when every run of it takes the same ones. One exception, assumed and decided after the yes: the last run may take more and be a program of its own, where the later days save a sheet for fewer than five programs more, the price of a sheet in R12 | A sheet cut 12 times and a later day that needs 5 of a part: none of that part is taken |
| R13 | The search of a block is held to a fixed amount of work for each way (tries, not seconds), so the same inputs give the same layout on any server (D035, D168; the release check nests again and compares). A safety time that ends a block marks it, and it is laid as today | |
| R14 | Release 3 goes out only when a whole real week, nested before and after on the same plan with its pieces of later days, has fewer different programs and no more sheets than before, or one more for each five programs saved (the owner's answer on a card, 2026-12-30: 548 sheets for 547, 245 programs for 394), counted on the sheets as they are cut in the end, measured with the owner's answers in force. The figures stand in its pull request | |
| R15 | For a model with a confirmed project the plan's sheet parts are the project's (shape, thickness, material, pieces for a unit, assembly), and nothing beside them (R9); its profiles and fin rows stay from today's data. A model without one is planned as today. Nothing of today's data is deleted | |
| R16 | The shapes the plan nests for such a model are the drawing's own, made into points finely enough (0.01 mm) for the export to find the arcs again | |
| R17 | The release check compares the plan with the source in force for each model, and names it | |
| R18 | A model that only a drawing knows is planned for the sheet laser alone; the plan and the page say that its profiles and fins are not in it | |
| R20 | A part drawn at another thickness than the one row of today's data of its size takes the drawing's thickness and the row's name and count, and stands under Different from today's data; with several such rows it is asked which one it is. Outlines of one size that share one row of the data share its count: it is proposed once and split by a person | A lug of 16 mm drawn, 10 mm in the data: 16 mm is cut, once |
| R21 | A confirmed project's parts keep the thickness and the material of the confirmed list and the shape of the drawing: the plan does not move them to the thicknesses of the ERP rows or force a material or a sheet on them (`plan.py`, `map_thk`). Their sheet size: of the sizes the operator has cut in that material and thickness, the one that gives the smaller total sheet area for the trial or the block; none known: 1220 x 2440 | A 16 mm part stays 16 mm |
| R22 | The model of an upload is picked by the person, proposed from the title; where the title names another model it stands under Needs an answer. "Use today's data again" takes a project out of use for the plan without deleting it. A new version starts with the answers of the one before for the parts that are the same; until it is confirmed the plan reads the confirmed one. The same file uploaded again is the same version. A plan built from a version that is no longer the one in use says so on its page and beside its cutting files | |
| R23 | A project that is not confirmed can be laid as a trial, marked so, with its open counts shown as taken for 1; it gives no cutting files | (server: `draft` of `free_nest/parts`, with the sign that `free_nest/start` asks for) |
| R24 | A drawn part is named by its thickness and its number in the confirmed list, with the name of the matched row of today's data where there is one; the name does not change between versions for a part that is the same | |
| R19 | Gone from the screens with release 5: the entries Free nesting and Nesting lab (their addresses lead to Nest, and the bell, the button on Plans, the news and the stories that pointed to them with them), the tab Copilot (never switched on), the tab Parts and sheets (its answers are Needs an answer of a project; a sheet size is added in a trial's settings). Their code on the server and their data stay; the way back is the version before | |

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
How: `97_App/core/projects.py` (the guard `NestingLabApart` of `test_one_way_guards.py` names it beside `core/nest_lab.py` as a door to the lab's reader), with its addresses in `app.py`, behind the same login as every other (upload, list, one project, an answer, confirm, use a version). Data as R6. The reading runs as a program of its own (as `core/nest_lab.py` does), and `/api/busy` holds an update back while one runs.
Done when:
- an upload over the limit, a file that is no drawing, and a model number that is no model are refused with the reason, and nothing is kept. Tests: `upload refused`, in the browser `refused file`.
- a second upload is version 2 and version 1 opens unchanged; "use version 1" makes it the one in use. Test: `versions`.
- the same answer saved from two screens: the second is refused and shows the first. Test: `two answers`.
- a list is confirmed only when nothing is open; the refusal names what is. Test: `confirm refused while open`.
- R22: the same file twice is one version; a new version carries the answers over; "Use today's data again" and back. Tests: `same file`, `answers carried`, `back to today's data`.

## T016 · What the drawing does not say is proposed
How: R8 and R9 as one function over today's data (`core/library.py` reads it; nothing is written there).
Done when:
- a part of the size, thickness and material of one row of its model gets that row's pieces and assembly, marked "from this model"; two rows that fit leave it open with both. Tests: `proposed from the model`, `two rows fit`.
- R9. Tests: `the drawing is the whole`, `nothing without a count`.
- R20. Tests: `other thickness in the data`, `two outlines share a count`, `one count for outlines near one size`.

## T017 · The page Projects
How: `web/app/projects/`, with the library's pieces only (D230). The list (project, drawing and version, parts read, what waits, what the plan reads); a project opens beside the list: the drawing with its parts coloured by thickness and what was left out in grey; beside it only what needs an answer, each with its answers as buttons; what is settled is one counted line that opens the whole table; Different from today's data; Confirm; Earlier versions. Empty, reading, failed and refused each say what to do. The menu gets Projects after Plans.
Done when:
- from an upload to a confirmed list with two answers: counted in presses in the browser test `upload to confirmed`.
- a project with nothing open shows no question and one line. In the browser: `nothing open`.
Question: none.

## T018 · The page Nest
How: one page in place of Free nesting and the lab's Trials. A trial takes projects with their units and loose parts with their pieces, of several models, each line changed or removed as today, and lays them by the plan's own nesting as a free nesting does (`core/free_nest.py`, `plan_build/plan/free_nest.py`). For a project the app writes its confirmed list, shapes as points (R16) and names (R24) where the engine reads them, marked so that the export cuts them exactly and not on the CHECK layer, and so that R21 holds; a model without a project comes from today's data. Under More settings: thicknesses and assemblies, a sheet size to add, later units for the free room. The last 20 trials are kept, as free nestings are today. The list of trials with stop, again and delete (the addresses the live-trial conversation adds). A trial opens with its figures, each thickness and its drawings; two ticked stand side by side.
Done when:
- a trial of a confirmed project names its version and lays every piece of its list times its units, at the drawing's thickness and material. Tests: `trial pieces`, `thickness kept`.
- R23. Test: `trial of an unconfirmed project gives no files`.
- a drawn piece is written on the cutting layer, not on CHECK. Test: `drawn piece is cut exactly`.
- while a plan is built a trial waits or is refused as a free nesting is today, and the other way round. Test: `one at a time`.

## T019 · The cutting files of a trial
How: R10. The files, their ZIP and index as a free nesting gives them.
Done when:
- the files of a trial are those `nest_dxf.write_all` writes for the same layout. Test: `trial files`.
- the lab's own export (`nestlab/place/export.py`) is called by no page and no plan. Test: the guard of `test_one_way_guards.py`.

## T020 · The ways of a block, and the choice
How: the choice between the ways has one place, `nestlab/produce/strategy.py`, over the lab's placers and its one validator. `plan_build/plan/nesting.py` calls it for each block and keeps what belongs to the day (#479, NR30, NR36); a trial calls the same. The lab's `produce` becomes part of a plan with this release and by this plan's yes: the guard `NestingLabApart` of `test_one_way_guards.py` is changed to say exactly which modules a plan may call, and the files still come from `nest_dxf.write_all` (R10). This call was not tried when the plan was written: its first task is to try it on one block, and to say so if it does not hold. The rough preview, the batch study (the owner's pick of a batch for a model, D211 in Production-Control's numbers), the operator's own programs (NR36) and the cache of layouts ask the same choice, or say in the pull request why not. The settings of the nesting get nothing new to pick: the choice is by the figures.
Done when:
- on blocks the test makes, where the best way is known, that way is taken; a tie in sheets goes to the fewer programs. Tests: `way taken`, `tie on sheets`.
- a block of two models is laid with both on a sheet where that needs no more sheets. Test: `mixed block`.
- a block that may take no extra sheet takes none. Test: `no extra sheet kept`.
- a program cut several times takes a later day's pieces only as R12a says. Test: `same pieces every run`.
- a kit never holds more units than the rule of a program allows (NR43). Test: `kit within the rule`. (Falls away with NR43, which R11 stopped.)
- R14, in the pull request.
Question: none. The kit is 1 to 3 units, as the owner said; a larger kit, and one sheet more where it saves five programs or more, are proposals with their figures, and hang on the owner's answer to the card about the sheet allowance, which is open.

## T021 · The choice is told
How: `nest_blocks.csv` holds for each block the way taken and the sheets and programs of each other way; the plan's Nesting and a trial show them in the block beside the list.
Done when: the figures on the page are the file's. Test: `ways shown`.

## T022 · The plan reads a confirmed project
How: R15 to R17 and R21 in the one reader (`plan_build/plan/parts_source.py`), and in every other place that reads `tx_cut_parts.csv` or `tx_models.csv` by itself today (`nesting.py`, `release_check2.py`, `build_xlsx3.py`, the scheduler, the runner): each goes through the one reader. The list is copied once, at the start of a build, a preview or a what-if; the build copies the project's list into the plan folder, so a later version changes no built plan. The app writes the list where the engine reads it; the reader of drawings is never called from a build.
Done when:
- the same demand built with and without a confirmed project differs only in that model's sheet parts; the difference is in the pull request, on made-up rows. Test: `source by model`.
- a new version of the project changes no plan that was built. Test: `plan keeps its version`.
- the release check names the source of each model and passes on a plan from a project. Test: `check by source`.
- the sheets, the laser hours and the share between the lasers of that model before and after, in the pull request, on made-up rows.

## T023 · A model known only by its drawing
How: R18 in the runner and the scheduler.
Done when: a demand line of such a model is planned on the laser and the plan says what is not in it; without a confirmed project the line is refused as an unknown model is today. Tests: `drawing only`, `unknown model`.

## T024 · The menu and the weekly round
How: the menu: Plans, Projects, Nest, New plan; Settings at the foot. The round: Drawing, Demand, Check, Accept, Nest, Cutting files, Actual cuts. A build goes on into the nesting of its plan by itself, with a tick to leave it out, so nobody comes back to press Generate nesting. What is slow in the calculation itself is the work of pull request 138 and is not planned here; the words, columns and blocks that say nothing on Plans, New plan and a plan are taken out by the live-trial conversation.
Done when: the round leads from a project that waits to its page and on; in the browser `round`.

## T025 · Free nesting and Nesting lab leave the menu
How: R19. Every function of the two pages (the tour's `functions.json`) is set against Projects and Nest, one by one: there, or gone with its reason in `docs/design.md`. Gone by this plan: picking the way and the units of a kit by hand (R12 picks), the order of the goals, the search time. Kept on Nest: the operator's own programs beside a trial, three or more side by side, the drawings of another way of a block one press away.
Done when:
- `/free-nest/` and `/nesting-lab/` lead to Nest, and no link of the bell, Plans, the news or a story leads nowhere. In the browser: `old addresses`.
- `screens.mjs diff` shows no function gone without its line.

## T026 · Several drawings at once, and their counts by a file
How: the page sends the files one after the other through the same upload and `keep`; the server reads one at a time, as before. The counts: `core/project_counts.py`, the same answers and rules as the page (`projects.answer`), in the manner of the actual cuts by a file (`cut_import.py`).
Done when:
- Tests: `test_project_counts.py`. In the browser: `several drawings and their counts by a file`.
- The list of forty waiting projects is answered in under a second.

## T027 · Today: sheets in stock, the shift's programs and a paper for each
How: `core/today.py` reads the nestings as they were built and changes none; `core/sheet_paper.py` draws the papers; migration 0014 (two new tables). The page `web/app/today/`, the same calls on `/api/v1/`.
Rules: a sheet nobody typed is not checked, 0 is none; compared with the sheets drawn, a day not nested by the plan's own figure, marked as an estimate; accepted plans take the sheets first, days in the order of their dates; the stock falls only on Done, and a take-back gives back only what was cut after the last count; it warns and stops nothing.
Done when: `test_today.py`, `lib/today.test.ts`; in the browser: a count, a short sheet, Done, a part of a program, its minutes, a take-back, a count changed by somebody else, a day not nested.
Later releases, agreed with it: learned cutting times; a nesting that stops at the sheets there are. A laser down or an urgent order on a running plan is T028.

## T028 · A laser down, an urgent order, in a plan that runs
How: the engine works the days out (`engine/scheduler/keep_plan.py`, `change_plan.py`), the server asks it on the side and builds the way picked with the one build (`core/plan_change.py`; the plan method `manual` with the days worked out; `replan` with `whole`). The page `web/app/change/`, the same calls on `/api/v1/`. No migration.
Rules: D253. Everything recorded as cut on Today is read again at the build and at the accept, in one transaction; a sheet recorded in between refuses the accept.
Done when: `test_keep_plan.py`, `test_plan_change.py`, `lib/change.test.ts`; on a week's plan that was accepted and partly cut: pieces cut + pieces of the new plan = pieces of the old one, part by part, and the new plan is changed once more.

## Going back
A release goes back by the version before it (`docs/deploy.md`), which takes the later ones with it: each later release is then put out again from the main version without the one that went back. The data of projects and trials stays where it is.
