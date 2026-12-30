# The screens on the Hadi library
Ask A007, decision D230. The owner's yes to this plan: 2026-12-29, on a card. Read by one who did not write it before the card. Each release goes out by itself, with the version before to go back to; none changes a calculation, a rule, the database, an API address or a file that is given out.

| No. | Task | Release | State | After |
|---|---|---|---|---|
| T001 | What stands on every screen, read before and after (`97_App/web/tools/screens.mjs`) | 1 | done | |
| T002 | The frame: menu, first line, search, message, ATC's look, light and dark | 1 | done | T001 |
| T003 | Plans: what wants a decision, the list, a plan beside it | 2 | ready | T002 |
| T004 | A plan: what stands over every tab, and Overview | 2 | ready | T002 |
| T005 | A plan: Days | 3 | waiting | T004 |
| T006 | A plan: Actual cuts | 3 | waiting | T004 |
| T007 | A plan: Nesting | 4 | waiting | T004 |
| T008 | Free nesting | 4 | waiting | T002 |
| T009 | New plan, divided anew: inputs beside the preview; what-if, manual | 5 | waiting | T007 |
| T010 | Nesting lab | 6 | waiting | T007 |
| T011 | Settings, stories, bell, round, what is new, words that are out of date | 6 | waiting | T009 |
| T012 | The kit of before goes, `styles.css` in place of the two sheets | 6 | waiting | T010, T011 |

## For every task
Done when:
- each line that `screens.mjs diff` shows as gone has its new place in `docs/design.md`, or the reason why it went;
- the figures on the page are those of the version before on the same plan, and the files it gives out are the same, byte for byte;
- the names kept in the browser and the parameters of the addresses (`path`, `tab`, `day`, `method`) work as before;
- it was tried in light and dark, on a desk and on a phone, with nothing cut, and no error in the browser;
- two people saving (D225) end as before, where the page saves.
A piece that two pages use stays in both looks until the last page that needs the old one has moved.
