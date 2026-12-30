#!/usr/bin/env node
// The first step after the checkout in a job that tests the main version after a merge: did the same files pass on the pull request already?
// Copy it into the application, beside its workflows ("Which checks run, and when" in the skill build-line).
//   node .github/hadi-tested.mjs "<check>" "<another check>"
// writes passed=yes to $GITHUB_OUTPUT when each of these checks passed on the pull request and the merge changed no file of it.
// It only reads: contents, checks and pull-requests, with GH_TOKEN. Whatever is not certain is passed=no, and everything runs.
import { appendFileSync, realpathSync } from "node:fs";
import { fileURLToPath } from "node:url";

/** Why the tests need not run again, or an error that says why they must. */
export async function passed(get, sha, names) {
  const no = (why) => {
    throw new Error(why);
  };
  const { tree, parents } = await get(`git/commits/${sha}`);
  if (!parents.length || parents.length > 2) no("this is no merge of one pull request");
  const before = parents[0].sha;
  const pulls = (await get(`commits/${sha}/pulls`)).filter((p) => p.merge_commit_sha === sha);
  if (pulls.length !== 1) no("no pull request was merged as this commit");
  const [{ number, head: last }] = pulls;
  const head = last.sha;
  if (parents[1] && parents[1].sha !== head) no("the pull request had moved on");
  // One that was pointed at the main version later was tested joined to another branch, and is not tested again for that.
  const events = await get(`issues/${number}/events?per_page=100`);
  if (events.length > 99) no("there are too many events to read");
  if (events.some((e) => /base/.test(e.event))) no("the pull request was made against another branch");
  // A pull request is tested joined to the main version of that moment. When it held all of the main version,
  // that joining changed nothing, so its own files are the ones that were tested.
  if ((await get(`compare/${before}...${head}`)).behind_by !== 0) no("the main version had moved on");
  if ((await get(`git/commits/${head}`)).tree.sha !== tree.sha) no("the merge changed files");
  const { check_runs: runs, total_count: all } = await get(`commits/${head}/check-runs?per_page=100`);
  if (all > runs.length) no("there are too many checks to read");
  for (const name of names) {
    const own = runs.filter((r) => r.name === name && r.app?.slug === "github-actions");
    if (!own.length) no(`"${name}" never ran on the pull request`);
    // Whoever started it, the pull request or a hand, it is told of these very files. A run that was left out (a draft)
    // or broken off says nothing about them; one whose last attempt failed or still goes on says no.
    const said = own.filter((r) => !["skipped", "cancelled"].includes(r.conclusion));
    if (!said.length || said.some((r) => r.conclusion !== "success")) no(`"${name}" did not pass on the pull request`);
  }
  return `the same files passed on ${head.slice(0, 7)}`;
}

if (process.argv[1] && realpathSync(process.argv[1]) === fileURLToPath(import.meta.url)) {
  const env = process.env;
  const names = process.argv.slice(2).filter((n) => n.trim());
  if (!names.length) {
    console.error('Name the checks that must have passed: node .github/hadi-tested.mjs "tests" "build"');
    process.exit(2);
  }
  const get = async (path) => {
    const r = await fetch(`${env.GITHUB_API_URL ?? "https://api.github.com"}/repos/${env.GITHUB_REPOSITORY}/${path}`, {
      headers: { authorization: `Bearer ${env.GH_TOKEN}`, accept: "application/vnd.github+json" },
      signal: AbortSignal.timeout(20_000),
    });
    if (!r.ok) throw new Error(`GitHub answered ${r.status} to ${path}`);
    return r.json();
  };
  let hit = false,
    why;
  try {
    if (env.GITHUB_EVENT_NAME !== "push") why = "only a push is asked about";
    else if (env.GITHUB_RUN_ATTEMPT !== "1") why = "this run was started again by hand";
    else {
      why = await passed(get, env.GITHUB_SHA, names);
      hit = true;
    }
  } catch (e) {
    why = e.message;
  }
  console.log(hit ? `::notice::Not run again: ${why}` : `Everything runs: ${why}`);
  if (env.GITHUB_OUTPUT) appendFileSync(env.GITHUB_OUTPUT, `passed=${hit ? "yes" : "no"}\n`);
}
