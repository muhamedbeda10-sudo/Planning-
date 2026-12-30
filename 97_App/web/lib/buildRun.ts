"use client";

import { api } from "@/lib/api";
import { useApi, usePoll } from "@/lib/useApi";
import { durationText } from "@/lib/format";

/** The words of a build a plan page started: a nesting (#377) or a re-plan (ADR 0072). */
export interface RunWords { name: string; ended: string; made: string; madeBadly: string; stopped: string; open: string }

/** How long it has run and where it is, as far as it is known. */
export const progressText = (s?: { elapsed_s?: number | null; progress?: string } | null) =>
  [s?.elapsed_s != null && durationText(s.elapsed_s * 1000), s?.progress].filter(Boolean).join(" · ");

/** #377 the build a page started: how long it has run and where it is (the build log's last step or nesting line), then the new
 *  plan (a new plan folder) or why it stopped. Polls the run status while it runs. */
export function useBuildRun(runId: string, words: RunWords) {
  const st = useApi(`nest-run:${runId}`, api.runStatus);
  const s = st.data;
  const row = s?.runs.find((r) => r.run_id === runId);
  const live = !!s?.running && s.run_id === runId;
  const going = !s || live || row?.status === "running";
  usePoll(st.reload, 3000, going);
  const secs = Number(row?.seconds);
  const took = secs > 0 ? ` in ${durationText(secs * 1000)}` : "";
  const why = row?.error ? `: ${row.error}` : "";
  const text = going ? (live ? progressText(s) : st.error ? `Can't read the build status: ${st.error}` : "")
    : !row ? words.ended
    : row.status === "cancelled" ? `Stopped on request${took}.`
    : row.status === "done" ? `${words.made}${took}.`
    : row.excel ? `${words.madeBadly}${took}, but not cleanly${why}.`
    : `${words.stopped}${took}${why}. The build log is on New plan, under Earlier builds.`;
  return { going, row, text, again: st.reload };
}
