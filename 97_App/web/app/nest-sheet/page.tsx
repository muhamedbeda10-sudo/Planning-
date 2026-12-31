"use client";

import { Suspense } from "react";
import { useSearchParams } from "next/navigation";
import { Empty, Loading, PageHead } from "hadi-ui";
import { Page } from "hadi-ui/templates";
import { LinkButton } from "@/components/pages/bits";
import { HandNest } from "@/components/pages/hand/HandNest";

function Inner() {
  const sp = useSearchParams(), nest = sp.get("nest"), block = sp.get("block"), layout = Number(sp.get("layout")) || 0, program = Number(sp.get("program")) || undefined;
  if (!nest || !block) return <Page><PageHead title="Change a nest" /><Empty title="No nest selected" action={<LinkButton main href="/nest/">Nest</LinkButton>}>Open a block of a free nesting or of a plan&apos;s nesting, and press Change by hand, there or on one of its drawings.</Empty></Page>;
  return <HandNest key={`${nest}|${block}|${layout}|${program}`} nest={nest} block={block} drawn={layout ? { layout, program } : undefined} />;
}

export default function NestSheetPage() {
  return <Suspense fallback={<Page><PageHead title="Change a nest" /><Loading rows={12} label="Reading the nest" /></Page>}><Inner /></Suspense>;
}
