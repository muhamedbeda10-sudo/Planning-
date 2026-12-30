# The screens
How each page of the planner is divided, and where each function stands. The library is Hadi's (`hadi-ui`), the logo and the colours are ATC's (`97_App/web/lib/look.ts`). A page is described here from the release that moves it (`docs/tasks/README.md`).

## The frame
- **The menu** at the side, narrow: a sign and a word for each page, the whole name under the hand. Order and groups: Plans, New plan, Free nesting, Nesting lab; Settings at the foot. It can be made wide, and that choice is kept. On a phone it is a bar at the foot. The logo goes to Plans.
- **The first line of a page:** the day of the newest demand workbook, with its week, and warning colours once it is over 8 days old (it opens New plan); the page's own controls and actions; the search (Ctrl K: pages and plans; not while a window is open). On a desk the line stays in sight while the page scrolls, so a plan's tabs, Excel and Accept are always there. While a plan is being built, "Building a plan now" stands in the place of the day.
- **Light and dark:** the button at the foot of the menu, and Settings (the only place on a phone). Kept under `theme`, as before.
- **The planner does not answer:** one line over the page. The word "Connected" is no longer shown while all is well.
- **The message** (a build started, something was refused) at the foot; while a window is open at the top, clear of its buttons. A refusal stays 12 seconds, and a message that comes meanwhile stands under it; one that was closed does not come back.
- **Shown in the frame of another page:** no menu and no search; the page with its own bar. The bar is no longer handed to the framing page to draw. The address is still told to it (`planning:location`).
- **Gone:** the entry "Production Control" and the folder sign in place of ATC's logo that showed behind the login (left over since ADR 0110).

## Plans (`/`)
- **What wants a decision**, one card each, over the list: a plan that waits for its actual cuts (the next plan cannot be built before them), and the newest plan that can be accepted, with its sheets by day. Beside that plan, only when there is something to say: a machine over its capacity, units that did not fit, the rough nesting far from the estimate. A card leads to the place on the plan's page. What could not be read is said on its card. With nothing to decide there is no card.
- **The list:** search, source and release check in the first line, as before; more filters, columns, sizes and saved views on the table. A press on a plan's name opens its figures beside the list (its two charts are on the plan's own page), and the arrows there go to the plan before and after; "Open" goes to the plan itself. Export gives the same CSV as before.
- **Delete** asks first, and says why where a plan cannot be deleted (D223).

## A plan (`/plans/view/`)
- **The first line, over every tab:** Overview, Days, Nesting, Actual cuts; the release check (a press opens its list in a window; `tab=check` opens it too), Flags, Excel, the folder (only where the planner runs on the person's own computer), Re-plan, Delete, Accept. A window that is open keeps the search closed: a page picked there would close it, a save still running.
- **Overview, top to bottom:** what must be settled or known before the plan is accepted (backlog conflicts, balances cut down, pieces cut already, a re-plan's days that moved; these stand over every tab), the plan's figures, the machine over its capacity, the units that did not fit, the days that would nest badly (Fit the nesting), sheets and sets a day (two charts, as they are two units; each can be shown as a table), sets of each model by day, capacity by day (figures, no longer a second chart of the same), units outside the workshop file. A press on a figure or a bar opens that day.
- **Gone:** the bar chart of load against capacity; the table of capacity by day beside it says the same figures, with the machine's peak and week. The row of sheets issued by day under the models' table (the chart of sheets, and its table, give them). The number of days beside the word Days (it is the plan's first figure).
