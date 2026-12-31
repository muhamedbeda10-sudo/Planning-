"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import type { ComponentProps } from "react";
import { BASE } from "@/lib/api";
import { mayLeave, somethingTyped } from "@/lib/leave";

/** Whether a link leads to where the page stands already: the same page, plan and view. */
function here(href: string) {
  const to = new URL(href, window.location.href), at = new URL(window.location.href), end = (p: string) => p.replace(/\/+$/, "");
  // the first page's address ends nothing: every address would end with it, and a way home would never be asked about
  const page = end(to.pathname), same = page ? end(at.pathname).endsWith(page) : end(at.pathname) === BASE;
  return same && ["path", "tab"].every((k) => to.searchParams.get(k) === at.searchParams.get(k));
}

/** The planner's link: like Next's, but what was typed and is not saved is asked about first. */
export function AskLink(props: Omit<ComponentProps<typeof Link>, "href"> & { href: string }) {
  const router = useRouter();
  return <Link {...props} onNavigate={(e) => {
    if (!somethingTyped() || here(props.href)) return;
    e.preventDefault();
    void mayLeave().then((yes) => { if (yes) router.push(props.href); });
  }} />;
}
