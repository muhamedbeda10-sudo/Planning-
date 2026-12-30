"use client";

import { Button, Job, Notice } from "hadi-ui";
import { useBuildRun, type RunWords } from "@/lib/buildRun";
import { planHref } from "@/lib/format";
import { LinkButton } from "./bits";
import { StopBuild } from "./StopBuild";

/** A build that a page started: where it is, then the new plan it made or why it stopped. A build that ended badly may have
 *  made its plan all the same: the link stands there too. `onAgain` takes the run away, so that it can be started again. */
export function RunJob({ runId, words, onAgain }: { runId: string; words: RunWords; onAgain?: () => void }) {
  const { going, row, text, again } = useBuildRun(runId, words);
  if (!going && !row) return <Notice tone="info" action={onAgain && <Button onClick={onAgain}>Close</Button>}>{words.name} {runId}. {text}</Notice>;
  const done = row?.status === "done", open = !going && row?.excel ? <LinkButton main={done} href={planHref(row.excel)}>{words.open}</LinkButton> : undefined;
  if (row?.status === "cancelled") return <Job title={`${words.name} ${runId}`} state="stopped" words={<span className="pg-words"><span>{text}</span>{onAgain && <span><Button onClick={onAgain}>Close</Button></span>}</span>} />;
  const job = <Job title={`${words.name} ${runId}`} state={going ? "running" : done ? "done" : "failed"} onRetry={onAgain}
    words={done || !open ? text : <span className="pg-words"><span>{text}</span><span>{open}</span></span>} result={done ? open : undefined} />;
  return going && row ? <div className="hd-stack">{job}<div><StopBuild runId={runId} nesting={row.nesting === "yes"} onStopped={again} /></div></div> : job;
}
