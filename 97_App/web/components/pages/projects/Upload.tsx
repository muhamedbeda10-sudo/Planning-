"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { Button, Dialog, Field, Form, Notice, TextInput } from "hadi-ui";
import { ApiError, projects } from "@/lib/api";
import { many, MODEL, type Reading } from "@/lib/projects";
import { usePoll } from "@/lib/useApi";
import { UploadButton } from "../new/Demand";
import { useBatch } from "./Batch";

// "Upload drawing": the file is sent, the server reads it by itself (up to 3 minutes, asked about until it is done), then a
// window asks for its model and keeps it. Two or more files go one after the other (Batch.tsx). A reading that is under way or waits for its model survives a reload.

const KEPT = "projects-upload";      // the id of the upload that is not saved yet, in this tab
const remember = (id: string | null) => { try { if (id) sessionStorage.setItem(KEPT, id); else sessionStorage.removeItem(KEPT); } catch { /* storage blocked */ } };

type Step =
  | { at: "reading"; id: string | null; file: string }
  | { at: "keep"; id: string; reading: Reading }
  | { at: "refused"; why: string }
  | null;
export type Kept = { model: string; version: number; same: boolean };

const why = (e: unknown) => (e instanceof Error ? e.message : String(e));

/** `running`: the reading the list says is under way. Only the tab that sent a file asks for its model and can stop it. */
export function useUpload(running: Reading | null | undefined, onKept: (kept: Kept) => void, onBatch: () => void) {
  const batch = useBatch(onBatch);
  const [step, setStep] = useState<Step>(null);
  const [model, setModel] = useState("");
  const [wrong, setWrong] = useState("");
  const [saving, setSaving] = useState(false);
  const now = useRef<string | null>(null);      // the upload that is followed: an answer about another one is not heard
  const busy = useRef(false);
  const forget = () => { now.current = null; remember(null); };
  const refused = (e: string) => { forget(); setStep({ at: "refused", why: e }); };

  const check = useCallback((id: string) => {
    now.current = id;
    projects.reading(id).then((r) => {
      if (now.current !== id) return;
      if (r.state === "refused") { forget(); setStep({ at: "refused", why: r.why }); return; }
      if (r.state === "kept") { forget(); setStep(null); return; }      // saved before the reload
      remember(id);
      if (r.state === "reading") setStep({ at: "reading", id, file: r.file });
      else { setModel(r.model ?? ""); setWrong(""); setStep({ at: "keep", id, reading: r }); }
    }, (e) => {
      if (now.current === id && e instanceof ApiError && e.status === 404) { forget(); setStep({ at: "refused", why: e.message }); }      // not answered: asked again
    });
  }, []);

  // after a reload: the one this tab sent
  useEffect(() => {
    let id: string | null = null;
    try { id = sessionStorage.getItem(KEPT); } catch { /* storage blocked */ }
    if (id) check(id);
  }, [check]);
  usePoll(() => { if (now.current) check(now.current); }, 1500, step?.at === "reading" && !!step.id, false);

  const send = async (f: File) => {
    setStep({ at: "reading", id: null, file: f.name });
    try { check((await projects.upload(f)).id); } catch (e) { refused(why(e)); }
  };
  const drop = () => {
    const id = now.current;
    forget(); setStep(null);
    if (id) projects.drop(id).catch(() => undefined);      // what stays on the server is tidied away with the next upload
  };
  const save = async () => {
    if (step?.at !== "keep" || busy.current) return;
    const m = model.trim().toUpperCase();
    if (!MODEL.test(m)) { setWrong("A model is written like 12345E11M11"); return; }
    busy.current = true; setSaving(true);
    try {
      const kept = await projects.keep(step.id, m);
      forget(); setStep(null); onKept(kept);
    } catch (e) {
      if (e instanceof ApiError && e.status === 404) refused(e.message); else setWrong(why(e));
    }
    busy.current = false; setSaving(false);
  };

  const another = (label: string) => <UploadButton main label={label} accept=".dxf,.dwg" say={false} onFile={send} onFiles={batch.start} disabled={step?.at === "reading" || batch.busy} />;
  const read = step?.at === "keep" ? step.reading : null;
  const isNew = read?.known === false && model.trim().toUpperCase() === read.model;
  return {
    busy: batch.busy,
    button: another("Upload drawings"),
    status: (
      <>
        {batch.list}
        {!step && !batch.busy && running && <Notice tone="info">Another screen&apos;s drawing is being read: {running.file}. Upload yours after it.</Notice>}
        {step?.at === "reading" && (
          <Notice tone="info" action={step.id ? <Button onClick={drop}>Stop</Button> : undefined}>
            <b>Reading the drawing…</b> {step.file}. This can take up to 3 minutes.
          </Notice>
        )}
        {read && (
          <Dialog open onClose={drop} title="Keep this drawing" dirty={model.trim().toUpperCase() !== (read.model ?? "")}>
            <Form onSubmit={save} actions={<>
              <Button onClick={drop} disabled={saving}>Cancel</Button>
              <Button variant="main" type="submit" busy={saving} autoFocus={!!read.model}>Save</Button>
            </>}>
              <div className="pg-words hd-span">
                <p>{read.file}: {many(read.parts ?? 0, "part")} found{read.units ? `, its title says ${many(read.units, "unit")}` : ""}.</p>
                <Field label="Model" error={wrong || undefined} hint={isNew ? "New model: only this drawing knows it" : read.model ? "From the title of the drawing" : "The title gives no model: type it, like 12345E11M11"}>
                  <TextInput value={model} autoFocus={!read.model} autoComplete="off" spellCheck={false} maxLength={11} onChange={(e) => { setModel(e.target.value); setWrong(""); }} />
                </Field>
              </div>
            </Form>
          </Dialog>
        )}
        {step?.at === "refused" && (
          <Dialog open onClose={() => setStep(null)} title="The drawing was not taken" actions={<>
            <Button onClick={() => setStep(null)}>Close</Button>
            {another("Upload another file")}
          </>}>
            <div className="pg-words"><p>{step.why}.</p><p>Nothing was kept.</p></div>
          </Dialog>
        )}
      </>
    ),
  };
}
