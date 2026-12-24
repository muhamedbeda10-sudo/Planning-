# Building and deploying the planner from this repo

Status (2026-12-22, D222): **prepared, not switched on.** The planner on the server is still built from the `planner/` folder of Production-Control (its `planner-image.yml`, on `master`). This repo holds the same code (that folder as of Production-Control `56e54d7b`) joined with the Nesting lab.

## What the two apps share
Nothing at run time (ADR 0110): separate images, Coolify applications, addresses and databases, and no calls either way. The only tie is that the planner's code sits in the other app's repository.

## What the workflow does
`.github/workflows/image.yml` checks the screens, builds the image, checks Nestbolt and the health check, and runs every test suite inside the image. This runs on a pull request, on a push to `main` and by hand.

It pushes `atc-planner:latest` and redeploys only on `main` **and** when the repository variable `PLANNER_LIVE_HERE` is `true`. Until then a merge to `main` changes nothing on the server.

**A redeploy waits for the build that runs** (D223): it asks the planner's `/api/busy` until nothing runs, 90 minutes at most (`scripts/wait_idle.py`). When it cannot ask, or the time is over, it does not redeploy and the run fails and says why; run it again later. The planner is down, or it has to go out now: Actions > Planner image > Run workflow > "Do not wait" (cancel a run of `main` that is waiting first: a new run starts only after it ends). A build started in the 2 to 3 minutes between the last question and the new version is still cut: the new version closes it when it starts ("Failed, build it again").

## The switch
One pass, on Beda's word:

1. Production-Control: check that `planner/` has not changed since `56e54d7b` (`git diff 56e54d7b HEAD -- planner`). If it has, bring the change here first.
2. Back up the planner's data on the server (volumes `/app/97_App/data`, `/app/90_Plans`, `/app/98_Backup`).
3. This repo, Settings > Secrets and variables > Actions. Variables: `COOLIFY_URL` and `COOLIFY_PLANNER_UUID` (same values as in Production-Control). Secret: `COOLIFY_TOKEN` (a token with the deploy permission only). A secret cannot be read back from the other repo: make a new token in Coolify.
   Secret: `PLANNER_URL`, the planner's address with its prefix (`https://<host>/planning`); a secret only because the logs here are public. The login in front of the planner has to let this one path through without signing in: `/planning/api/busy`. It answers yes / no for each kind of work, no names and no figures. Without this no redeploy goes out by itself.
4. GitHub > Packages > `atc-planner` > Package settings > Manage Actions access: this repo has Write.
5. Production-Control: disable the workflow `planner-image.yml`. Two repos must never push one `:latest`.
6. This repo: set `PLANNER_LIVE_HERE` to `true`, then merge to `main` or run the workflow on `main` by hand.
7. Check the planner's address: `/planning/api/ping` gives `build` = the commit of `main`; the plans and the library are there.
8. Production-Control: remove `planner/`, its workflow and what names it (`eslint.config.mjs`, `tsconfig.json`, `.dockerignore`, `deploy.yml`, `scripts/premerge.mjs`, `tests/guards/adrCoverage.test.ts`, `CLAUDE.md`, `DEPLOY.md`).

The image name, the Coolify application, the address and the volumes stay as they are, so no data moves.

**Back:** in Coolify set the image tag to the last `atc-planner:<sha>` built by Production-Control, set `PLANNER_LIVE_HERE` to `false` and enable the other workflow again.
A database migration that ran in between is not undone: take the backup of step 2 back if there was one. The code joined on 2026-12-22 adds no migration to the live one.

## The Nesting lab on the server
It works without anything else. Its copilot stays off until the package `anthropic` is in the image and `ANTHROPIC_API_KEY` is set in Coolify.
