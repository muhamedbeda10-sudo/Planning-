"use client";

import { useRouter } from "next/navigation";
import { useCallback, useState } from "react";
import { StepBar } from "hadi-ui";
import { useToast } from "@/components/Toast";
import { api } from "@/lib/api";
import { planHref } from "@/lib/format";
import { mayLeave } from "@/lib/leave";
import { cutsDue } from "@/lib/nextPlan";
import { readNext } from "./next";

// The weekly round, at the foot of the page: the demand, then the plan that waits for a yes (or the newest one), its release
// check and its yes, the nesting of the newest, then the actual cuts of the plan being cut. It leads from page to page and does nothing by itself.

const STEPS = ["Demand", "Check", "Accept", "Nest", "Actual cuts"];
const TAB = ["", "&tab=check", "", "&tab=nesting", "&tab=actuals"];

/** Where a step is now: looked up when it is pressed, a plan may have been built since the round began. */
async function placeOf(at: number): Promise<string | null> {
  if (at === 0) return "/new/";
  const [{ newest, next }, backlog] = await Promise.all([readNext(), at === 4 ? api.backlog() : null]);
  const cut = backlog?.pending?.find((w) => w.excel);
  if (cut) return cutsDue(cut).href;
  const plan = at < 3 ? (next ?? newest) : newest;
  return plan ? planHref(plan.path, TAB[at]) : null;
}

export function useRound() {
  const router = useRouter(), toast = useToast();
  const [at, setAt] = useState<number | null>(null);
  const go = useCallback((n: number) => {
    if (n >= STEPS.length) { setAt(null); return; }
    placeOf(n).then(async (href) => {
      if (!href) { toast("There is no plan yet: build one from the demand first", true); return; }
      if (!(await mayLeave())) return;
      setAt(n); router.push(href);
    }, (e: Error) => toast(`The next step could not be opened: ${e.message}`, true));
  }, [router, toast]);
  const start = useCallback(() => go(0), [go]);
  return { start, bar: at === null ? null : <StepBar label="Weekly round" steps={STEPS} at={at} onStep={go} onStop={() => setAt(null)} /> };
}
