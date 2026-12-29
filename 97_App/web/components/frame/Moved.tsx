"use client";

import Link from "next/link";
import type { ReactNode } from "react";
import { HadiProvider } from "hadi-ui";
import { useDark } from "@/lib/theme";

/** A page, or a part of one, that has moved over to the library (hadi-ui): inside `.hd-scope` its styles hold for plain
 *  elements too. Nothing of the kit of before (`Old`) stands in it, and it stands in no `Old`: the two are beside each other.
 *  It goes when the last page has moved over (docs/design.md). */
export function Moved({ children }: { children: ReactNode }) {
  const dark = useDark();
  return (
    <div className="hd-scope">
      <HadiProvider locale="en-GB" density="compact" theme={dark ? "dark" : "light"} link={Link}>{children}</HadiProvider>
    </div>
  );
}
