"use client";

import Link from "next/link";
import { Checkbox, DataTable, Notice, type Column } from "hadi-ui";
import { exportAs, useTable } from "@/components/pages/bits";
import { api, type FreeLine, type FreeResult } from "@/lib/api";
import { num } from "@/lib/format";
import { countedOf, countedText, leftOrders, stockName, stockKey, sheetsWord } from "@/lib/freeNest";
import { useApi } from "@/lib/useApi";

/** The counted sheets of what is to be nested, and whether the nest stops at them (D261). */
export function StockAsk({ lines, stop, onStop }: { lines: FreeLine[]; stop: boolean; onStop: (v: boolean) => void }) {
  const s = useApi("free-stock", api.freeStock), groups = countedOf(lines, s.data?.sheets ?? []), some = groups.some((g) => g.sheets.length), not = groups.filter((g) => !g.sheets.length);
  if (s.error) return <Notice tone="warning">The sheets in stock could not be read, so nothing is said of them here: {s.error}</Notice>;
  if (!s.data) return null;
  if (!some) return <p className="hd-note">No sheet of these is counted on <Link href="/today/">Today</Link>, so the nest takes as many as it needs.</p>;
  return (
    <div className="hd-stack">
      <Checkbox label="Stop at the sheets that are there" checked={stop} onChange={(e) => onStop(e.target.checked)} />
      <ul className="pg-picked" aria-label="Sheets that are there">{groups.filter((g) => g.sheets.length).map((g) => <li key={g.key}><span className="hd-grow"><b>{stockName(g.key)}</b> {g.sheets.map(countedText).join("; ")}</span></li>)}</ul>
      {not.length > 0 && <p className="hd-note">Not counted on <Link href="/today/">Today</Link>, so the nest takes as many as it needs: {not.map((g) => stockName(g.key)).join(", ")}.</p>}
      {s.data.unread.length > 0 && <Notice tone="warning">What these plans still cut could not be read, so it is not taken off: {s.data.unread.join("; ")}</Notice>}
    </div>
  );
}

type Held = NonNullable<FreeResult["stock"]>[number];
type Left = NonNullable<FreeResult["left"]>[number];
/** What the stop at the stock did: what was left out and for whom, and each counted sheet, needed against there. */
export function StockResult({ R }: { R: FreeResult }) {
  const held = useTable(), out = useTable(), left = R.left ?? [], stock = R.stock ?? [];
  if (!stock.length && !left.length) return null;
  const heldAt: Column<Held>[] = [
    { id: "stock", header: "Material", pinned: true, width: 126, value: (x) => stockName(stockKey(x)), cell: (x) => <b>{stockName(stockKey(x))}</b> },
    { id: "sheet", header: "Sheet", width: 100, value: (x) => x.sheet },
    { id: "need", header: "Needed", kind: "number", width: 80, value: (x) => x.need },
    { id: "free", header: "There", kind: "number", width: 70, value: (x) => x.free, cell: (x) => (x.need > x.free ? <b data-tone="warning">{num(x.free)}</b> : num(x.free)), about: { counts: "The sheets counted on Today, less those the accepted plans still cut" } },
    { id: "kept", header: "Kept for plans", kind: "number", width: 118, hidden: !stock.some((x) => x.kept), value: (x) => x.kept },
    { id: "used", header: "Used", kind: "number", width: 66, value: (x) => x.used, cell: (x) => (x.used > x.free ? <b data-tone="danger">{num(x.used)}</b> : num(x.used)) },
    { id: "moved", header: "Moved to", width: 170, hidden: !stock.some((x) => Object.keys(x.moved).length), value: (x) => Object.entries(x.moved).map(([z, n]) => `${num(n)} pcs on ${z}`).join(", ") || "—" },
  ];
  const leftOut: Column<Left>[] = [
    { id: "stock", header: "Material", pinned: true, width: 126, value: (x) => stockName(stockKey(x)), cell: (x) => <b>{stockName(stockKey(x))}</b> },
    { id: "sheets", header: "Sheets missing", width: 150, value: (x) => x.sheets, cell: (x) => <b data-tone="warning">{sheetsWord(x.sheets)} of {x.sheet}</b> },
    { id: "qty", header: "Pieces left out", kind: "number", width: 118, value: (x) => x.qty },
    { id: "orders", header: "Whose", width: 225, value: (x) => leftOrders(x).join("; "), cell: (x) => <span className="pg-wrap">{leftOrders(x).join("; ")}</span> },
    { id: "parts", header: "Parts", width: 110, value: (x) => x.parts.map((p) => `${p.qty} × ${p.part}`).join("; "), cell: (x) => <details><summary>{x.parts.length} part{x.parts.length === 1 ? "" : "s"}</summary><span className="pg-wrap">{x.parts.map((p) => `${p.qty} × ${p.part}`).join("; ")}</span></details> },
  ];
  return (
    <>
      {!!R.there_unread?.length && <Notice tone="warning">What these plans still cut could not be read, so it was not taken off the stock: {R.there_unread.join("; ")}</Notice>}
      {stock.some((x) => x.used > x.free) && <Notice tone="warning">Changed by hand, this trial takes more sheets than are there: {stock.filter((x) => x.used > x.free).map((x) => `${x.used} of ${stockName(stockKey(x))}, ${x.sheet}, where ${x.free} are there`).join("; ")}.</Notice>}
      {left.length > 0 && <Notice tone="warning"><b>Not enough sheets.</b> {num(left.reduce((a, x) => a + x.qty, 0))} pieces are left out; to cut them too: {left.map((x) => `${sheetsWord(x.sheets)} of ${stockName(stockKey(x))}, ${x.sheet}`).join("; ")}.</Notice>}
      {left.length > 0 && <DataTable name="trial-left" {...out} label="Left out for want of sheets" noun={{ one: "material", other: "materials" }} rows={left} columns={leftOut} rowKey={(x) => `${stockKey(x)}|${x.sheet}`} phone="cards" zoom={false} onExport={exportAs(`trial_left_${R.id}`, leftOut)} />}
      {stock.length > 0 && <DataTable name="trial-stock" {...held} label="The counted sheets" noun={{ one: "sheet", other: "sheets" }} rows={stock} columns={heldAt} rowKey={(x) => `${stockKey(x)}|${x.sheet}`} phone="cards" zoom={false} onExport={exportAs(`trial_stock_${R.id}`, heldAt)} />}
    </>
  );
}
