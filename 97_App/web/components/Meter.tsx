import type { CSSProperties } from "react";

/** The app's one progress bar (Production-Control components/Meter): a share
 *  of its whole, the fill in `color` on a lighter track of the same hue. */
export function Meter({ value, color, mark = null, size = "md", label, valueText, className = "" }: {
  value: number;
  color?: string;
  mark?: number | null;
  size?: "sm" | "md" | "lg";
  label?: string;
  valueText?: string;
  className?: string;
}) {
  const clamp = (n: number) => Math.max(0, Math.min(1, Number.isFinite(n) ? n : 0));
  const v = clamp(value);
  return (
    <span
      className={["meter", `meter-${size}`, className].filter(Boolean).join(" ")}
      style={color ? ({ "--meter-color": color } as CSSProperties) : undefined}
      {...(label
        ? { role: "meter", "aria-label": label, "aria-valuemin": 0, "aria-valuemax": 100, "aria-valuenow": Math.round(v * 100), "aria-valuetext": valueText }
        : { "aria-hidden": true })}
    >
      <span className="meter-fill" style={{ width: `${v * 100}%` }} />
      {mark !== null && <span className="meter-mark" style={{ insetInlineStart: `calc(${clamp(mark) * 100}% - 1px)` }} />}
    </span>
  );
}

/** Utilisation colour: red under 60 %, amber under 80 %, green above. */
export const utilColor = (pct: number | null | undefined) =>
  pct === null || pct === undefined ? "var(--border-strong)" : pct >= 80 ? "var(--ok-fg)" : pct >= 60 ? "var(--warn-fg)" : "var(--bad-fg)";
