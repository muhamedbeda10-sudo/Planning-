"use client";

import { Suspense } from "react";
import { useSearchParams } from "next/navigation";
import { Empty, Loading, PageHead } from "hadi-ui";
import { Page } from "hadi-ui/templates";
import { LinkButton } from "@/components/pages/bits";
import { ChangePlan } from "@/components/pages/change/ChangePlan";

// Change a plan (?path=): a laser is down, or an order is urgent. Reached from the plan and from Today.

function Change() {
  const path = useSearchParams().get("path");
  return path ? <ChangePlan key={path} path={path} /> : <Page><PageHead title="Change the plan" /><Empty title="No plan was picked" action={<LinkButton main href="/">Plans</LinkButton>}>Open the plan, then press Change the plan.</Empty></Page>;
}

export default function ChangePage() {
  return <Suspense fallback={<Page><Loading rows={8} label="Reading the plan" /></Page>}><Change /></Suspense>;
}
