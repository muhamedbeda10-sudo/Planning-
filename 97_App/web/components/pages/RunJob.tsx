"use client";

import { Job, Notice } from "hadi-ui";
import { useBuildRun, type RunWords } from "@/lib/buildRun";
import { planHref } from "@/lib/format";
import { LinkButton } from "./bits";

/** A build that a page started: where it is, then the new plan it made or why it stopped. A build that ended badly may have
 *  made its plan all the same: the link stands there too. `onAgain` takes the run away, so that it can be started again. */
export function RunJob({ runId, words, onAgain }: { runId: string; words: RunWords; onAgain?: () => void }) {
  const { going, row, text } = useBuildRun(runId, words);
  if (!going && !row) return <Notice tone="info" action={onAgain && <button type="button" className="hd-btn" onClick={onAgain}><span>Close</span></button>}>{words.name} {runId}. {text}</Notice>;
  const done = row?.status === "done", open = !going && row?.excel ? <LinkButton main={done} href={planHref(row.excel)}>{words.open}</LinkButton> : undefined;
  return <Job title={`${words.name} ${runId}`} state={going ? "running" : done ? "done" : "failed"} onRetry={onAgain}
    words={done || !open ? text : <span className="pg-words"><span>{text}</span><span>{open}</span></span>} result={open} />;
}
