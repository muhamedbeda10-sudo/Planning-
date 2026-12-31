"use client";

import { useEffect, useState } from "react";
import { Empty, Status } from "hadi-ui";
import { Part, PartSign, type PartDrawing } from "@/components/pages/PartSign";
import { api, ASSY, type Assy, type DemandFile, type DemandPreview } from "@/lib/api";
import { num, weekOf } from "@/lib/format";
import { cameText, fileLabel } from "@/lib/newPlan";
import { ASSY_NAME } from "@/lib/plan";
import { useApi } from "@/lib/useApi";
import { Unread } from "../bits";

const DRAWN: Record<Assy, PartDrawing> = { TN: "tank", CB: "cable", TC: "cover", CF: "core" };
/** The newest ones: the rest stand in the list of the bar. */
const MOST = 6;

/** What each of these files holds, read one after the other: a workbook takes the server about a second. */
function useHeld(files: DemandFile[]) {
  const [held, setHeld] = useState<Record<string, DemandPreview | "unread">>({});
  const ids = files.map((f) => f.id).join("\n");
  useEffect(() => {
    let on = true;
    void (async () => {
      for (const id of ids ? ids.split("\n") : []) {
        const got = await api.demandPreview(id).catch(() => "unread" as const);
        if (!on) return;
        setHeld((was) => ({ ...was, [id]: got }));
      }
    })();
    return () => { on = false; };
  }, [ids]);
  return held;
}

/** While no week is picked: the weeks on hand with what each asks for. A press picks it. */
export function Weeks({ onPick }: { onPick: (id: string) => void }) {
  const list = useApi("demand", api.demand);
  const files = [...(list.data ?? [])].sort((a, b) => b.received.localeCompare(a.received)), shown = files.slice(0, MOST);
  const held = useHeld(shown);
  if (list.error && !list.data) return <Unread what="The files" of={list} />;
  if (list.data && !files.length) return <Empty title="No week yet">Upload its Excel file above: the models, SO and TN / CB / TC / CF quantities, or the weekly plan workbook (WEEK-nn sheet).</Empty>;
  return (
    <Part sign="transformer" title="Pick the week" note={files.length > MOST ? `The ${MOST} newest of ${files.length} files; the rest stand in the list above` : "What each file asks for"}>
      <ul className="pg-week-cards">
        {shown.map((f) => {
          const p = held[f.id], read = p && p !== "unread" ? p : null, week = (read?.weekly && weekOf(read.weekly.sheet)) || fileLabel(f.name);
          return (
            <li key={f.id}>
              <button type="button" onClick={() => onPick(f.id)} title={f.name}>
                <span className="pg-week-head"><b>{week}</b><small>came {cameText(f.received)}</small></span>
                <span className="pg-week-sets"><strong>{read ? num(read.total_sets ?? 0) : p ? "—" : "…"}</strong> <small>open sets{read?.rows ? ` · ${num(read.rows.filter((r) => r.sets).length)} models` : ""}</small></span>
                {p === "unread" || (read && !read.ok) ? <Status tone="warning">{p === "unread" ? "Could not be read" : "The file has errors"}</Status> : (
                  <span className="pg-week-parts">{ASSY.map((a) => <span key={a} title={ASSY_NAME[a]}><PartSign of={DRAWN[a]} size={34} /><b>{read ? num(read.totals?.[a] ?? 0) : "…"}</b><small>{a}</small></span>)}</span>
                )}
              </button>
            </li>
          );
        })}
      </ul>
    </Part>
  );
}
