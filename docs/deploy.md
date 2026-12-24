# Building and deploying the planner from this repo

Status (2026-12-22, D222): **ready, not switched on** (steps checked again on 2026-12-24). The planner on the server is still built from the `planner/` folder of Production-Control (its `planner-image.yml`, on `master`). This repo holds the same code (that folder as of Production-Control `56e54d7b`) joined with the Nesting lab.

## What the two apps share
Nothing at run time (ADR 0110): separate images, Coolify applications, addresses and databases, and no calls either way. The only tie is that the planner's code sits in the other app's repository.

## What the workflow does
`.github/workflows/image.yml` checks the screens, builds the image, checks Nestbolt and the health check, and runs every test suite inside the image. This runs on a pull request, on a push to `main` and by hand.

It pushes `atc-planner:latest` and redeploys only on `main` **and** when the repository variable `PLANNER_LIVE_HERE` is `true`. Until then a merge to `main` changes nothing on the server.

**A redeploy waits for the build that runs** (D223): it asks the planner's `/api/busy` until nothing runs, 90 minutes at most (`scripts/wait_idle.py`). When it cannot ask, or the time is over, it does not redeploy and the run fails and says why; run it again later. The planner is down, or it has to go out now: Actions > Planner image > Run workflow > "Do not wait" (cancel a run of `main` that is waiting first: a new run starts only after it ends). A build started in the 2 to 3 minutes between the last question and the new version is still cut: the new version closes it when it starts ("Failed, build it again").

## The switch
On the owner's word only, and with this page's own version of the workflow and scripts on `main`. Nothing below has been done. Checked on 2026-12-24, so not steps any more:
- Production-Control's `planner/` has not changed since it was brought here (`56e54d7b`): the same tree on its `master` and `dev`, and in the image the server pulls. **Check again on the day:** `git rev-parse <commit>:planner` gives `1669a06c`. If it does not, bring the change here first.
- This repo reaches the package `atc-planner`: it made the package, pushed to it until 09-12 and reads it today. Write access was not tried again; if it is gone, step 3 stops at `Push` with a 403 and the server stays as it is: GitHub > Packages > `atc-planner` > Package settings > Manage Actions access > this repo, Write, and run again.
- The database: both versions have the same 12 migrations, so the switch changes no table and deletes nothing. The live code, then this one, then the live one again were started on one database: same rows, no error.

| | Step | Who | How it is checked | How it is undone |
|---|---|---|---|---|
| 1 | Production-Control: disable the workflow `Planner image` (Actions > Planner image > ... > Disable workflow). Two repos must never push one `:latest` | The Production-Control project | The workflow shows as disabled, and no run of it is in progress. The server does not notice | Enable it |
| 2 | This repo, Settings > Secrets and variables > Actions. Variables `COOLIFY_URL` and `COOLIFY_PLANNER_UUID` (copy them from Production-Control), secret `COOLIFY_TOKEN` (a new token in Coolify, deploy permission only: a secret cannot be read back). Last, and only after step 1: variable `PLANNER_LIVE_HERE` = `true` | The owner | The names are listed. Nothing starts by itself, but from here every merge to `main` pushes `:latest`; until step 5 it stops red before the redeploy, and a Redeploy by hand in Coolify would take it | Set `PLANNER_LIVE_HERE` to `false` |
| 3 | When nobody is building a plan, and nobody starts one until step 4 is done (the redeploy comes about 15 minutes after the click): Actions > Planner image > Run workflow, on `main`, with "Do not wait" | Claude | About 15 minutes; `Push` and `Redeploy atc-planner` are green. Green means that Coolify has the order; give it 10 minutes | The way back, below |
| 4 | Open the planner, signed in: `/planning/api/ping` gives `build` = the commit of `main`; the last accepted plan, the library and Nesting lab open | The owner (Claude cannot reach the address) | | The way back, below |
| 5 | Later releases by themselves: the secret `PLANNER_URL`, and the login page lets `/planning/api/busy` through (see below the table). Until then a merge builds and pushes, and stops red before the redeploy | The owner, or who runs the server | The next merge redeploys without help | Close the path again |
| 6 | After some quiet days, Production-Control: remove `planner/`, its workflow and what names it (`eslint.config.mjs`, `tsconfig.json`, `.dockerignore`, `deploy.yml`, `scripts/premerge.mjs`, `tests/guards/adrCoverage.test.ts`, `CLAUDE.md`, `DEPLOY.md`) | The Production-Control project | Its own checks | Revert the commit |

`PLANNER_LIVE_HERE` missing: step 3 is green and nothing is pushed; its summary says so. A Coolify value missing: step 3 fails after the push, the image is there, the server is not redeployed. Put the value in and run again.

`PLANNER_URL` is the planner's address with its prefix (`https://<host>/planning`); a secret only because the logs here are public. The login in front of the planner has to let that one path through without signing in. It answers yes / no for each kind of work, no names and no figures. Opening it is a change of access: it needs the owner's word of its own.

The image name, the Coolify application, the address and the volumes stay as they are, so no data moves.

## The way back
Needs someone who can open Coolify; Claude cannot.

1. Set `PLANNER_LIVE_HERE` to `false`, so no merge goes live in between, and cancel the runs of `main` that are still going (Actions): one that started before can push or redeploy up to 90 minutes later.
2. When nobody is building a plan (the old version does not close a build that was cut): Coolify > `atc-planner`, set the image tag to the last one before the switch and redeploy. That is
   `f60c933155ff9a3dedc9577e0342957ccc0f6301` (Production-Control, 16-12; `ping` shows its `build` as `0a998266`). The newest 20 versions in the package are kept, the build cache among them: about 10 releases later this one may be gone.
3. Coolify now stays on that tag. To try the switch again: set the tag back to `latest` first, or the new version never arrives.
4. Only to go back to building there, after 1: enable Production-Control's workflow, run it on `master` (its default branch is `dev`, where a run pushes nothing), then set the tag to `latest` and redeploy.

**Without a backup** (the owner dropped it on 2026-12-24, asked about merging the old migrations): this takes the program back, never the data. Plans and actual cuts made after the switch stay, and the old version reads them. What a fault would have written wrong or deleted cannot be brought back, except plans deleted in the app, which are in `98_Backup`. The host also keeps a weekly copy of the whole server (last seen: 20-12 and 13-12); restoring one takes about an hour and takes every application on the server back with it, so it is the last resort.
A later release that adds a migration changes that: its own note must say whether the version before it still starts.

## The Nesting lab on the server
It works without anything else. Its copilot stays off until the package `anthropic` is in the image and `ANTHROPIC_API_KEY` is set in Coolify.
