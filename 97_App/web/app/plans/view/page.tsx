"use client";

import { Suspense } from "react";
import { useSearchParams } from "next/navigation";
import { Empty, Loading, PageHead } from "hadi-ui";
import { Page } from "hadi-ui/templates";
import { LinkButton } from "@/components/pages/bits";
import { PlanView } from "@/components/pages/plan/PlanView";

function Inner() {
  const sp = useSearchParams();
  const path = sp.get("path");
  if (!path) return <Page><PageHead title="Plan" /><Empty title="No plan selected" action={<LinkButton main href="/">Plans</LinkButton>}>Pick a plan from the list of plans.</Empty></Page>;
  // another plan opens anew
  return <PlanView key={path} path={path} at={sp.get("tab") ?? undefined} day={sp.get("day") ?? undefined} files={!!sp.get("files")} />;
}

export default function PlanViewPage() {
  return <Suspense fallback={<Page><PageHead title="Plan" /><Loading rows={12} label="Reading the plan" /></Page>}><Inner /></Suspense>;
}
