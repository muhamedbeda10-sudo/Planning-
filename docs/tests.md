# What is tried before a release of the screens
The checks that run by themselves are in `.github/workflows/image.yml`. These stand beside them.

1. **What stands on every screen.** `node tools/screens.mjs read <address> <file>` in `97_App/web`, against the version before and the new one, on two copies of the same data; then `diff`. Each line that is gone has its place in `docs/design.md`.
2. **The tasks,** in a browser on the temporary copy: upload the week's workbook, preview, release check, accept, nesting of a day, its files, the Excel files, actual cuts, the next plan takes the rest. What each release tried stands in its pull request.
   For the page Projects: `node tools/projects.mjs <address> <folder of the temporary copy>` in `97_App/web` (a test's name after them runs that one). It makes its own drawings and made-up today's data, and keeps projects in the copy it is given, so never give it a real one.
   For the menu, the weekly round and the addresses of before: `node tools/round.mjs <address> <folder of the temporary copy>` in `97_App/web` (`round`, `old addresses`). The copy needs a plan; a made-up project stays in it.
3. **The files** (CSV, Excel, DXF list) of both versions on the same plan are the same.
4. **What cannot be tried here:** the laser's own software, the login, the speed of the server, the lab's copilot.
