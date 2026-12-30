"use client";

import { useState } from "react";
import { ScrollText } from "lucide-react";
import { Button } from "hadi-ui";
import type { RunRow, RunStatus } from "@/lib/api";
import { durationText } from "@/lib/format";
import { BUILD_STEPS, buildStep } from "@/lib/newPlan";

/** How long the last build that finished without nesting took, in words ("" = none known). */
export function lastTook(runs: RunRow[] | undefined) {
  const s = Number(runs?.find((r) => r.nesting !== "yes" && (r.status === "done" || (r.status === "release_failed" && r.excel)) && Number(r.seconds) > 0)?.seconds);
  return s > 0 ? durationText(s * 1000) : "";
}

/** A build of the page as it runs: its four steps, each done, on or to come, as far as its log says (no share is worked out),
 *  its seconds so far and what the last one took. `live` = the status while it is this build that runs; null as it starts. */
export function Steps({ title, runId, live, took, onLog }: { title: string; runId: string | null; live: RunStatus | null; took: string; onLog: () => void }) {
  // the log that is read is the end of it: a step once reached stays reached
  const [seen, setSeen] = useState({ id: "", step: 0 });
  const id = runId ?? "", at = Math.max(seen.id === id ? seen.step : 0, live ? buildStep(live.log) : 0);
  if (id && (seen.id !== id || seen.step !== at)) setSeen({ id, step: at });
  const so = live?.elapsed_s != null ? `${durationText(live.elapsed_s * 1000)} so far.` : "It starts.";
  return (
    <section className="pg-card" aria-label={title}>
      <h2>{title}</h2>
      <ol className="pg-steps">
        {BUILD_STEPS.map((name, i) => (
          <li key={name} data-state={i < at ? "done" : i === at ? "on" : "todo"} aria-current={i === at ? "step" : undefined}>
            {name}<span className="hd-sr">{i < at ? ", done" : i === at ? ", now" : ", to come"}</span>
          </li>
        ))}
      </ol>
      <div className="hd-row">
        <p className="hd-muted hd-grow" role="status">Step {at + 1} of {BUILD_STEPS.length}: {BUILD_STEPS[at]}.</p>
        <p className="hd-muted">{so}{took && ` The last build took ${took}.`}</p>
        <Button variant="quiet" icon={<ScrollText />} onClick={onLog}>See the build log</Button>
      </div>
      {live?.progress && <p className="hd-note"><bdi dir="ltr">{live.progress}</bdi></p>}
    </section>
  );
}
