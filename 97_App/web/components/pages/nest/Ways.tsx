import { num } from "@/lib/format";
import type { ShownWay } from "@/lib/nestWays";

const many = (n: number, what: string) => `${num(n)} ${what}${n === 1 ? "" : "s"}`;

/** The ways a block or a thickness was laid, each by its figures, the taken one marked: for the lab and a plan's nesting. */
export function WaysTried({ ways }: { ways: ShownWay[] }) {
  return (
    <ul className="pg-list">
      {ways.map((w) => {
        const line = `${w.title}: ${many(w.sheets, "sheet")}, ${many(w.programs, "program")}`;
        return <li key={line}>{w.taken ? <b>{line} (taken)</b> : line}</li>;
      })}
    </ul>
  );
}
