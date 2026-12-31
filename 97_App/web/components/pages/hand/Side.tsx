"use client";

import { useState, type PointerEvent as Press } from "react";
import { AlignHorizontalSpaceAround, ArrowRightLeft, CirclePlus, CopySlash, Group, Lock, LockOpen, RotateCcwSquare, RotateCwSquare, Rows3, Scissors, Sparkles, SplitSquareHorizontal, Trash2, Ungroup } from "lucide-react";
import { Button, Checkbox, Facts, Field, Fold, Menu, Notice, NumberInput, Popover, Section, Switch } from "hadi-ui";
import type { HandFigures, HandNow, HandOp, HandOpen, HandProgram, HandSheet } from "@/lib/api";
import type { Geometry, Piece } from "@/lib/handGeo";
import { num, pct } from "@/lib/format";
import { against, sizeOf } from "@/lib/handNest";

// Beside the sheet: how often it is cut, the piece that is picked, the pieces off the sheets, and the rules of the cut.

/** -> whether it was done; of more than one, all are done or none. */
export type Act = (...ops: HandOp[]) => Promise<boolean>;
interface Of { open: HandOpen; now: HandNow; n: number; geo: Geometry; paths: string[]; fills: string[]; still: boolean; act: Act }

export function Side({ picked, onTake, before, ...of }: Of & { before?: HandFigures; picked: Piece[]; onTake: (k: number, e: Press) => void }) {
  const s = of.now.sheets[of.n], p = of.now.programs[of.n];
  return (
    <div className="pg-hand-side">
      <Whole f={of.now.figures} before={before} />
      <Program key={`p${of.n}`} {...of} s={s} p={p} />
      {picked.length > 0 && <Picked key={picked.map((q) => q[4].id).join()} {...of} s={s} picked={picked} />}
      <Off {...of} s={s} onTake={onTake} />
      <Cut key={`c${of.n}|${s.gap}|${s.sep}|${s.edge}|${s.least}|${s.most}`} {...of} s={s} />
    </div>
  );
}

/** The whole block now, beside the nest as it was made. */
function Whole({ f, before }: { f: HandNow["figures"]; before?: HandFigures }) {
  const row = (name: string, key: "sheets" | "programs" | "use_pct" | "cut_m", show: (v: number) => string, digits = 0, more: "good" | "bad" = "bad") => {
    const v = f[key];
    return <tr key={name}><th scope="row">{name}</th><td>{before ? show(before[key]) : "—"}</td><td><b data-tone={against(v, before?.[key], digits, more)}>{v === undefined ? "—" : show(v)}</b></td></tr>;
  };
  return (
    <table className="pg-cmp"><thead><tr><th scope="col">The whole block</th><th scope="col">As made</th><th scope="col">Now</th></tr></thead><tbody>
      {row("Sheets", "sheets", (v) => num(v))}{row("Programs", "programs", (v) => num(v))}{row("Plate used", "use_pct", (v) => pct(v), 1, "good")}{row("Cut", "cut_m", (v) => `${num(v, 1)} m`, 1)}
    </tbody></table>
  );
}

function Program({ n, s, p, open, still, act }: Of & { s: HandSheet; p: HandProgram }) {
  const [k, setK] = useState<number | null>(1), bad = k === null || k < 1 || k >= s.runs || k !== Math.round(k);
  return (
    <Section level={3} title={`Program ${n + 1}`} end={s.runs > 1 && s.pieces.length > 0 ? (
      <Popover label="Change some sheets only" align="end" trigger={<Button icon={<SplitSquareHorizontal />} disabled={still}>Some sheets only</Button>}>{(close) => (
        <div className="pg-hand-pop">
          <p>So many of its {num(s.runs)} sheets become a program of their own, and only that one is changed. It is one program more to cut.</p>
          <Field label="Sheets to change" error={bad ? `1 to ${s.runs - 1}` : undefined}><NumberInput value={k} onChange={setK} /></Field>
          <Button variant="main" disabled={bad} onClick={() => { close(); act({ op: "split", program: n + 1, runs: k! }); }}>Split them off</Button>
        </div>
      )}</Popover>) : undefined}>
      <p>{s.runs > 1 ? <>Cut <b>{num(s.runs)}</b> times: a change here is on all {num(s.runs)} sheets.</> : "Cut once."}</p>
      <Facts items={[{ label: "Pieces", value: num(p.count) }, { label: "Plate used", value: pct(p.use_pct ?? 0) }, { label: "Free at the end", value: `${num(p.count ? p.clean_end_mm ?? 0 : open.block.W)} mm` }, { label: "Cut", value: `${num(p.cut_m, 1)} m` }]} />
    </Section>
  );
}

function Picked({ picked, open, now, s, n, geo, paths, fills, still, act }: Of & { s: HandSheet; picked: Piece[] }) {
  const ids = picked.map((p) => p[4].id), one = picked.length === 1 ? picked[0] : null, row = one && open.block.rows.find((r) => r.no === geo.parts[one[0]].no), b = one && geo.box(one);
  const locked = picked.every((p) => p[4].lock), group = picked[0][4].group, tied = !!group && picked.every((p) => p[4].group === group), own = picked.every((p) => p[4].apart || (s.gap > 0 && !p[4].set));
  const [angle, setAngle] = useState<number | null>(null), [x, setX] = useState<number | null>(b ? +b[0].toFixed(1) : null), [y, setY] = useState<number | null>(b ? +b[1].toFixed(1) : null);
  const no = still || locked, on = (op: string, more: object = {}) => act({ op, ids, ...more });
  const orders = row ? [...new Set(row.of.map((o) => o.model))] : [];
  return (
    <Section level={3} title={one ? `Part ${row!.no}: ${row!.part}` : `${picked.length} pieces picked`} note={one ? `${orders.join(", ")}. ${sizeOf(geo.parts[one[0]]).map((v) => Math.round(v)).join(" x ")} mm, turned ${+one[3].toFixed(1)}°` : undefined}>
      <div className="pg-hand-acts">
        {one && <svg className="pg-hand-pic" viewBox={viewOf(geo, one[0])} aria-hidden><path d={paths[one[0]]} fillRule="evenodd" style={{ "--piece": fills[one[0]] } as React.CSSProperties} /></svg>}
        <Button icon={<RotateCcwSquare />} disabled={no} onClick={() => on("turn", { by: -90, near: true })} title="A quarter turn to the left (Shift+R)">90°</Button>
        <Button icon={<RotateCwSquare />} disabled={no} onClick={() => on("turn", { by: 90, near: true })} title="A quarter turn to the right (R)">90°</Button>
        {one && <Button icon={<Sparkles />} disabled={no} onClick={() => act({ op: "fit", id: ids[0] })} title="Turned so that a long side of it lies on a side of a piece near it, slanted ones too">Turn to fit</Button>}
        {one && <InRows id={ids[0]} off={no} act={act} many={now.sheets[n].pieces.filter((p) => geo.parts[p[0]].no === row!.no).length} />}
        <Button icon={locked ? <LockOpen /> : <Lock />} disabled={still} onClick={() => on(locked ? "unlock" : "lock")} title="A locked piece stays where it is, whatever helps you use">{locked ? "Unlock" : "Lock"}</Button>
        {(picked.length > 1 || tied) && <Button icon={tied ? <Ungroup /> : <Group />} disabled={no} onClick={() => on(tied ? "ungroup" : "group")} title="A group moves as one piece">{tied ? "Ungroup" : "Group"}</Button>}
        {own ? <Button icon={<AlignHorizontalSpaceAround />} disabled={no} onClick={() => on("share")} title="These pieces may lie against others and share the cut">Share the cut</Button>
          : <Button icon={<Scissors />} disabled={no} onClick={() => on("apart")} title={`A cut of its own all round, ${s.sep} mm from the others`}>Set apart</Button>}
        {now.sheets.length > 1 && <Menu trigger={<Button icon={<ArrowRightLeft />} disabled={no} title="Laid on another program where it fits (or drag it onto the small drawing)">To program</Button>} items={now.sheets.map((t, i) => ({ label: `Program ${i + 1}, cut ${t.runs} time${t.runs === 1 ? "" : "s"}`, onSelect: () => void on("program", { program: i + 1 }), disabled: i === n }))} />}
        <Button icon={<CopySlash />} disabled={no} onClick={() => on("off")} title="Off the sheet, to be laid somewhere else (Delete)">Take off</Button>
      </div>
      <Fold title="Place and angle by number">
        <form className="pg-hand-numbers" onSubmit={(e) => { e.preventDefault(); act(...(angle ? [{ op: "turn", ids, by: angle, near: true }] : []), ...(b && x !== null && y !== null && (Math.abs(x - b[0]) > 0.06 || Math.abs(y - b[1]) > 0.06) ? [{ op: "move", ids, to: [x, y], near: true }] : [])); setAngle(null); }}>
          {one && <Field label="From the left"><NumberInput unit="mm" value={x} onChange={setX} /></Field>}
          {one && <Field label="From the top"><NumberInput unit="mm" value={y} onChange={setY} /></Field>}
          <Field label="Turn by"><NumberInput unit="°" value={angle} onChange={setAngle} /></Field>
          <Button type="submit" disabled={no}>Set</Button>
        </form>
      </Fold>
    </Section>
  );
}

function InRows({ id, off, act, many }: { id: number; off: boolean; act: Act; many: number }) {
  const [a, setA] = useState<number | null>(Math.max(2, Math.min(many, 6))), [d, setD] = useState<number | null>(1), [facing, setFacing] = useState(false), ok = !!a && !!d && a > 0 && d > 0 && a * d > 1 && a * d <= 400;
  return (
    <Popover label="Lay in rows" trigger={<Button icon={<Rows3 />} disabled={off} title="The pieces like it, side by side from this one">In rows</Button>}>{(close) => (
      <div className="pg-hand-pop">
        <p>The pieces like it are laid beside this one, touching: those of this sheet first, then those off the sheets.</p>
        <div className="pg-hand-numbers"><Field label="Beside each other"><NumberInput value={a} onChange={setA} /></Field><Field label="Rows"><NumberInput value={d} onChange={setD} /></Field></div>
        <Checkbox label="Facing: every second one turned round" checked={facing} onChange={(e) => setFacing(e.target.checked)} />
        <Button variant="main" disabled={!ok} onClick={() => { close(); act({ op: "row", id, across: a!, down: d!, facing }); }}>Lay them</Button>
      </div>
    )}</Popover>
  );
}

const viewOf = (geo: Geometry, k: number) => { const [x0, y0, x1, y1] = geo.shape(k, 0).box, g = Math.max(x1 - x0, y1 - y0) * 0.05; return `${x0 - g} ${y0 - g} ${x1 - x0 + 2 * g} ${y1 - y0 + 2 * g}`; };

function Off({ now, n, s, geo, paths, fills, still, act, onTake }: Of & { s: HandSheet; onTake: (k: number, e: Press) => void }) {
  const off = now.off.filter((o) => o.pieces > 0), all = off.reduce((a, o) => a + o.pieces, 0);
  return (
    <div className="pg-hand-off" data-drop="off">
      <Section level={3} title={all ? `Off the sheets: ${num(all)}` : "Off the sheets"} note={all ? "Drag one onto the sheet, or press it and it goes where it fits best." : "Every piece is on a sheet. Drop one here to take it off."}>
        {all > 0 && (
          <div className="hd-stack">
            <ul className="pg-hand-tray">{off.map((o) => {
              const k = geo.parts.findIndex((p) => p.no === o.no), few = o.pieces < s.runs;
              return <li key={o.no}><button type="button" disabled={still} onPointerDown={(e) => { if (!few && e.button === 0 && e.pointerType !== "touch") onTake(k, e); }} onClick={() => act({ op: "put", part: o.no, program: n + 1 })}
                title={few ? `Program ${n + 1} is cut ${s.runs} times and only ${o.pieces} are off the sheets: split sheets off it first` : o.part} data-few={few || undefined}>
                <svg viewBox={viewOf(geo, k)} aria-hidden><path d={paths[k]} fillRule="evenodd" style={{ "--piece": fills[k] } as React.CSSProperties} /></svg><span><b>{o.no}</b> x {num(o.pieces)}</span></button></li>;
            })}</ul>
            <div className="hd-row">
              <Button variant="main" icon={<Sparkles />} disabled={still} onClick={() => act({ op: "finish" })} title="Every piece off the sheets into the free places of all programs">Complete the rest</Button>
              <Button icon={<CirclePlus />} disabled={still} onClick={() => act({ op: "finish", new: 50 })} title="The same, and what finds no place goes on new sheets">With new sheets</Button>
            </div>
          </div>
        )}
        {s.pieces.length > 0 && <Button variant="quiet" icon={<Trash2 />} disabled={still} onClick={() => act({ op: "drop", program: n + 1 })} title="Its pieces go off the sheets, to be laid again">Clear program {n + 1}</Button>}
      </Section>
    </div>
  );
}

function Cut({ n, s, now, open, still, act }: Of & { s: HandSheet }) {
  const [gap, setGap] = useState<number | null>(s.gap || 5), [sep, setSep] = useState<number | null>(s.sep), [edge, setEdge] = useState<number | null>(s.edge), [least, setLeast] = useState<number | null>(s.least || null), [most, setMost] = useState<number | null>(s.most || null), [all, setAll] = useState(false), [full, setFull] = useState<object | null>(null);
  const which = all ? {} : { program: n + 1 }, lay = async (rules: object, off = false) => setFull(await act({ op: "rules", ...which, ...rules }, ...(all ? now.sheets.map((_, i) => i + 1) : [n + 1]).map((p) => ({ op: "spread", program: p, off }))) ? null : rules);
  return (
    <Fold title="Rules of the cut">
      <div className="hd-stack">
        <Switch label="One cut for two pieces side by side" checked={!s.gap} disabled={still} onChange={(on) => void (on ? act({ op: "rules", ...which, common: true }, ...(all ? now.sheets.map((_, i) => i + 1) : [n + 1]).map((p) => ({ op: "press", program: p }))) : void lay({ gap: gap || 5 }))} hint={s.gap ? `Now ${s.gap} mm between pieces` : "The pieces touch, and the line between them is cut once"} />
        <form className="pg-hand-numbers" onSubmit={(e) => { e.preventDefault(); void lay({ ...(s.gap ? { gap: gap ?? 0 } : {}), sep: sep ?? 5, edge: edge ?? open.block.edge, least: least ?? 0, most: most ?? 0 }); }}>
          {s.gap > 0 && <Field label="Between pieces"><NumberInput unit="mm" value={gap} onChange={setGap} /></Field>}
          <Field label="Round one set apart"><NumberInput unit="mm" value={sep} onChange={setSep} /></Field>
          <Field label="From the sheet's edge" hint={`At least ${open.block.low ?? open.block.edge}`}><NumberInput unit="mm" value={edge} onChange={setEdge} /></Field>
          <Field label="Shortest shared cut" hint="Empty: any"><NumberInput unit="mm" value={least} onChange={setLeast} /></Field>
          <Field label="Pieces on one cut" hint="Empty: any"><NumberInput value={most} onChange={setMost} /></Field>
          <Button type="submit" disabled={still}>Set</Button>
        </form>
        {full && <Notice tone="warning" action={<Button disabled={still} onClick={() => void lay(full, true)}>Take those off the sheet</Button>}><b>The pieces do not all fit with that room, so nothing was changed.</b> A smaller figure may do, or those that find no place go off the sheet, to be laid somewhere else.</Notice>}
        {now.sheets.length > 1 && <Checkbox label={`For all ${now.sheets.length} programs of this block`} checked={all} onChange={(e) => setAll(e.target.checked)} />}
        <p className="hd-muted">The width of the cut itself, its way in and its order stay with the machine&apos;s own program.</p>
      </div>
    </Fold>
  );
}
