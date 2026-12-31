"use client";

import { useState } from "react";
import { Button, Checkbox, Dialog, Field, Notice, TextInput } from "hadi-ui";
import { api, type HandFigures, type HandNow, type HandOpen } from "@/lib/api";
import { num, pct } from "@/lib/format";

/** Saving: the figures against the nest as it was made, and what the server asks before it keeps a dearer one. */
export function Save({ open, now, before, rev, onClose, onSaved }: { open: HandOpen; now: HandNow; before?: HandFigures; rev: number; onClose: () => void; onSaved: (version: number) => void }) {
  const [note, setNote] = useState(""), [keep, setKeep] = useState(false), [busy, setBusy] = useState(false), [asks, setAsks] = useState<{ code: string; text: string }[]>([]), [bad, setBad] = useState<string[]>([]), f = now.figures;
  const go = async () => {
    setBusy(true); setBad([]);
    try {
      const r = await api.handSave({ nest: open.nest, block: open.block.tab, rev, yes: asks.map((a) => a.code), keep, note: note.trim() });
      if (r.saved) { onSaved(r.version); return; }
      if (r.asks) setAsks((l) => [...l, ...r.asks!]); else setBad(r.faults!.map((x) => (x.sheet === null ? x.text : `Program ${x.sheet + 1}: ${x.text}`)));
    } catch (e) { setBad([(e as Error).message]); } finally { setBusy(false); }
  };
  const row = (name: string, a: string, b: string) => <tr><th scope="row">{name}</th><td>{a}</td><td><b>{b}</b></td></tr>;
  return (
    <Dialog open onClose={onClose} dirty={!!note} title="Save this nest?" actions={<><Button onClick={onClose}>Go on changing</Button><Button variant="main" busy={busy} onClick={() => void go()}>{asks.length ? "Save it all the same" : "Save"}</Button></>}>
      <div className="hd-stack">
        <p>{open.plan ? "It is kept beside the planner's own nest. The plan's drawings and DXF files change when its nesting is made again." : "The drawings and the DXF files of this block are made again from it. The nest as it was made stays, and you can go back to it."}</p>
        {before && f.sheets !== undefined && (
          <table className="pg-cmp"><thead><tr><th /><th scope="col">As it was made</th><th scope="col">Now</th></tr></thead><tbody>
            {row("Sheets", num(before.sheets), num(f.sheets))}{row("Programs", num(before.programs), num(f.programs!))}{row("Plate used", pct(before.use_pct), pct(f.use_pct!))}{row("Cut", `${num(before.cut_m, 1)} m`, `${num(f.cut_m!, 1)} m`)}
          </tbody></table>
        )}
        {asks.map((a) => <Notice key={a.code} tone="warning"><b>{a.text}.</b></Notice>)}
        {bad.length > 0 && <Notice tone="danger"><b>Not saved.</b><ul className="pg-list">{bad.slice(0, 6).map((t) => <li key={t}>{t}</li>)}</ul></Notice>}
        <Field label="Note" optional><TextInput value={note} maxLength={200} onChange={(e) => setNote(e.target.value)} /></Field>
        {!open.trial && <Checkbox label="Offer it to later nestings too" hint="Where the same parts come again on the same sheet, it is tried beside the planner's own ways and taken when it is better." checked={keep} onChange={(e) => setKeep(e.target.checked)} />}
      </div>
    </Dialog>
  );
}
