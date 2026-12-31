"use client";

import { useEffect } from "react";
import { useRouter } from "next/navigation";
import { PageHead } from "hadi-ui";
import { Page } from "hadi-ui/templates";
import { LinkButton } from "@/components/pages/bits";

/** An address of before (Free nesting, Nesting lab): it leads to Nest. */
export function OldAddress() {
  const router = useRouter();
  useEffect(() => { router.replace("/nest/"); }, [router]);
  return (
    <Page>
      <PageHead title="Nest" />
      <p>This page is now <LinkButton href="/nest/">Nest</LinkButton></p>
    </Page>
  );
}
