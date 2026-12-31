"use client";

import type { ReactNode } from "react";
import { Sign } from "hadi-ui";

/** The pages that tell their story (Stories.tsx holds one for each). */
export const STORIES = ["/", "/projects", "/new", "/plans/view", "/free-nest", "/nesting-lab"] as const;
/** The planner's pages, in the order and the two groups people know. `also`: routes under another path that light the entry too
 *  (a plan, opened from Plans). Each has the sign of its own thing, the same wherever the page is named. */
export interface PageEntry { href: string; label: string; short?: string; sign: ReactNode; hint: string; also?: string; group: "Planning" | "System" }
export const PAGES: PageEntry[] = [
  { href: "/", label: "Plans", sign: <Sign name="calendar" />, hint: "What wants a decision, and every plan", also: "/plans", group: "Planning" },
  { href: "/today/", label: "Today", sign: <Sign name="machine" />, hint: "The sheets in stock, and what each laser cuts next", group: "Planning" },
  { href: "/projects/", label: "Projects", sign: <Sign name="plate" />, hint: "A model's combined drawing, uploaded once and kept", group: "Planning" },
  { href: "/new/", label: "New plan", sign: <Sign name="months" />, hint: "Build a plan from the week's plan", group: "Planning" },
  { href: "/free-nest/", label: "Free nesting", short: "Free nest", sign: <Sign name="sheet" />, hint: "Nest any parts and quantities, get the DXF files, no plan", group: "Planning" },
  { href: "/nesting-lab/", label: "Nesting lab", short: "Lab", sign: <Sign name="gauge" />, hint: "Try sheet layouts for a model and compare them", group: "Planning" },
  { href: "/settings/", label: "Settings", sign: <Sign name="dial" />, hint: "Version, paths and appearance", group: "System" },
];

export const norm = (p: string) => p.replace(/\/+$/, "") || "/";
const under = (path: string, href: string) => (norm(href) === "/" ? path === "/" : path === norm(href) || path.startsWith(`${norm(href)}/`));
export const isOn = (path: string, page: Pick<PageEntry, "href" | "also">) => under(norm(path), page.href) || (!!page.also && under(norm(path), page.also));
