"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { api, type HandDo, type HandFigures, type HandNow, type HandOpen } from "@/lib/api";
import type { Point } from "@/lib/handGeo";
import { usePoll } from "@/lib/useApi";

/** One block being changed. The draft is the server's: a change is a call, and the ones that wait stand on the screen already (`moves`). A person on
 *  another page and Claude work on the same draft, so it is asked every few seconds who changed it. */
export function useHand(nest: string, block: string, say: (text: string, bad?: boolean) => void) {
  const [open, setOpen] = useState<HandOpen | null>(null);
  const [now, setNow] = useState<HandNow | null>(null);
  const [before, setBefore] = useState<HandFigures>();
  const [error, setError] = useState<string | null>(null);
  const [ahead, setAhead] = useState<{ key: number; moves: Map<number, Point> }[]>([]);
  const [busy, setBusy] = useState(0);
  const chain = useRef<Promise<unknown>>(Promise.resolve()), at = useRef({ rev: 0, version: 0, key: 0, busy: 0, live: true }), told = useRef(say);
  useEffect(() => { told.current = say; });

  const load = useCallback(async () => {
    try {
      const o = await api.handOpen(nest, block), n = await api.handDo({ nest, block, only: [], before: true });
      if (!at.current.live) return;
      at.current.rev = n.rev; at.current.version = n.version;
      setOpen(o); setNow(n); setBefore(n.figures.before ?? undefined); setError(null);
    } catch (e) { if (at.current.live) setError((e as Error).message); }
  }, [nest, block]);
  useEffect(() => { const a = at.current; a.live = true; void Promise.resolve().then(load); return () => { a.live = false; }; }, [load]);

  /** `whole`: all its ops or none. One call after the other, in the order they were made. -> the draft after it, null when it was refused */
  const act = useCallback((b: HandDo, moves?: Map<number, Point>): Promise<HandNow | null> => {
    const a = at.current, key = ++a.key;
    a.busy++; setBusy(a.busy);
    if (moves) setAhead((l) => [...l, { key, moves }]);
    const mine = chain.current.then(async () => {
      try {
        const n = await api.handDo({ nest, block, rev: a.rev, version: a.version, only: [], ...b });
        a.rev = n.rev;
        if (a.live) setNow(n);
        const last = n.said.at(-1);
        if (last) told.current(last.said, !last.ok);
        else if (b.go && b.go !== "drop") told.current({ undo: "one change back", redo: "forward again", version: b.to ? `version ${b.to} is on the sheet` : "the nest as it was made is on the sheet" }[b.go]);
        return n.ok ? n : null;
      } catch (e) {
        const behind = (e as { status?: number }).status === 409;
        if (behind) await load();
        told.current(behind ? "This nest was changed on another page or by Claude meanwhile. It is shown as it stands now: do that once more" : (e as Error).message, true);
        return null;
      } finally {
        a.busy--;
        if (a.live) { setBusy(a.busy); setAhead((l) => l.filter((x) => x.key !== key)); }
      }
    });
    chain.current = mine;
    return mine;
  }, [nest, block, load]);

  const look = useCallback(async () => {
    const a = at.current;
    if (a.busy || document.hidden) return;
    try {
      const s = await api.handState(nest), d = s.drafts[block];
      if (a.busy || !a.live || ((d?.rev ?? 0) === a.rev && (s.saved[block]?.version ?? 0) === a.version)) return;
      await load();
      told.current(d ? `${d.by} changed this nest just now: it is shown as it stands` : "This nest was saved or put back on another page: it is shown as it stands");
    } catch { /* the next call says it */ }
  }, [nest, block, load]);
  usePoll(() => void look(), 5000, !!now, false);

  return { open, now, before, error, busy: busy > 0, moves: ahead.map((x) => x.moves), act, load, rev: () => at.current.rev, settled: () => chain.current };
}
