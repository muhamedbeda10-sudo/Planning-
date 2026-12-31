"use client";

import { useRouter } from "next/navigation";
import { useCallback, useState } from "react";
import { StepBar } from "hadi-ui";
import { useToast } from "@/components/Toast";
import { api, projects } from "@/lib/api";
import { mayLeave } from "@/lib/leave";
import { placeOf, STEPS } from "@/lib/round";
import { readNext } from "./next";

// The weekly round, at the foot of the page: the drawing of a project that waits, the demand, the plan that waits for a yes (or
// the newest one) with its release check and its yes, the nesting of the newest and its cutting files, then the actual cuts of
// the plan being cut. It leads from page to page and does nothing by itself.

/** Where a step is now: looked up when it is pressed, a plan may have been built since the round began. */
async function placeNow(step: string): Promise<string | null> {
  if (step === "Demand") return placeOf(step, {});
  if (step === "Drawing") return placeOf(step, { projects: (await projects.list()).projects });
  const [{ newest, next }, backlog] = await Promise.all([readNext(), step === "Actual cuts" ? api.backlog() : null]);
  return placeOf(step, { newest: newest?.path, next: next?.path, pending: backlog?.pending });
}

export function useRound() {
  const router = useRouter(), toast = useToast();
  const [at, setAt] = useState<number | null>(null);
  const go = useCallback((n: number) => {
    if (n >= STEPS.length) { setAt(null); return; }
    placeNow(STEPS[n]).then(async (href) => {
      if (!href) { toast("There is no plan yet: build one from the demand first", true); return; }
      if (!(await mayLeave())) return;
      setAt(n); router.push(href);
    }, (e: Error) => toast(`The next step could not be opened: ${e.message}`, true));
  }, [router, toast]);
  const start = useCallback(() => go(0), [go]);
  return { start, bar: at === null ? null : <StepBar label="Weekly round" steps={STEPS} at={at} onStep={go} onStop={() => setAt(null)} /> };
}
