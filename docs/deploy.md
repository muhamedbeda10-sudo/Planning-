# Building and deploying the planner from this repo

Status (2026-12-24): **switched on. The planner on the server is built and released from this repo.** A merge to `main` that touches any file other than `.md` builds, tests, pushes and redeploys by itself; one of `.md` files alone changes nothing on the server, nor does one whose title carries `[skip ci]` (used once, for pull request 130, which touched nothing of the planner; it has no image of its own). How a release is checked before it goes: `docs/release.md`.

Not seen yet: that the server really started what the first automatic release (below) ordered. The workflow ends when Coolify has taken the order; nobody has read `ping` on the live address since.

## What the two apps share
Nothing at run time (ADR 0110): separate images, Coolify applications, addresses and databases, and no calls either way. A copy of the planner's code still sits in the other app's repository (`planner/`, step 6 below); nothing is built from it while its workflow is disabled.

## What the workflow does
`.github/workflows/image.yml` checks the screens, builds the image, checks Nestbolt and the health check, and runs every test suite inside the image (`scripts/test-planner.sh`). This runs on a pull request, on a push to `main` and by hand.

**After a merge the same files are not tested again** (D240). `.github/hadi-tested.mjs` (a copy of `bin/hadi-tested.mjs` of the Hadi repository; it is changed there) asks GitHub whether both jobs passed on the pull request for exactly these files. If so, the run on `main` builds the image, checks Nestbolt and the health check, pushes and redeploys. In every other case everything runs: `main` had moved on, the merge changed a file, a run by hand or started again, no answer. So take `main` into the branch, let both jobs pass, then merge.

The image on `main` is built anew from the tested files. Its Python, system packages, libraries and Nestbolt are compared with those of the tested image (`scripts/image-contents.sh`; the pull request's check carries the number): another number, or none, and the planner's tests run again. The steps "Tested already?" and "What the image is made of" say in the log which way it went.

It pushes `atc-planner:latest` and redeploys only on `main` **and** when the repository variable `PLANNER_LIVE_HERE` is `true`. Any other value: a merge to `main` builds and tests only, and changes nothing on the server.

**A redeploy waits for the build that runs** (D223): it asks the planner's `/api/busy` until nothing runs, 90 minutes at most (`scripts/wait_idle.py`). When it cannot ask, or the time is over, it does not redeploy and the run fails and says why; run it again later. The planner is down, or it has to go out now: Actions > Planner image > Run workflow > "Do not wait" (cancel a run of `main` that is waiting first: a new run starts only after it ends). A build started in the 2 to 3 minutes between the last question and the new version is still cut: the new version closes it when it starts ("Failed, build it again").

## The switch, as it went (2026-12-24, times in UTC)
| | Step | What happened |
|---|---|---|
| 1 | Production-Control's workflow `Planner image` is disabled. Two repos must never push one `:latest` | Told as done at 11:25 by that project; not read from here |
| 2 | Variables `COOLIFY_URL`, `COOLIFY_PLANNER_UUID`, `PLANNER_LIVE_HERE` = `true`, secret `COOLIFY_TOKEN` | Set by the owner. Two were repaired on the way: the token lacked the `deploy` permission, and the uuid was not the planner's |
| 3 | The first live run, by hand with "Do not wait" (run 51588113000, `2ed14662`) | All tests passed and the image was pushed at 13:07. Its deploy order never got through (the two faults above; one try could not connect to Coolify at all). At 13:25 the pushed image was released by hand in Coolify; the container was reported healthy at 13:26 |
| 4 | Look at the live planner: `/planning/api/ping` gives `build` = the commit of `main`; the last accepted plan, the library and Nesting lab open | Not reported here yet |
| 5 | Releases by themselves: the secret `PLANNER_URL`, and the login page lets `/planning/api/busy` through | Approved by the owner; open since 13:38. The first automatic release (pull request 127, `6be34e71`) was merged at 14:20, asked the planner, found nothing running, and Coolify queued the order at 14:31 |
| 6 | After some quiet days, Production-Control removes `planner/`, its workflow and what names it (`eslint.config.mjs`, `tsconfig.json`, `.dockerignore`, `deploy.yml`, `scripts/premerge.mjs`, `tests/guards/adrCoverage.test.ts`, `CLAUDE.md`, `DEPLOY.md`) | Open. Until then nobody enables that workflow: it would put the older planner on the server |

The switch changed no table: both versions have the same 12 migrations.

## When a release stops red
The run's last lines say which one it is. The server stays on the version it had, except perhaps after a timeout.
- **Before `Push`:** a test or the build failed. The server's image is untouched.
- **`Push` answers 403:** GitHub > Packages > `atc-planner` > Package settings > Manage Actions access > this repo, Write.
- **"Not redeployed: ..."** (the wait): something still ran after 90 minutes, the planner did not answer `/api/busy`, or the secret `PLANNER_URL` is not set. The image is pushed; run the failed job again when that is over.
- **"The image is pushed but NOT redeployed":** `COOLIFY_URL`, `COOLIFY_PLANNER_UUID` or `COOLIFY_TOKEN` is empty. Fill it in, run the failed job again.
- **"Coolify refused the deploy":** 403 = the token's permissions (`deploy`); 404 "No resources found" = `COOLIFY_PLANNER_UUID` is not the id after `/application/` in the address of `atc-planner` in Coolify. Repair the value, run the failed job again.
- **A timeout** (`curl: (28)`): "Connection timed out" (seen once, for four minutes) sent nothing, run the failed job again. Any other timeout: Coolify may have taken the order all the same, so look at its Deployments first.

After a red run past `Push`, `:latest` is already the new version, so a Redeploy by hand in Coolify takes it.

`PLANNER_URL` is the planner's address with its prefix (`https://<host>/planning`); a secret only because the logs here are public. The login in front of the planner has to let that one path through without signing in. It answers yes / no for each kind of work, no names and no figures. Opening it was a change of access, on the owner's word (2026-12-24). A new login in front of the planner has to keep that one path open.

## The way back
Needs someone who can open Coolify. Not tried on the server yet.

1. Set `PLANNER_LIVE_HERE` to `false`, so no merge goes live in between, and cancel the runs of `main` that are still going (Actions): one that started before can push or redeploy up to 90 minutes later.
2. When nobody is building a plan (a version from before the switch does not close a build that was cut): Coolify > `atc-planner`, set the image tag and redeploy.
   - One release back: the full commit of the last earlier run of `Planner image` on `main` whose job `Redeploy atc-planner` is green. Not simply the commit before: one that changed `.md` files alone, failed its tests or was dropped from the queue has no image. Before `6be34e71` it is `2ed14662c3195a35ee7eaf52aaee8a960184969f`, the first one pushed from here (its run is red, it was released by hand).
   - Back to before the switch: `f60c933155ff9a3dedc9577e0342957ccc0f6301` (Production-Control, 16-12; `ping` shows its `build` as `0a998266`).

   The newest 20 versions in the package are kept, the build cache among them: about 10 releases later a tag may be gone.
3. Coolify now stays on that tag, and `latest` is still the faulty version until a repair is pushed. Set the tag back to `latest` and `PLANNER_LIVE_HERE` to `true` just before the repair is merged (without them it never arrives), and let nobody redeploy by hand in between: that would bring the fault back.
4. Only to go back to building there, after 1: enable Production-Control's workflow, run it on `master` (its default branch is `dev`, where a run pushes nothing), then set the tag to `latest` and redeploy.

**Without a backup** (the owner dropped it on 2026-12-24, asked about merging the old migrations): this takes the program back, never the data. Plans and actual cuts made after the switch stay, and the old version reads them. What a fault would have written wrong or deleted cannot be brought back, except plans deleted in the app, which are in `98_Backup`. The host also keeps a weekly copy of the whole server (last seen: 20-12 and 13-12); restoring one takes about an hour and takes every application on the server back with it, so it is the last resort.
A later release that adds a migration changes that: its own note must say whether the version before it still starts.

## The Nesting lab on the server
It works without anything else. Its copilot stays off until the package `anthropic` is in the image and `ANTHROPIC_API_KEY` is set in Coolify.

## The door for a program (`/api/v1/`, D233)
A program (a Claude session) reads the plans, uploads a week's workbook, starts a build and generates nesting over `/planning/api/v1/...`, with `Authorization: Bearer <token>`. What each scope opens is one list, `97_App/core/api_token.py`: `read`; `run` (uploads a workbook, builds, nests); `all` (D246: whatever the planner's own screens do, accept, delete, actual cuts and settings too; not the Nesting lab's copilot, whose answers are paid). What a token changes is written under its name, not the owner's. 60 calls a minute a token; each call is in the audit under the token's name.

**Status: open since 2026-12-30**, on the owner's yes: `/api/v1/` alone, a call without a good token refused. The token made that day is of the scope `run`: no accept and no delete. Seen from outside, signed out: 401 on it, the login on everything else. The text of a token is on the server only. The two steps, as they were done:

1. **The login page lets the path through**, by a proxy file of its own (`planner-api-v1.yaml`, beside `planner-busy.yaml`; the proxy reads it by itself): a router for the planner's host with the rule ``PathRegexp(`^/planning/api/v1/[a-z_/]+$`)``, GET, HEAD and POST, a priority above the planner's own router, the planner's service, no login middleware, 5 calls a second from one address (20 at once). That path alone; letters, `_` and `/` only, so no `..` and no `%`. Everything else keeps its sign-in, `/planning/api/busy` as it is today. Check from outside, signed out: `/planning/api/v1/plans` answers 401 with the planner's own words; `/planning/api/plans`, `/planning/api/v1/../plans` and `/planning/api/v1/%2e%2e/plans` (`curl --path-as-is`) show the login or answer 401.
2. **A token is made** in the container (Coolify > `atc-planner` > Terminal):
   `cd /app/97_App && python -m core.api_token make <name> run --days 90` (or `read`, `all`). Its text is shown once: it goes into the settings of whoever calls, never into a repository or a conversation. Where `PLANNING_SHARED_KEY` is set, the caller sends it too (`X-Planning-Key`). `list` shows the names, scopes and last days; `close <name>` ends one at once, without a restart; `scope <name> read|run|all` changes what a token opens from its next call, its text stays.

Of the actual cuts' file a `run` token gets the template and the trial (`dry_run=true`); writing them takes `all`. Of the projects `all` gets uploading a drawing and reading it with its open questions; the answers, the counts, the confirming, and which version is used, are a person's on the page (closed to every token).

**With `all`** a session accepts, deletes or records the actual cuts of a plan only on the owner's word for that very plan: the token opens the door, it is no yes. A deleted plan goes to `98_Backup`; an accept has no undo. The token can be kept for cloud sessions as a network secret of their environment (the session uses it and is not shown it); every session of that environment can then do all this.

Closed again: remove the file of step 1, or `close` every token; either is enough. The file of the tokens (`97_App/data/api_tokens.json`, in the data volume) holds their sha256 only.
