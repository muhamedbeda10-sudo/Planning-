// The planning screens are served from the committed build (out/, README_APP.md: the PC runs it as pulled, with no Node
// build of its own). Audit DEBT-24: nothing tied that build to its source. `npm run build` writes the source's hash into
// out/.source-hash (--write); the planner image workflow runs --check, which fails when the source changed without a
// rebuild. Only what goes into the build counts (tests and lint settings do not); line ends are read as LF, so a Windows
// checkout gives the same hash.
//   node tools/source-hash.mjs           print the hash
//   node tools/source-hash.mjs --write   write it to out/.source-hash (after next build)
//   node tools/source-hash.mjs --check   exit 1 when out/.source-hash is not the source's hash
import { createHash } from "node:crypto";
import { existsSync, readdirSync, readFileSync, statSync, writeFileSync } from "node:fs";
import { join, relative, sep } from "node:path";
import { fileURLToPath } from "node:url";

const WEB = fileURLToPath(new URL("..", import.meta.url));
const DIRS = ["app", "components", "kit", "lib", "public"];
const FILES = ["package.json", "package-lock.json", "next.config.ts", "postcss.config.mjs", "tsconfig.json"];
const STAMP = join(WEB, "out", ".source-hash");

function walk(dir) {
  if (!existsSync(dir)) return [];
  return readdirSync(dir).flatMap((n) => {
    const p = join(dir, n);
    return statSync(p).isDirectory() ? walk(p) : [p];
  });
}

export function sourceHash() {
  const files = [...DIRS.flatMap((d) => walk(join(WEB, d))), ...FILES.map((f) => join(WEB, f)).filter(existsSync)]
    .map((p) => relative(WEB, p).split(sep).join("/"))
    .filter((p) => !/\.test\.tsx?$/.test(p))
    .sort();
  const h = createHash("sha256");
  for (const f of files) {
    h.update(f + "\0");
    const b = readFileSync(join(WEB, f));
    h.update(b.includes(0) ? b : b.toString("utf8").replace(/\r\n/g, "\n")); // a picture as it is
    h.update("\0");
  }
  return h.digest("hex");
}

const mode = process.argv[2];
const now = sourceHash();
if (mode === "--write") {
  writeFileSync(STAMP, now + "\n");
  console.log(`out/.source-hash ${now}`);
} else if (mode === "--check") {
  const built = existsSync(STAMP) ? readFileSync(STAMP, "utf8").trim() : "(none)";
  if (built !== now) {
    console.error(`planner web: out/ was built from other source (out/.source-hash ${built}, source ${now}).\n` +
      "Rebuild it (planner/97_App/tools/build_web.cmd, or npm run build in planner/97_App/web) and commit out/.");
    process.exit(1);
  }
  console.log(`planner web: out/ matches its source (${now})`);
} else {
  console.log(now);
}
