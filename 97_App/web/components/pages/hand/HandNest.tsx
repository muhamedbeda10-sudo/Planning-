"use client";

import { useCallback, useEffect, useMemo, useRef, useState, type KeyboardEvent } from "react";
import { useRouter } from "next/navigation";
import { ArrowDownToLine, ArrowLeftToLine, ArrowRightToLine, ArrowUpToLine, ChevronsLeft, Hand, History, Keyboard, ListChecks, Magnet, PaintBucket, Redo2, Ruler, Save as Disk, Undo2 } from "lucide-react";
import { Button, Dialog, Failed, IconButton, Loading, Menu, Notice, PageBar, PageHead, Segmented, Select, Status } from "hadi-ui";
import { Page } from "hadi-ui/templates";
import { useToast } from "@/components/Toast";
import { api, type HandOp } from "@/lib/api";
import { num, planHref, stamp } from "@/lib/format";
import { Geometry, type Point } from "@/lib/handGeo";
import { colours, handHref, pathOf, placed, programOf, unready, VECTOR, type Way } from "@/lib/handNest";
import { useApi, useStored } from "@/lib/useApi";
import { useHand } from "@/lib/useHand";
import { LinkButton } from "../bits";
import { useCutAsk } from "../CutAsk";
import { Save } from "./Save";
import { Sheet, type Fresh, type Tool } from "./Sheet";
import { Side } from "./Side";
import { Strip } from "./Strip";

// A nest changed by hand (D255): one block of a finished nesting, a sheet at a time. The page draws, drags and snaps; every change is a call to the
// server, which judges it with the engine's own check and keeps the draft, so the same can be done by Claude over the API while the page is open.

const HINT: Record<Tool, string> = {
  move: "Drag a piece: near another one it snaps to it, and a thick line means one cut for both.", fill: "Press a free place, or draw a box round it: pieces off the sheets are laid in it.",
  measure: "Press two points: the distance between them stands on the sheet.",
};
const KEYS = [["Arrows", "Push the piece until it touches, or by the step"], ["R, Shift+R", "A quarter turn to the right, to the left"], ["Delete", "Take it off the sheet"], ["Ctrl+Z, Ctrl+Y", "Back, and forward again"], [", and .", "Pick the piece before, the piece after"], ["L", "Lock or unlock"], ["Esc", "Pick nothing"], ["Ctrl+wheel, 0", "Zoom, the whole sheet"], ["Alt+drag", "Leave the pieces inside it where they are"], ["Ctrl+drag", "No snapping"], ["Shift+press", "Pick one more"]];
const STEPS = [{ value: "0", label: "Until it touches" }, ...["0.5", "1", "5", "10", "50"].map((v) => ({ value: v, label: `${v} mm` }))];

export function HandNest({ nest, block, layout }: { nest: string; block: string; /** the drawing it opens on */ layout: number }) {
  const toast = useToast(), router = useRouter(), [line, setLine] = useState<{ text: string; bad: boolean } | null>(null);
  const say = useCallback((text: string, bad = false) => { const t = text.replace(/ \((?:near|off|new): [^)]*\)/g, ""); setLine({ text: t.charAt(0).toUpperCase() + t.slice(1), bad }); }, []);
  const hand = useHand(nest, block, say), { open, now, before, act } = hand;
  const list = useApi(`hand-list:${nest}`, () => api.handList(nest));
  const [n, setN] = useState<number | null>(null), [ids, setIds] = useState<ReadonlySet<number>>(new Set()), [tool, setTool] = useState<Tool>("move"), [many, setMany] = useState(false), [step, setStep] = useState("0"), [fresh, setFresh] = useState<Fresh | null>(null);
  const [magnet, setMagnet] = useStored("hand-magnet", true), [saving, setSaving] = useState<number | null>(null), [keys, setKeys] = useState(false), [saved, setSaved] = useState<number | null>(null), [building, setBuilding] = useState(false);
  const [cutAsk, question] = useCutAsk("Nest days that are being cut?", "Nest again anyway"), top = useRef<HTMLDivElement>(null);
  const geo = useMemo(() => open && new Geometry(open.block.parts, { W: open.block.W, H: open.block.H }), [open]);
  const looks = useMemo(() => open && { paths: open.block.parts.map((p) => pathOf(p)), outlines: open.block.parts.map((p) => pathOf(p, false)), fills: colours(open.block) }, [open]);
  if (n === null && open && now) setN(programOf(open.block.sheets, now.sheets, layout));
  const cur = now ? Math.min(n ?? 0, now.sheets.length - 1) : 0, sheet = now?.sheets[cur], pieces = placed(sheet, hand.moves);
  const picked = pieces.filter((p) => ids.has(p[4].id)), on = new Set(picked.map((p) => p[4].id)), wrong = new Set(now?.programs[cur]?.wrong);
  useEffect(() => { top.current?.scrollIntoView({ block: "start" }); }, []);

  if (!open || !now || !geo || !looks || !sheet) {
    return <Page><PageHead title="Change a nest" />{hand.error ? <Failed title="The nest could not be opened" onRetry={() => void hand.load()}>{hand.error}</Failed> : <Loading rows={12} label="Reading the nest" />}</Page>;
  }
  const b = open.block, still = !!open.locked, why = unready(now), back = open.plan ? planHref(nest, `&tab=nesting&day=${encodeURIComponent(b.day)}`) : "/nest/";
  const changed = now.undo > 0 || now.draft, many_ = picked.map((p) => p[4].id);
  const go = async (ops: HandOp[], moves?: Map<number, Point>, whole = false) => {
    const was = new Set(now.sheets[cur].pieces.map((p) => p[4].id)), r = await act({ ops, whole }, moves);
    if (!r) return false;
    const op = ops[0].op;
    if (op === "split") setN(now.sheets.length);
    else if (op === "new" || (op === "program" && !r.sheets[cur])) setN(r.sheets.length - 1);
    else if (op === "drop" || op === "program") setN((x) => Math.min(x ?? 0, r.sheets.length - 1));
    if (op === "put" || op === "fill") setIds(new Set(r.sheets[cur]?.pieces.map((p) => p[4].id).filter((x) => !was.has(x))));
    return true;
  };
  const step_ = async (way: "undo" | "redo" | "drop" | "version", to?: number) => { await act({ go: way, to }); if (way === "drop") await hand.load(); };
  const push = (way: Way) => {
    if (!many_.length) return;
    const d = Number(step), v = VECTOR[way];
    void go([d ? { op: "move", ids: many_, by: [v[0] * d, v[1] * d] } : { op: "push", ids: many_, way }]);
  };
  const onKey = (e: KeyboardEvent, way: (w: Way) => Way) => {
    const arrow = ({ ArrowLeft: "left", ArrowRight: "right", ArrowUp: "up", ArrowDown: "down" } as Record<string, Way>)[e.key], ctrl = e.ctrlKey || e.metaKey, all = pieces.map((p) => p[4].id);
    if (arrow) { if (!many_.length) return; if (!still) push(way(arrow)); }
    else if (ctrl && e.key.toLowerCase() === "z") { if (now.undo) void step_(e.shiftKey ? "redo" : "undo"); }
    else if (ctrl && e.key.toLowerCase() === "y") { if (now.redo) void step_("redo"); }
    else if (ctrl) return;
    else if (e.key === "Escape") setIds(new Set());
    else if ((e.key === "." || e.key === ",") && all.length) setIds(new Set([all[(all.indexOf(many_[0]) + (e.key === "." ? 1 : -1) + all.length) % all.length]]));
    else if (still || !many_.length) return;
    else if (e.key.toLowerCase() === "r") void go([{ op: "turn", ids: many_, by: e.shiftKey ? -90 : 90, near: true }]);
    else if (e.key === "Delete" || e.key === "Backspace") void go([{ op: "off", ids: many_ }]);
    else if (e.key.toLowerCase() === "l") void go([{ op: picked.every((p) => p[4].lock) ? "unlock" : "lock", ids: many_ }]);
    else return;
    e.preventDefault();
  };
  const onDrop = (set: number[], to: string) => {
    if (to === "off") { void go([{ op: "off", ids: set }]); return; }
    const m = Number(to.split(":")[1]);
    void go([{ op: "program", ids: set, program: m, alone: true }]).then((ok) => ok && setN(m - 1));
  };
  const save = async () => { await hand.settled(); setSaving(hand.rev()); };
  const done = async (version: number) => {
    setSaving(null); setSaved(version); setIds(new Set()); await hand.load(); list.reload();
    say(`Saved as version ${version}`);
  };
  const again = async () => {
    setBuilding(true);
    try { if (!await cutAsk((ok) => api.handNest(nest, ok))) { setBuilding(false); return; } toast("The plan's nesting is being made again with your changes"); router.push("/new/"); }
    catch (e) { toast((e as Error).message, true); setBuilding(false); }
  };
  const giveBack = async () => {
    try { const r = await api.handSave({ nest, block, again: true }); if (r.saved) await done(r.version); say("The planner nests this block itself again, once the plan is nested again"); } catch (e) { say((e as Error).message, true); }
  };
  const versions = [
    ...open.versions.filter((v) => !v.original).map((v) => ({ label: `Version ${v.version}, ${v.by}, ${stamp(v.at)}${v.note ? `: ${v.note}` : ""}`, onSelect: () => void step_("version", v.version), disabled: still })),
    { label: "The nest as it was made", onSelect: () => void step_("version", 0), disabled: still },
    ...(open.given ? ["line" as const, { label: "Give the block back to the planner", onSelect: () => void giveBack(), disabled: still || now.draft }] : []),
    ...(now.draft ? ["line" as const, { label: "Forget what is not saved", onSelect: () => void step_("drop"), danger: true, disabled: still }] : []),
  ];
  const blocks = list.data?.blocks ?? [];
  return (
    <Page>
      <div ref={top} />
      <PageHead title="Change a nest" />
      <PageBar label="The block, and saving" views={blocks.length > 1 ? (
        <Select aria-label="Block" value={block} onChange={(e) => router.push(handHref(nest, e.target.value))} options={blocks.map((x) => ({ value: x.block, label: `${blocks.some((y) => y.day !== x.day) ? `${x.day} · ` : ""}${x.material} ${num(x.thk)} mm · ${x.size} · ${x.programs} program${x.programs === 1 ? "" : "s"}${x.draft ? " · not saved" : x.changed ? " · by hand" : ""}` }))} />) : <b>{b.material} {num(b.thk)} mm · {b.size}</b>}
        actions={<>
          <Status tone={why ? "danger" : changed ? "info" : "neutral"}>{why ? (why.length < 40 ? why : "Not ready to save") : hand.busy ? "Working" : changed ? "Kept as a draft" : now.version && !open.versions[0]?.original ? `Version ${now.version}` : "As it was made"}</Status>
          <Menu align="end" trigger={<Button icon={<History />}>Versions</Button>} items={versions} />
          <LinkButton href={back}>{open.plan ? "Back to the plan" : "Back"}</LinkButton>
          <Button variant="main" icon={<Disk />} disabled={still || !!why || !now.draft} onClick={() => void save()} title={why ?? (now.draft ? undefined : "Nothing was changed since the last save")}>Save</Button>
        </>} />
      {open.locked && <Notice tone="warning">{open.locked}. It can be looked at, not changed.</Notice>}
      {saved !== null && !changed && (open.plan
        ? <Notice tone="success" action={<Button variant="main" busy={building} onClick={() => void again()}>Nest the plan again</Button>}><b>Version {saved} is saved.</b> The plan&apos;s own drawings and DXF files are still the old ones: nest the plan again when you have changed all you want to.</Notice>
        : <Notice tone="success" action={<LinkButton main href="/nest/">Drawings and DXF files</LinkButton>}><b>Version {saved} is saved.</b> The drawings and the DXF files are made again from it.</Notice>)}
      <div className="pg-hand">
        <div className="pg-hand-main">
          <div className="pg-hand-tools">
            <Segmented label="What a press on the sheet does" value={tool} onChange={(v) => setTool(v as Tool)} options={[{ value: "move", label: "Move", icon: <Hand /> }, { value: "fill", label: "Fill", icon: <PaintBucket /> }, { value: "measure", label: "Measure", icon: <Ruler /> }]} />
            <span className="hd-row">
              <IconButton label="Undo" icon={<Undo2 />} disabled={!now.undo || still} onClick={() => void step_("undo")} /><IconButton label="Redo" icon={<Redo2 />} disabled={!now.redo || still} onClick={() => void step_("redo")} />
            </span>
            <span className="hd-row">
              <IconButton label="Snap to what is near" icon={<Magnet />} aria-pressed={magnet} onClick={() => setMagnet(!magnet)} /><IconButton label="Pick several" icon={<ListChecks />} aria-pressed={many} onClick={() => setMany(!many)} />
            </span>
            <span className="hd-row pg-hand-push" role="group" aria-label="Push the picked piece">
              {([["left", <ArrowLeftToLine key="l" />], ["up", <ArrowUpToLine key="u" />], ["down", <ArrowDownToLine key="d" />], ["right", <ArrowRightToLine key="r" />]] as const).map(([w, icon]) => <IconButton key={w} label={`Push it along the sheet: ${w}`} icon={icon} disabled={!many_.length || still} onClick={() => push(w)} />)}
              <Select aria-label="How far a push goes" value={step} onChange={(e) => setStep(e.target.value)} options={STEPS} />
            </span>
            <Button icon={<ChevronsLeft />} disabled={still || !sheet.pieces.length} onClick={() => void go([{ op: "press", program: cur + 1 }])} title="All pieces pushed together to the left end: what stays free is one clean piece">Press together</Button>
          </div>
          <Sheet key={cur} geo={geo} paths={looks.paths} fills={looks.fills} pieces={pieces} rules={sheet} picked={on} wrong={wrong} tool={tool} many={many} magnet={magnet} fresh={fresh} still={still} onPick={(x) => setIds(new Set(x))}
            label={`Program ${cur + 1}, ${pieces.length} pieces. ${picked.length ? `Picked: ${picked.map((p) => `part ${b.parts[p[0]].no}`).join(", ")}` : "Pick a piece with the comma and full stop keys"}`}
            onMove={(set, by, alone) => void go([{ op: "move", ids: set, by, near: true, alone }], new Map(set.map((x) => [x, by])))} onArea={(a) => void go([{ op: "fill", program: cur + 1, ...a }])} onDrop={onDrop} onKey={onKey}
            onFresh={(at) => { const k = fresh?.k; setFresh(null); if (at && k !== undefined) void go([{ op: "put", part: b.parts[k].no, program: cur + 1, at, near: true }]); }}>
            <p className="pg-hand-line" role="status" data-bad={line?.bad || undefined}>{hand.busy ? "Working" : line ? line.text : HINT[tool]}</p>
            <IconButton label="The keys" icon={<Keyboard />} onClick={() => setKeys(true)} />
          </Sheet>
          <Strip now={now} n={cur} plate={geo.plate} outlines={looks.outlines} fills={looks.fills} still={still} onOpen={(i) => { setN(i); setIds(new Set()); }} onNew={() => void go([{ op: "new" }])} />
        </div>
        <Side open={open} now={now} before={before} n={cur} geo={geo} paths={looks.paths} fills={looks.fills} still={still} picked={picked} act={(...ops) => go(ops, undefined, ops.length > 1)} onTake={(k, e) => setFresh({ k, x: e.clientX, y: e.clientY })} />
      </div>
      {saving !== null && <Save open={open} now={now} before={before} rev={saving} onClose={() => setSaving(null)} onSaved={(v) => void done(v)} />}
      <Dialog open={keys} onClose={() => setKeys(false)} title="Keys on the sheet" actions={<Button onClick={() => setKeys(false)}>Close</Button>}><table className="pg-cmp"><tbody>{KEYS.map(([k, what]) => <tr key={k}><td><kbd>{k}</kbd></td><td>{what}</td></tr>)}</tbody></table></Dialog>
      {question}
    </Page>
  );
}
