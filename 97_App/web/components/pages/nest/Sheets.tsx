"use client";

import { useState } from "react";
import { Combobox, Field, Fold } from "hadi-ui";
import type { FreeLine } from "@/lib/api";
import { onSheet, sheetGroups, SHEETS, sheetValue, stockName, type SheetGroup } from "@/lib/freeNest";

/** The sheet of each thickness and material in the list: the plan's own, or another one for all its parts. */
export function Sheets({ lines, onChange }: { lines: FreeLine[]; onChange: (l: FreeLine[]) => void }) {
  const groups = sheetGroups(lines), other = groups.filter((g) => g.sheet && !(g.plan.length === 1 && g.plan[0] === g.sheet));
  const said = other.length ? `Sheets: ${other.map((g) => `${stockName(g.key)} on ${g.sheet}`).join(", ")}${other.length < groups.length ? "; the rest as in the plan" : ""}` : "Sheets: as in the plan";
  return (
    <Fold title={said}><div className="pg-nest-sheets" role="group" aria-label="Sheets to nest on">
      {groups.map((g) => <SheetPick key={g.key} g={g} onPick={(s) => onChange(onSheet(lines, g.key, s))} />)}
    </div></Fold>
  );
}

const OTHER = "other";
function SheetPick({ g, onPick }: { g: SheetGroup; onPick: (sheet: string | null) => void }) {
  const [typing, setTyping] = useState(false), [text, setText] = useState("");
  const name = `Sheet of ${stockName(g.key)}`, short = stockName(g.key), own = `${g.plan.join(", ")} (plan)`, size = sheetValue(text);
  const done = () => { if (size) { onPick(size); setTyping(false); } };
  if (typing) return (
    <Field label={short} error={text && !size ? "Such as 1250x2500" : undefined}>
      <input className="hd-input" dir="ltr" autoFocus value={text} placeholder="1250x2500" onChange={(e) => setText(e.target.value)}
        onBlur={() => (size ? done() : setTyping(false))} onKeyDown={(e) => { if (e.key === "Enter") done(); if (e.key === "Escape") setTyping(false); }} />
    </Field>
  );
  return (
    <div><Field label={short}>
      <Combobox label={name} value={g.sheet} all={own} placeholder={g.plan.join(", ")} onChange={(v) => (v === OTHER ? (setText(""), setTyping(true)) : onPick(v))}
        options={[...[...new Set([...SHEETS, ...(g.sheet ? [g.sheet] : [])])].map((s) => ({ value: s, label: s })), { value: OTHER, label: "Another size" }]} />
    </Field></div>
  );
}
