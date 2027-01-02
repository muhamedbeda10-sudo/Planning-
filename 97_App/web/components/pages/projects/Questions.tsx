"use client";

import { useState, type ReactNode } from "react";
import { LocateFixed, Save } from "lucide-react";
import { Button, DataTable, Field, IconButton, NumberInput, Select, type Column } from "hadi-ui";
import {
  alike, allOf, ASSEMBLIES, bareMaterial, choiceLabel, litOf, MATERIALS, partLine, piecesAnswers, questionTitle, shareAnswers, many,
  type Answer, type Drafts, type Draft, type Item, type Off, type Part, type Question, type Value, type View,
} from "@/lib/projects";

// "Needs an answer": only what is open, each question with its answers as buttons. A press on a question rings its parts in
// the drawing, a press on one of its parts that one. What is typed (a count, a thickness) is kept by the page until it is saved.

interface Props {
  view: View; drafts: Drafts; onDraft: (key: string, patch: Draft) => void; busy: boolean;
  /** `typed`: the keys of the drafts these answers take with them */
  onAnswer: (answers: Answer[], typed?: string[]) => void;
  /** one part of a question is to be found in the drawing: outlines of one size read the same */
  onLook: (part: string) => void;
  /** the part picked in the drawing: its row is marked and brought into view */
  lit: string | null;
}

export function Questions({ on, onShow, ...props }: Props & { on?: string; onShow: (q: Question) => void }) {
  return (
    <ol className="pg-questions">
      {alike(props.view).map((a) => (
        <li key={a.id} className="pg-q" data-alike>
          <div className="pg-q-head"><b>{a.text}</b></div>
          <p className="hd-muted">One answer for all of them, or go through them one by one below. What is left out stays listed under the questions and can be taken back.</p>
          <Answers><Button disabled={props.busy} onClick={() => props.onAnswer(a.questions.flatMap((q) => allOf(q, { out: true })), a.questions.map((q) => q.id))}>{a.press}</Button></Answers>
        </li>
      ))}
      {props.view.questions.map((q) => (
        <li key={q.id} id={`q-${q.id}`} className="pg-q" data-kind={q.kind} data-on={q.id === on || undefined}
          onClick={(e) => { if (!(e.target as Element).closest("button, a, input, select, label, tr")) onShow(q); }}>      {/* a press on a control is its own */}
          <div className="pg-q-head">
            <b>{questionTitle(q, props.view)}</b>
            {litOf(q).length > 0 && <IconButton label={`Show in the drawing: ${questionTitle(q, props.view)}`} icon={<LocateFixed />} onClick={() => onShow(q)} />}
          </div>
          <Body q={q} {...props} />
        </li>
      ))}
    </ol>
  );
}

const Answers = ({ children }: { children: ReactNode }) => <div className="pg-q-answers">{children}</div>;

const Look = ({ name, onClick }: { name: string; onClick: () => void }) => <IconButton label={`Show in the drawing: ${name}`} icon={<LocateFixed />} onClick={onClick} />;

function Body({ q, view, drafts, onDraft, busy, onAnswer, onLook, lit }: Props & { q: Question }) {
  const [other, setOther] = useState(false);
  const part = (key: string) => view.parts.find((p) => p.key === key);
  const parts = q.items.flatMap((i) => part(i.part ?? "") ?? []);
  const facts = parts.length > 0 && <p className="hd-muted">{parts.length > 3 ? `${many(parts.length, "part")}: ` : ""}{parts.map(partLine).join("; ")}</p>;
  const button = (label: string, value: Value, main?: boolean) => (
    <Button key={label} variant={main ? "main" : undefined} disabled={busy} onClick={() => onAnswer(allOf(q, value), [q.id])}>{label}</Button>
  );
  const choices = (q.choices ?? []).map((c, i) => <Button key={i} disabled={busy} onClick={() => onAnswer(allOf(q, c.value), [q.id])}>{choiceLabel(q, c)}</Button>);
  const typing = { part, drafts, onDraft, busy, onAnswer, onLook, lit };
  const table = <Pieces items={q.items} {...typing} />;

  switch (q.kind) {
    case "title":
      return (
        <>
          <p className="hd-muted">If it is not {view.model}, upload the drawing again under its own model.</p>
          <Answers>{button(`Yes, it is ${view.model}`, { ok: true })}</Answers>
        </>
      );
    case "gap":
      return (
        <>
          <p className="hd-muted">
            {q.size} mm open{q.can_close ? (q.hole ? ". Closed, what is drawn inside it becomes its hole." : ".") : ": repair it in the drawing and upload that."}
          </p>
          <Answers>
            {q.can_close && button("Close it", { close: true })}
            {button("Leave it out", { out: true })}
          </Answers>
        </>
      );
    case "defect": {
      const can = view.aside.some((a) => a.id === q.items[0].key && a.can);
      const large = q.why === "oversize";
      return (
        <>
          {large && <p className="hd-muted">No sheet holds it. To cut it, divide it in the drawing and upload that; kept as it is, it stands in the list as not cut.</p>}
          <Answers>{can && button(large ? "Keep it, not cut" : "Cut it as drawn", { back: true })}{button("Leave it out", { out: true })}</Answers>
        </>
      );
    }
    case "mark":
      return (
        <>
          {facts}
          <p className="hd-muted">They are not cut. If they should be, close them in the drawing and upload that.</p>
          <Answers>{button("They are only marks", { out: true })}</Answers>
        </>
      );
    case "thickness":
      return <>{facts}<Answers>{choices}</Answers></>;
    case "no_heading":
    case "material": {
      const d = drafts[q.id] ?? {}, material = d.material ?? q.material ?? q.choices?.[0]?.material ?? bareMaterial(view);
      return (
        <>
          {facts}
          {choices.length > 0 && <Answers>{choices}</Answers>}
          <form className="pg-form" onSubmit={(e) => { e.preventDefault(); if (d.thickness) onAnswer(allOf(q, { thickness: d.thickness, material }), [q.id]); }}>
            <Field label={choices.length ? "Or another thickness" : "Thickness"}><NumberInput value={d.thickness ?? null} onChange={(v) => onDraft(q.id, { thickness: v })} unit="mm" /></Field>
            <Field label="Material"><Select value={material} onChange={(e) => onDraft(q.id, { material: e.target.value })} options={MATERIALS.map((m) => ({ value: m, label: m }))} /></Field>
            <Button type="submit" disabled={busy || !d.thickness || d.thickness < 0.3 || d.thickness > 60}>Use it</Button>
          </form>
        </>
      );
    }
    case "row":
      return <>{facts}<Answers>{choices}</Answers></>;
    case "pieces":
      return q.choices?.length ? (
        <>
          {facts}
          <Answers>{choices}{!other && <Button variant="quiet" onClick={() => setOther(true)}>Another number</Button>}</Answers>
          {other && table}
        </>
      ) : table;
    case "opened":
      return (
        <>
          {facts}
          <p className="hd-muted">{q.size} mm open.{!q.can_close && " It cannot be joined straight as the rest lies: bring a line back."}</p>
          <Answers>
            {q.can_close && button("Join it with a straight line", { lines: { ...q.lines, join: true } }, true)}
            {button("Bring the outline back", { lines: Object.fromEntries(Object.entries(q.lines ?? {}).filter(([k]) => k !== "join" && !k.startsWith("o"))) as Off })}
          </Answers>
        </>
      );
    case "share":
      return <Share q={q} {...typing} />;
  }
}

type Typing = Pick<Props, "drafts" | "onDraft" | "busy" | "onAnswer" | "onLook" | "lit"> & { part: (key: string) => Part | undefined };
const PICK = [{ value: "", label: "Pick" }, ...ASSEMBLIES];

/** Pieces and assembly of parts nothing proposes: one table, one Save for the rows that are filled. */
function Pieces({ items, part, drafts, onDraft, busy, onAnswer, onLook, lit }: Typing & { items: Item[] }) {
  const filled = piecesAnswers(items, drafts, part);
  const groupOf = (i: Item) => drafts[i.key]?.group || part(i.part ?? "")?.group || "";
  const columns: Column<Item>[] = [
    { id: "part", header: "Part", width: 140, sortable: false, filterable: false, value: (i) => partLine(part(i.part!)!), cell: (i) => <span className="pg-wrap" data-lit={(!!lit && i.part === lit) || undefined}>{partLine(part(i.part!)!)}</span> },
    { id: "pieces", header: "Pieces a unit", width: 90, sortable: false, filterable: false, value: (i) => drafts[i.key]?.pieces ?? "",
      cell: (i) => <NumberInput aria-label={`Pieces a unit, ${partLine(part(i.part!)!)}`} value={drafts[i.key]?.pieces ?? null} onChange={(v) => onDraft(i.key, { pieces: v })} /> },
    { id: "group", header: "Assembly", width: 140, sortable: false, filterable: false, value: groupOf,
      cell: (i) => <Select aria-label={`Assembly, ${partLine(part(i.part!)!)}`} value={groupOf(i)} onChange={(e) => onDraft(i.key, { group: e.target.value })} options={PICK} /> },
  ];
  return (
    <div className="hd-stack">
      {items.length > 1 && (
        <Field label="Assembly for every row that has none">
          <Select value="" onChange={(e) => { for (const i of items) if (!groupOf(i)) onDraft(i.key, { group: e.target.value }); }} options={PICK} />
        </Field>
      )}
      <DataTable label="Pieces and assembly" noun={{ one: "part", other: "parts" }} rows={items} columns={columns} rowKey={(i) => i.key} phone="cards" zoom={false} onOpen={(i) => onLook(i.part!)} openKey={(lit && items.find((i) => i.part === lit)?.key) || null} />
      <Answers>
        <Button icon={<Save />} variant="main" disabled={busy || !filled.length} onClick={() => onAnswer(filled, filled.map((a) => a.key))}>
          Save {filled.length ? many(filled.length, "part") : ""}
        </Button>
      </Answers>
    </div>
  );
}

/** Outlines of one size on one count: how many is each. */
function Share({ q, part, drafts, onDraft, busy, onAnswer, onLook, lit }: Typing & { q: Question }) {
  const all = shareAnswers(q, drafts);
  const typed = all.reduce((n, a) => n + Number(a.value?.pieces ?? 0), 0);
  return (
    <form onSubmit={(e) => { e.preventDefault(); if (all.length && !busy) onAnswer(all, q.items.map((i) => i.key)); }} className="hd-stack">
      <ul className="pg-rows">
        {q.items.map((i, n) => {
          const name = `Outline ${n + 1}: ${partLine(part(i.part!)!)}`, draft = drafts[i.key]?.pieces;
          return (
            <li key={i.key} data-on={i.part === lit || undefined}>
              <span>{name}</span>
              <Look name={name} onClick={() => onLook(i.part!)} />
              <span className="pg-count"><NumberInput aria-label={`Pieces a unit, ${name}`} value={draft === undefined ? (q.each ?? null) : draft} onChange={(v) => onDraft(i.key, { pieces: v })} /></span>
            </li>
          );
        })}
      </ul>
      {all.length > 0 && typed !== q.total && <p className="hd-muted">Together {typed + (q.given ?? 0)}; today&apos;s data has {q.whole}.</p>}
      <p className="hd-muted">An outline that is no part: type 0.</p>
      <Answers><Button type="submit" icon={<Save />} variant="main" disabled={busy || !all.length}>Save</Button></Answers>
    </form>
  );
}
