# Asks
What was asked before 2026-12-24 is in `01_Decisions_Log.csv` and in the issues. This repository is public: no names, figures or drawings of the factory here.

| No. | Asked | Date | Lands in |
|---|---|---|---|
| A001 | Put Hadi's check before a merge into every application (here: the planner) | 2026-12-24 | L002 |
| A002 | Finish the faults the release review found: two people saving actual cuts at once, the later save must not wipe the earlier one unseen | 2026-12-24 | L003 |
| A003 | Close the download of the whole database file through the planner's download address | 2026-12-24 | L004 |
| A004 | Refuse a change that reaches the planner from a page of another application on the same domain | 2026-12-24 | L005 |
| A005 | Limit the size of an upload, so a huge file is not read into memory while a build runs; no normal file refused | 2026-12-24 | L005 |
| A006 | Take Hadi's old check before a merge out of the planner; the tests, the build and the independent review stay | 2026-12-26 | L006 (#130) |
| A007 | Hadi on the whole planner: its look and all of its pieces that fit, with ATC's logo and colours; no function, figure or file lost. The plan has the owner's yes (2026-12-29); nothing more is asked until it is finished | 2026-12-29 | six releases (#131, #133, #135, #137, #140, #141), `docs/tasks/README.md` |
| A008 | Whether another page may be kept from showing the planner in its frame: no, it stays allowed | 2026-12-29 | refused by the owner; the planner opens in a frame as before |
| A009 | The planner's efficiency plan, the nesting choice (the owner's yes of 2026-12-30): the nesting settings stay over a new version; a block that was nested with rectangles says why; then, each a release of its own, the smaller sheet edge, the limit on the extra sheets of a repeated layout, and the units and programs of a model | 2026-12-30 | #136 (the settings, the reason); the rest to come |
| A010 | The planner's efficiency plan, the laser hours (the owner's yes of 2026-12-30): count the minutes to load and unload a sheet; a check of the library, run with the tests, that stops a model marked complete with something missing | 2026-12-30 | #132 |
| A011 | The planner's efficiency plan, the owner's yes of 2026-12-30 ("ابدأ بالستة"), items E2 to E6: a running build can be stopped; a plan offers its PDF, stage times, late and backlog lists; nesting works after the week's file was deleted; the library's tables can be read | 2026-12-30 | #134; E5, the actual cuts' file over the server: #143 |
| A012 | The planner's efficiency plan, item E1: a key for Claude, to read, upload, build and nest, never to accept or delete (yes of 2026-12-30, "ابدأ بالستة"); and the path `/api/v1/` alone past the login page, a call without a good key refused (yes on a card the same day, "افتح الباب للـ API") | 2026-12-30 | #145; the path is opened after it |
| A013 | The planner's efficiency plan, its screens: a plan is built only on Build and can be stopped; the late units and those outside the week on the plan's page; the plan's other files; the actual cuts by a file. Everything finished and released without waiting | 2026-12-30 | #143 |
| A014 | No page to read the library's tables | 2026-12-30 | taken out before it was released, #143 |
| A015 | The cutting file goes to the machine as it is: true circles and arcs in place of short lines, and an edge that two parts share is one line | 2026-12-30 | #142 |
| A016 | The combined drawing of a project, uploaded once (DWG or DXF), is the source of its sheet parts; no library step in front of the planner | 2026-12-30 | release 1: this pull request; later: releases 2 and 4 of "The sheet laser" in `docs/tasks/README.md`, after the owner's yes |
| A017 | Several ways of nesting for a project and for projects mixed (a kit of 1, 2 or 3 units, others); the best is taken and repeated until the quantity is done; the fixed rules stay | 2026-12-30 | later: release 3 |
| A018 | The way from the drawing to the machine is clear on the screens; what has no use goes; the plans stored now are trial data | 2026-12-30 | later: releases 1, 2 and 5 |
| A019 | The planner more efficient, the part of the backlog: match it by the MO, so one order written two ways is not planned twice; list the late units and the lines planned once; take the actual cuts from a filled file | 2026-12-30 | #139 |
| A020 | Try the live planner and repair what is found: things can be deleted, stopped and run again; screens that are clear and quick; what is of no use taken out; the nesting judged and repaired | 2026-12-30 | #147 |
| A021 | The planner's efficiency plan, the time of a build (the owner's yes of 2026-12-30): a kit is nested once, the batch study is kept per model, a shorter release check that names the blocks nested with rectangles, and the times of every stage | 2026-12-30 | #138 |
| A029 | Take the dead code out and keep everything simple, without clutter; take out the ways and methods that are of no use | 2026-12-30 | #143 (the database's copy of the library); later: the Excel and Windows code of the days on a PC, addresses and functions nothing calls, after the open pull requests; what the new way of nesting leaves behind, after its release |
| A030 | A new look for New plan and for the tables, after a drawing that was approved: the choices in one line on top and no side column, what needs a look first, a card for each day, one line a row in the tables | 2026-12-30 | the pull request of D241 |
| A031 | Which machine cuts a part is chosen beside it: laser, saw, not cut. A solid rectangle (no hole, no cut at its edges) goes to the saw whatever its size, until a person gives it to the laser | 2026-12-30 | the choice: this pull request; later: the plan follows it, with release 4 |
| A032 | Reader: a drawing made to swell (27 KB of nested blocks) may take some GB of memory until the 3 minutes are over; it is behind the login | 2026-12-30 | later: a limit of memory for the reader, #150 |
| A033 | Reader: an answer given in an earlier version while a newer one is made stays in the earlier one; a project kept under a wrong model number stays in the list | 2026-12-30 | later: with release 4, #150 |
