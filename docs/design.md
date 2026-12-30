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
