"use client";

import { useEffect, useRef, useState } from "react";
import { Button, Notice, Section, Status, TextInput, useConfirm, type Column } from "hadi-ui";
import { ApiError, projects } from "@/lib/api";
import { askBeforeLeaving } from "@/lib/leave";
import { batchModel, batchSaid, many, MODEL, type BatchFile } from "@/lib/projects";
import { Table } from "../bits";

// Several drawings at once: they are sent and read one after the other, as the server reads one at a time. A drawing whose title
// names its model is kept by itself; the others wait here for a person to name it. Nothing is confirmed by an upload.

const why = (e: unknown) => (e instanceof Error ? e.message : String(e));
const pause = (ms: number) => new Promise((go) => setTimeout(go, ms));
const TONE = { waits: "neutral", reading: "info", name: "warning", kept: "success", refused: "danger", stopped: "warning" } as const;

export function useBatch(onKept: () => void) {
  const [files, setFiles] = useState<BatchFile[]>([]);
  const [typed, setTyped] = useState<Record<number, string>>({});
  const [busy, setBusy] = useState(false);
  const [stopping, setStopping] = useState(false);
  const all = useRef<BatchFile[]>([]), stop = useRef(false), alive = useRef(true), saving = useRef(new Set<number>());
  useEffect(() => { alive.current = true; return () => { alive.current = false; stop.current = true; }; }, []);
  const [confirm, asks] = useConfirm();
  const sure = useRef(() => Promise.resolve(true));
  useEffect(() => { sure.current = () => confirm({ title: "Leave this upload?", body: "The drawings that are not read yet, and those that wait for a model, will not be kept. Those that are kept stay.", confirm: "Leave", cancel: "Stay", danger: true }); });
  const held = busy || files.some((f) => f.state === "name");      // what is not read yet, or waits for its model, is gone with the page
  useEffect(() => (held ? askBeforeLeaving(() => sure.current()) : undefined), [held]);
  useEffect(() => {
    if (!held) return;
    const hold = (e: BeforeUnloadEvent) => e.preventDefault();
    window.addEventListener("beforeunload", hold);
    return () => window.removeEventListener("beforeunload", hold);
  }, [held]);

  const set = (at: number, patch: Partial<BatchFile>) => { all.current = all.current.map((f) => (f.at === at ? { ...f, ...patch } : f)); if (alive.current) setFiles(all.current); };
  /** the upload becomes a version of its model; a second drawing of one model in the same upload waits for a person */
  const keep = async (at: number, id: string, model: string) => {
    const kept = await projects.keep(id, model);
    set(at, { state: "kept", model: kept.model, version: kept.version, same: kept.same, why: "" }); onKept();
  };
  const readOne = async (f: BatchFile, file: File) => {
    set(f.at, { state: "reading" });
    let id = "";
    for (;;) {
      if (stop.current) { set(f.at, { state: "stopped" }); return; }
      try { id = (await projects.upload(file)).id; break; } catch (e) {
        if (!(e instanceof ApiError && e.status === 409)) { set(f.at, { state: "refused", why: why(e) }); return; }
        await pause(2000);      // another drawing is being read: after it
      }
    }
    set(f.at, { id });
    for (let missed = 0; ;) {
      if (stop.current) { await projects.drop(id).catch(() => undefined); set(f.at, { state: "stopped" }); return; }
      await pause(700);
      let r;
      try { r = await projects.reading(id); missed = 0; } catch (e) {
        if (++missed < 20 && !(e instanceof ApiError && e.status === 404)) continue;      // not answered: asked again
        set(f.at, { state: "refused", why: why(e) }); return;
      }
      if (r.state === "reading") continue;
      if (r.state !== "read") { set(f.at, { state: "refused", why: r.why || "The drawing was not kept" }); return; }
      const next = batchModel(r.model ?? null, f.name, all.current);
      set(f.at, { parts: r.parts ?? 0 });
      if (next.ask) { setTyped((t) => ({ ...t, [f.at]: next.model })); set(f.at, { state: "name", why: next.ask }); return; }
      try { await keep(f.at, id, next.model); } catch (e) { setTyped((t) => ({ ...t, [f.at]: next.model })); set(f.at, { state: "name", why: why(e) }); }
      return;
    }
  };
  const start = (picked: File[]) => {
    if (busy) return;
    const left = all.current.filter((f) => f.state === "name"), from = Math.max(-1, ...all.current.map((f) => f.at)) + 1;      // those that still wait for a model stay
    const added = picked.map((f, i): BatchFile => ({ at: from + i, name: f.name, state: "waits", why: "" }));
    all.current = [...left, ...added]; setFiles(all.current); stop.current = false; setStopping(false); setBusy(true);
    void (async () => {
      for (const [i, f] of added.entries()) { if (stop.current) set(f.at, { state: "stopped" }); else await readOne(f, picked[i]); }
      if (alive.current) { setBusy(false); setStopping(false); }
    })();
  };
  const name = async (f: BatchFile) => {
    const model = (typed[f.at] ?? "").trim().toUpperCase();
    if (!MODEL.test(model)) { set(f.at, { why: "A model is written like 12345E11M11" }); return; }
    const { ask } = batchModel(model, f.name, all.current);      // a second drawing of one model: said once, the next press saves it
    if (ask && f.why !== ask) { set(f.at, { why: ask }); return; }
    if (saving.current.has(f.at) || !f.id) return;
    saving.current.add(f.at);
    try { await keep(f.at, f.id, model); } catch (e) { set(f.at, e instanceof ApiError && e.status === 404 ? { state: "refused", why: e.message } : { why: why(e) }); }
    saving.current.delete(f.at);
  };
  const close = () => { for (const f of all.current) if (f.state === "name" && f.id) projects.drop(f.id).catch(() => undefined); all.current = []; setFiles([]); setTyped({}); };

  const columns: Column<BatchFile>[] = [
    { id: "file", header: "Drawing", pinned: true, width: 220, value: (f) => f.name, cell: (f) => <span className="pg-wrap">{f.name}</span> },
    { id: "state", header: "State", width: 330, value: (f) => batchSaid(f), cell: (f) => <Status tone={TONE[f.state]}><span className="pg-wrap">{batchSaid(f)}</span></Status> },
    { id: "parts", header: "Parts read", kind: "number", width: 100, value: (f) => f.parts ?? null },
    { id: "model", header: "Project", width: 230, value: (f) => f.model ?? "", cell: (f) => (f.state !== "name" ? <b className="pg-nowrap">{f.model ?? "—"}</b> : (
      <form className="hd-row" onSubmit={(e) => { e.preventDefault(); void name(f); }}>
        <TextInput aria-label={`Model of ${f.name}`} value={typed[f.at] ?? ""} maxLength={11} size={12} autoComplete="off" spellCheck={false} onChange={(e) => setTyped((t) => ({ ...t, [f.at]: e.target.value }))} />
        <Button type="submit">Save</Button>
      </form>)) },
  ];
  const n = (s: BatchFile["state"]) => files.filter((f) => f.state === s).length, done = files.length - n("waits") - n("reading"), asked = n("name");
  return {
    busy, start,
    list: files.length > 0 && (
      <Section title={busy ? `Reading the drawings (${done} of ${files.length} done)` : `${many(n("kept"), "drawing")} of ${files.length} kept`}
        end={busy ? <Button busy={stopping} onClick={() => { stop.current = true; setStopping(true); }}>Stop</Button> : <Button onClick={close}>{asked ? "Close, leave the unnamed out" : "Close"}</Button>}>
        <div className="hd-stack">
        {asked > 0 && <Notice tone="warning">{many(asked, "drawing")} {asked === 1 ? "waits" : "wait"} for a model: type it and press Save.</Notice>}
        <Table label="The drawings of this upload" noun={{ one: "drawing", other: "drawings" }} rows={files} columns={columns} rowKey={(f) => String(f.at)} phone="cards" pageSize={25} keep={["file", "state", "parts", "model"]} />
        </div>
        {asks}
      </Section>
    ),
  };
}
