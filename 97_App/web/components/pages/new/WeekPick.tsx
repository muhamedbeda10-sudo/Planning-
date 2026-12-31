"use client";

import { useState } from "react";
import { Check, ChevronDown } from "lucide-react";
import { Popover, SearchInput } from "hadi-ui";
import { api, type DemandFile, type DemandPreview } from "@/lib/api";
import { weekOf } from "@/lib/format";
import { cameText, fileLabel, fileName } from "@/lib/newPlan";
import { changed, useApi, type Loaded } from "@/lib/useApi";
import { Unread } from "../bits";
import { UploadButton } from "./Demand";

interface Entry { id: string; sheet: string; label: string; hint: string; on: boolean }

const came = (f: DemandFile) => `came ${cameText(f.received)}${(f.copies ?? 1) > 1 ? ` · uploaded ${f.copies} times` : ""}`;

/** The week to plan: the uploaded files by their week, and the week sheets of the one that is picked (D068: the newest sheet is
 *  the server's own choice, ""). The sheets stay in the list while a newly picked one is read. Its upload stands beside it. */
export function WeekPick({ id, sheet, preview, onPick, onSheet }: {
  id: string; sheet: string; preview: Loaded<DemandPreview>; onPick: (id: string) => void; onSheet: (s: string) => void;
}) {
  const list = useApi("demand", api.demand);
  const [find, setFind] = useState("");
  const p = preview.data, w = p?.kind === "weekly_plan" ? p.weekly : undefined;
  const sheets = w ? (w.sheets?.length ? w.sheets : [w.sheet]) : null;
  const [kept, setKept] = useState<{ id: string; sheets: string[]; sheet: string } | null>(null);
  if (w && sheets && (kept?.id !== id || kept.sheet !== w.sheet || kept.sheets.join() !== sheets.join())) setKept({ id, sheets, sheet: w.sheet });
  const shown = w && sheets ? { sheets, sheet: w.sheet } : !p && kept?.id === id ? kept : null;
  const files = [...(list.data ?? [])].sort((a, b) => b.received.localeCompare(a.received));
  const entries: Entry[] = files.flatMap((f) => (f.id === id && shown
    ? shown.sheets.map((s) => ({ id: f.id, sheet: s, label: weekOf(s) || s, hint: `${f.name} · sheet ${s} · ${came(f)}`, on: s === (sheet || shown.sheet) }))
    : [{ id: f.id, sheet: "", label: fileLabel(f.name), hint: `${f.name} · ${came(f)}`, on: f.id === id }]));
  const now = entries.find((e) => e.on)?.label ?? (id ? fileLabel(fileName(id)) : !list.data ? "Reading the files" : files.length ? "Pick a week" : "No files yet");
  const term = find.trim().toLowerCase(), found = term ? entries.filter((e) => `${e.label} ${e.hint}`.toLowerCase().includes(term)) : entries;
  const pick = (e: Entry) => {
    if (e.on) return;
    if (e.id !== id) onPick(e.id); else onSheet(e.sheet);
  };
  return (
    <>
      <div className="pg-field">
        <span className="hd-label" id="week-label">Week</span>
        <Popover label="Pick the week" trigger={
          <button type="button" className="hd-btn pg-week" aria-labelledby="week-label week-now" disabled={!files.length}><span id="week-now">{now}</span><ChevronDown aria-hidden /></button>}>
          {(close) => (
            <div className="pg-weeks">
              {entries.length > 8 && <SearchInput label="Find a file" placeholder="Week or file name" value={find} onChange={setFind} />}
              <ul>
                {found.map((e) => (
                  <li key={`${e.id} ${e.sheet}`}>
                    <button type="button" aria-pressed={e.on} onClick={() => { pick(e); setFind(""); close(); }}>
                      <span><b>{e.label}</b><small>{e.hint}</small></span>{e.on && <Check aria-hidden />}
                    </button>
                  </li>
                ))}
              </ul>
              {!found.length && <p className="hd-muted">No file by that name.</p>}
            </div>
          )}
        </Popover>
      </div>
      <UploadButton main={!id} icon={!!id} label={id ? "Upload Excel file" : "Upload a week"} onFile={async (f) => { const r = await api.uploadDemand(f); changed("demand"); onPick(r.id); }} />
      {list.error && <Unread what="The files" of={list} />}
    </>
  );
}

