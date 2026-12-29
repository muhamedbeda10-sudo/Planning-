"use client";

import { useCallback, useRef } from "react";
import { OctagonAlert } from "lucide-react";
import { useToast as useMessage } from "hadi-ui";

/** Short notes (a build started, a file could not be read): the library's one message, at the foot of the page, and at the top
 *  while a window is open, clear of its buttons. A failure stays longer, and a note that comes meanwhile stands under it and does
 *  not take its place. */
export function useToast() {
  const show = useMessage();
  const failed = useRef<{ text: string; until: number } | null>(null);
  return useCallback((text: string, bad = false) => {
    const now = Date.now(), before = failed.current;
    const kept = before && before.until > now && before.text !== text ? before : null;
    if (bad) failed.current = { text, until: now + 12000 };
    show(
      <span className="note-lines" role={bad ? "alert" : undefined}>
        {kept && <span className="note-bad"><OctagonAlert size={16} aria-hidden />{kept.text}</span>}
        <span className={bad ? "note-bad" : undefined}>{bad && <OctagonAlert size={16} aria-hidden />}{text}</span>
      </span>,
      { time: bad || kept ? 12000 : 5000 },
    );
  }, [show]);
}
