import { Notice } from "hadi-ui";
import { drawingLines, many, type Drawing } from "@/lib/projects";

/** Which of a plan's models were made from their uploaded drawing, which still need one or lack an assembly in it, and which changed since the plan was made. */
export function Drawings({ all }: { all?: Drawing[] }) {
  if (!all?.length) return null;
  const { made, need, changed, undrawn, loose } = drawingLines(all);
  return (
    <>
      {changed.length > 0 && <Notice tone="warning">A drawing changed after this plan was made. {changed.join(" ")} Build the plan again to read it.</Notice>}
      {undrawn.length > 0 && <Notice tone="warning">Sheet parts not in the drawing, so not in this plan: {undrawn.join(" · ")}.</Notice>}
      {loose.length > 0 && <Notice tone="warning">Cut ahead under part names this plan does not have, so it may cut them again: {loose.join(" · ")}. The plan&apos;s flags name them.</Notice>}
      <p className="hd-muted pg-wrap">{made.length > 0 && <>Parts from the drawing: {made.join(" · ")}. </>}{need.length > 0 && <>{many(need.length, "model")} from the old data, {need.length === 1 ? "it needs" : "they need"} a drawing: {need.join(" · ")}.</>}</p>
    </>
  );
}
