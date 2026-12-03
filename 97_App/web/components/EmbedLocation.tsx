"use client";

import { useEffect } from "react";
import { usePathname, useSearchParams } from "next/navigation";

// PC #94 (03-12): Production-Control shows the planner in an iframe at /planner and keeps its own address bar in step:
// on every route change (back / forward too) the page tells its parent where it is. Only to the parent's own origin, so
// the address never goes to a page that did not frame us. The layout wraps it in <Suspense> (useSearchParams, static export).

const KEY = "planning-parent-origin";

/** the framing page's origin: the browser's ancestor list, else the referrer of the FIRST load in this frame (kept for the
 *  tab: a later full reload inside the frame has the planner itself as referrer), else our own origin (same-site frame) */
function parentOrigin(): string {
  const anc = (window.location as Location & { ancestorOrigins?: DOMStringList }).ancestorOrigins;
  if (anc && anc.length) return anc[0];
  const ref = document.referrer ? new URL(document.referrer).origin : window.location.origin;
  try {
    const kept = sessionStorage.getItem(KEY);
    if (kept) return kept;
    sessionStorage.setItem(KEY, ref);
  } catch { /* no storage: this load's referrer */ }
  return ref;
}

export function EmbedLocation() {
  const path = usePathname(), query = useSearchParams().toString();   // a query change (?path=...) is a route change too
  useEffect(() => {
    if (!document.documentElement.classList.contains("embedded")) return;    // lib/embed.ts decided we are framed
    window.parent.postMessage({ type: "planning:location", href: window.location.href }, parentOrigin());
  }, [path, query]);                                                          // back / forward change these too
  return null;
}
