"use client";

import { useEffect, useMemo } from "react";
import { Notifications, useStored } from "hadi-ui";
import { api, type FreeJob, type RunRow } from "@/lib/api";
import { bellNotes, bellTasks, nowRead, pastPreviews } from "@/lib/bell";
import { SEE_LOG, useAgain, useApi, usePoll } from "@/lib/useApi";

const NO_JOBS: FreeJob[] = [];

/** What ended since somebody last looked, and the actual cuts that wait. `runs` is what the frame asks for anyway. */
export function Bell({ path, runs }: { path: string; runs: RunRow[] | null }) {
  const [read, setRead] = useStored<string[] | null>("bell-read", null);
  const jobs = useApi("free-jobs", api.freeJobs), backlog = useApi("backlog", api.backlog), known = !!runs && !!(jobs.data || jobs.error);
  usePoll(jobs.reload, 20000, known, false);
  // after a build, and on another page (cuts may have been entered or a plan accepted there)
  useAgain(runs && `${path}|${runs[0]?.run_id}${runs[0]?.status}`, backlog.reload);

  const notes = useMemo(() => bellNotes(runs ?? [], jobs.data?.jobs ?? NO_JOBS, read), [runs, jobs.data, read]);
  useEffect(() => {
    if (!known) return;
    // the first visit begins with everything read; a preview is shown on New plan itself, so there it is no news
    const seen = [...pastPreviews(runs, read ?? []), ...notes.filter((n) => read === null || (!n.read && n.preview && path.startsWith("/new"))).map((n) => n.id)];
    if (read === null || seen.length) setRead(nowRead(read, seen));
  }, [known, runs, read, notes, path, setRead]);
  return (
    <Notifications tasks={bellTasks(backlog.data?.pending ?? [])} onReadAll={() => setRead(nowRead(read, notes.map((n) => n.id)))}
      notes={notes.map((n) => ({ ...n, onOpen: () => {
        setRead(nowRead(read, [n.id]));
        if (n.href.endsWith("#build-log")) window.dispatchEvent(new Event(SEE_LOG));      // New plan may be open already
      } }))} />
  );
}
