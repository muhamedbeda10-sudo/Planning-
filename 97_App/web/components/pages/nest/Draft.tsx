"use client";

import { Notice } from "hadi-ui";
import { LinkButton } from "@/components/pages/bits";
import type { FreeDraft } from "@/lib/api";
import { num } from "@/lib/format";

const many = (n: number, one: string) => `${num(n)} ${one}${n === 1 ? "" : "s"}`;
/** A drawing that nobody confirmed, laid as a trial (R23): what was taken for it, what is not in it, and that it gives no files. */
export function DraftNotice({ model, d }: { model: string; d: FreeDraft }) {
  return (
    <Notice tone="warning" action={<LinkButton href={`/projects/?model=${model}&version=${d.version}`}>Open the project</LinkButton>}>
      <b>{model}, version {d.version}, is not confirmed.</b> A trial of it shows its sheets and gives no DXF files.
      {d.guessed.length > 0 && <> Count open, taken for 1: {d.guessed.join(", ")}.</>}
      {d.no_assembly.length > 0 && <> No assembly yet, taken for the tank: {d.no_assembly.join(", ")}.</>}
      {d.left.length > 0 && <> Not laid, still to be answered: {many(d.left.length, "outline")} ({d.left.map((x) => `${num(x.length)}×${num(x.width)}`).join(", ")}).</>}
      {d.missing.length > 0 && <> Nothing in the drawing belongs to {d.missing.join(", ")}.</>}
      {d.questions > 0 && <> {many(d.questions, "question")} open on its page.</>}
    </Notice>
  );
}
