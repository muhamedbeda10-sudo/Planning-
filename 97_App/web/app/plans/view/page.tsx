"use client";

import { Suspense } from "react";
import { useSearchParams } from "next/navigation";
import { Empty, Loading, PageHead } from "hadi-ui";
import { Page } from "hadi-ui/templates";
import { Moved } from "@/components/frame/Moved";
import { LinkButton } from "@/components/pages/bits";
import { PlanView } from "@/components/pages/plan/PlanView";

function Inner() {
  const sp = useSearchParams();
  const path = sp.get("path");
  if (!path) return <Moved><Page><PageHead title="Plan" /><Empty title="No plan selected" action={<LinkButton main href="/">Plans</LinkButton>}>Pick a plan from the list of plans.</Empty></Page></Moved>;
  // another plan, or another view of the same one asked for by a link, opens anew
  return <PlanView key={path} path={path} initialTab={sp.get("tab") ?? undefined} initialDay={sp.get("day") ?? undefined} />;
}

export default function PlanViewPage() {
  return <Suspense fallback={<Moved><Page><PageHead title="Plan" /><Loading rows={12} label="Reading the plan" /></Page></Moved>}><Inner /></Suspense>;
}
