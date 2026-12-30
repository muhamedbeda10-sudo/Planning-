"use client";

import { Empty, PageHead } from "hadi-ui";
import { Page } from "hadi-ui/templates";
import { LinkButton } from "@/components/pages/bits";

export default function NotFound() {
  return (
    <Page>
      <PageHead title="Page not found" />
      <Empty title="Page not found" action={<LinkButton main href="/">Plans</LinkButton>}>The link may be old or mistyped.</Empty>
    </Page>
  );
}
