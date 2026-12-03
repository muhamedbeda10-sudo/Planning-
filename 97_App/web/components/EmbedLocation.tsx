"use client";

import { useEffect } from "react";
import { usePathname, useSearchParams } from "next/navigation";
import { isEmbedded, parentOrigin } from "@/lib/embed";

// PC #94 (03-12): Production-Control shows the planner in an iframe at /planner and keeps its own address bar in step:
// on every route change (back / forward too) the page tells its parent where it is. Only to the parent's own origin, so
// the address never goes to a page that did not frame us. The layout wraps it in <Suspense> (useSearchParams, static export).

export function EmbedLocation() {
  const path = usePathname(), query = useSearchParams().toString();   // a query change (?path=...) is a route change too
  useEffect(() => {
    if (!isEmbedded()) return;                                                // lib/embed.ts decided we are framed
    window.parent.postMessage({ type: "planning:location", href: window.location.href }, parentOrigin());
  }, [path, query]);                                                          // back / forward change these too
  return null;
}
