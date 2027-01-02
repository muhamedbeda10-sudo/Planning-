"use client";

import { Download } from "lucide-react";
import { Button, DataTable, EditCell, Select, Status, useConfirm, type Column } from "hadi-ui";
import { projects } from "@/lib/api";
import { stamp } from "@/lib/format";
import {
  ASSEMBLIES, asideName, countFrom, differed, leftOut, MACHINES, MATERIALS, n1, oneOf, partKey, partLine, partName, settled, sizeText, stockText, waits,
  type Aside, type Answer, type Machine, type Part, type Value, type View,
} from "@/lib/projects";
import { LinkButton, useTable } from "../bits";

// The lists under a project's drawing and its questions: what is settled (the whole table, corrected in its cells until the
// list is confirmed), what differs from today's data, what the drawing left out, and the versions of the drawing.

/** `send` throws with the server's words (a cell shows them), `say` tells them itself. */
interface Props { view: View; busy: boolean; send: (answers: Answer[]) => Promise<void>; say: (answers: Answer[]) => void }
const editable = (v: View) => !v.confirmed;
const count = (v: string | number | null) => (Number.isInteger(Number(v)) && Number(v) >= 1 && Number(v) <= 1000 ? null : "A whole number from 1 to 1000");
const named = (v: string | number | null) => (String(v ?? "").trim().length <= 60 ? null : "Up to 60 letters");
const thick = (v: string | number | null) => (Number(v) >= 0.3 && Number(v) <= 60 ? null : "A number from 0.3 to 60 mm");

export function Settled({ view, busy, send, say, lit, onShow }: Props & { lit: string[]; onShow: (key: string) => void }) {
  const table = useTable();
  const parts = settled(view), edit = editable(view);
  const change = (p: Part, value: Value) => send(oneOf(partKey(p), value));
  const thickness = (p: Part) => <>{n1(p.thickness ?? 0)} mm{p.led && <span className="hd-muted"> by its neighbours</span>}</>;
  const assembly = (p: Part) => ASSEMBLIES.find((a) => a.value === p.group)?.label ?? "—";
  const machine = (p: Part) => MACHINES.find((m) => m.value === p.machine)!.label;
  const columns: Column<Part>[] = [
    { id: "part", header: "Part", pinned: true, width: 176, value: partName, 
      cell: (p) => { const name = <b className="pg-wrap" data-lit={(lit.length === 1 && lit[0] === p.key) || undefined}>{partName(p)}</b>; return edit ? <EditCell label={`Name, ${partName(p)}`} value={p.name} check={named} disabled={busy} onSave={(v) => change(p, { name: String(v ?? "").trim() })}>{name}</EditCell> : name; } },
    { id: "stock", header: "Thickness", width: 120, value: (p) => p.thickness,
      cell: (p) => (edit ? <EditCell label={`Thickness, ${partName(p)}`} kind="number" value={p.thickness} check={thick} disabled={busy} onSave={(v) => change(p, { thickness: Number(v), material: p.material })}>{thickness(p)}</EditCell> : thickness(p)) },
    { id: "material", header: "Material", width: 92, value: (p) => p.material,
      cell: (p) => (edit ? <EditCell label={`Material, ${partName(p)}`} value={p.material} options={MATERIALS.map((m) => ({ value: m, label: m }))} disabled={busy} onSave={(v) => change(p, { thickness: p.thickness, material: v })} /> : p.material) },
    { id: "size", header: "Size", width: 130, value: (p) => p.length, cell: (p) => sizeText(p.length, p.width) },
    { id: "pieces", header: "Pieces a unit", kind: "number", width: 100, value: (p) => p.pieces,
      cell: (p) => (edit ? <EditCell label={`Pieces a unit, ${partName(p)}`} kind="number" value={p.pieces} check={count} disabled={busy} onSave={(v) => change(p, { pieces: Number(v) })} /> : p.pieces) },
    { id: "assembly", header: "Assembly", width: 136, value: assembly,
      cell: (p) => (edit ? <EditCell label={`Assembly, ${partName(p)}`} value={p.group} options={ASSEMBLIES} disabled={busy} onSave={(v) => change(p, { group: v })}>{assembly(p)}</EditCell> : assembly(p)) },
    { id: "machine", header: "Machine", width: 120, value: machine,
      cell: (p) => (edit ? <Select aria-label={`Machine, ${partName(p)}`} value={p.machine} disabled={busy} onClick={(e) => e.stopPropagation()} onChange={(e) => say(oneOf(partKey(p), { machine: e.target.value as Machine }))} options={MACHINES} /> : machine(p)) },
    { id: "from", header: "Count from", width: 130, value: countFrom },
    ...(edit ? [{ id: "out", header: "Leave out", width: 116, sortable: false, filterable: false, value: () => "",
      cell: (p: Part) => <Button variant="quiet" disabled={busy} aria-label={`Not a part: ${partLine(p)}`} onClick={(e) => { e.stopPropagation(); say(oneOf(partKey(p), { out: true })); }}>Not a part</Button> } satisfies Column<Part>] : []),
  ];
  return <DataTable name="project-parts" {...table} label="Settled parts" noun={{ one: "part", other: "parts" }} rows={parts} columns={columns} rowKey={(p) => p.key}
    phone="cards" pageSize={50} full onOpen={(p) => onShow(p.key)} openKey={lit.length === 1 ? lit[0] : null} />;
}

export const hasDifferences = (v: View) => differed(v).length > 0;
export function Differences({ view }: { view: View }) {
  return (
    <ul className="pg-rows">
      {differed(view).map((p) => <li key={p.key}><span>{partName(p)}: {stockText(p.thickness, p.material)}; today&apos;s data has {stockText(...p.data!)}</span></li>)}
    </ul>
  );
}

const back = (a: Aside): Value => (a.kind === "gap" ? { close: true } : { back: true });
export function LeftOut({ view, busy, say, onShow }: Props & { onShow: (id: string) => void }) {
  const edit = editable(view);
  return (
    <ul className="pg-rows">
      {leftOut(view).map((a) => (
        <li key={a.id}>
          <span>{asideName(a)}{a.taken ? ": taken back" : ""}</span>
          <span className="pg-q-answers">
            <Button variant="quiet" onClick={() => onShow(a.id)} aria-label={`Show in the drawing: ${asideName(a)}`}>Show</Button>
            {edit && (a.taken
              ? <Button disabled={busy} onClick={() => say(oneOf({ key: a.id, seen: a.seen }, { out: true }))}>Leave it out again</Button>
              : a.can && <Button disabled={busy} onClick={() => say(oneOf({ key: a.id, seen: a.seen }, back(a)))}>Take it back</Button>)}
          </span>
        </li>
      ))}
      {view.out.map((p) => (
        <li key={p.key}>
          <span>{partLine(p)}: marked as not a part</span>
          <span className="pg-q-answers">
            <Button variant="quiet" onClick={() => onShow(p.key)} aria-label={`Show in the drawing: ${partLine(p)}`}>Show</Button>
            {edit && <Button disabled={busy} onClick={() => say(oneOf(partKey(p), { out: false }))}>Take it back</Button>}
          </span>
        </li>
      ))}
    </ul>
  );
}

export function Versions({ view, busy, onOpen, onUse }: { view: View; busy: boolean; onOpen: (version: number) => void; onUse: (version: number) => void }) {
  const [ask, dialog] = useConfirm();
  const use = async (version: number) => {
    const yes = await ask(version
      ? { title: `Use version ${version}?`, body: `Version ${version} becomes the one picked for ${view.model}.`, confirm: `Use version ${version}` }
      : { title: "Use today's data again?", body: `No drawing is picked for ${view.model} any more. Nothing is deleted.`, confirm: "Use today's data" });
    if (yes) onUse(version);
  };
  return (
    <>
      <ul className="pg-rows">
        {view.versions.map((v) => (
          <li key={v.version}>
            <span className="pg-facts">
              <b>Version {v.version}</b>
              <span>{v.file} · {stamp(v.at)}</span>
              <Status tone={waits(v).tone}>{waits(v).text}</Status>
              {view.use === v.version && <Status tone="info">{"New plans read it"}</Status>}
              {v.version === view.version && <span className="hd-muted">shown now</span>}
            </span>
            <span className="pg-q-answers">
              {v.version !== view.version && <Button onClick={() => onOpen(v.version)}>Open</Button>}
              <LinkButton quiet download icon={<Download />} href={projects.file(view.model, v.version)}>Download the drawing</LinkButton>
              {v.confirmed && view.use !== v.version && <Button disabled={busy} onClick={() => use(v.version)}>Use this version</Button>}
            </span>
          </li>
        ))}
      </ul>
      {!!view.use && <p className="pg-next"><Button disabled={busy} onClick={() => use(0)}>Use today&apos;s data again</Button></p>}
      {dialog}
    </>
  );
}
