"use client";

import { useCallback } from "react";
import { OctagonAlert } from "lucide-react";
import { useToast as useMessage } from "hadi-ui";

const STAYS = 12000;
/** The last failure told. One message stands at a time, so one is enough for the whole application. */
let failed: { text: string; until: number } | null = null;

/** Short notes (a build started, a file could not be read): the library's one message, at the foot of the page, and at the top
 *  while a window is open, clear of its buttons. A failure stays longer, and a note that comes meanwhile stands under it and does
 *  not take its place, unless the note `settles` it: what failed went through. A failure that was closed is not shown again. */
export function useToast() {
  const show = useMessage();
  return useCallback((text: string, kind: boolean | "settles" = false) => {
    const bad = kind === true;
    if (kind === "settles") failed = null;
    const now = Date.now();
    const kept = failed && failed.until > now && failed.text !== text && document.querySelector(".hd-toasts .note-bad") ? failed : null;
    if (bad) failed = { text, until: now + STAYS };
    show(
      <span className="note-lines" role={bad ? "alert" : undefined}>
        {kept && <span className="note-bad"><OctagonAlert size={16} aria-hidden />{kept.text}</span>}
        <span className={bad ? "note-bad" : undefined}>{bad && <OctagonAlert size={16} aria-hidden />}{text}</span>
      </span>,
      { time: bad || kept ? STAYS : 5000 },
    );
  }, [show]);
}
