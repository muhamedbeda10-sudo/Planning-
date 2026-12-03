"use client";

import { memo, useEffect, useRef, useState } from "react";
import type { PreviewSheet } from "@/lib/api";
import { num } from "@/lib/format";
import { Legend } from "@/components/charts/kit";

// Beda 03-12 "I want pictures here": a sketch of each rough-preview sheet, drawn here from the preview's own piece
// rectangles (mm). Rectangles, not the true shapes: the real drawing comes with Generate nesting. Colour = model, a hatched
// piece with a dashed edge = pulled from a later day. Drawn only when it scrolls into view (600+ sheets stay fast).

/** colour per model: the app's categorical tokens (--viz-1..8, light and dark), then evenly spread hues (golden angle) */
export function modelColors(sheets: PreviewSheet[]): Map<string, string> {
  const models = [...new Set(sheets.flatMap((s) => s.parts.map((p) => p.model)))].sort();
  return new Map(models.map((m, i) => [m, i < 8 ? `var(--viz-${i + 1})` : `hsl(${Math.round((i * 137.508) % 360)} 58% 48%)`]));
}

export const sheetLabel = (s: PreviewSheet) => `${s.mat} ${num(s.thk, 1)} mm ${s.size}`;
export const sheetTitle = (s: PreviewSheet) => `${s.day} · ${s.machine} · sheet ${s.n}/${s.of}`;
export const hasPicture = (s: PreviewSheet) => Array.isArray(s.rects);

const dims = (size: string): [number, number] => {
  const [a, b] = size.split(/[x×]/).map(Number);
  return [a || 1, b || 1];
};
/** the part name without its size: "Tank Base (1426×678)" -> "Tank Base" */
const shortPart = (p: string) => p.replace(/\s*\([^)]*\)\s*$/, "");

/** the hatch of pulled pieces, defined once for every sheet on the page */
export function SheetDefs() {
  return (
    <svg width={0} height={0} className="absolute" aria-hidden focusable={false}>
      <defs>
        <pattern id="sheet-hatch" patternUnits="userSpaceOnUse" width={60} height={60} patternTransform="rotate(45)">
          <line x1={0} y1={0} x2={0} y2={60} className="sheet-hatch" strokeWidth={14} />
        </pattern>
      </defs>
    </svg>
  );
}

export const SheetSvg = memo(function SheetSvg({ sheet, colors, large = false }: { sheet: PreviewSheet; colors: Map<string, string>; large?: boolean }) {
  const [sw, sh] = dims(sheet.size);
  const turn = sh > sw;                       // always draw the long side across
  const W = turn ? sh : sw, H = turn ? sw : sh;
  return (
    <svg viewBox={`0 0 ${W} ${H}`} className="sheet-svg" preserveAspectRatio="xMidYMid meet" role="img"
      aria-label={`${sheetTitle(sheet)}, ${sheetLabel(sheet)}, ${sheet.util}% used`}>
      <rect x={0} y={0} width={W} height={H} className="sheet-plate" strokeWidth={large ? 6 : 12} />
      {(sheet.rects ?? []).map(([x, y, w, h, i], k) => {
        const p = sheet.parts[i];
        if (!p) return null;
        const c = colors.get(p.model) ?? "var(--viz-other)";
        // sheet origin bottom-left -> SVG top-left; turned sheets swap the axes
        const rx = turn ? y : x, ry = turn ? x : y, rw = turn ? h : w, rh = turn ? w : h;
        const top = H - ry - rh;
        const label = large ? shortPart(p.part) : "";
        const fs = large ? Math.min(rh * 0.34, (rw / Math.max(label.length, 4)) * 1.7, 70) : 0;
        return (
          <g key={k}>
            <rect x={rx} y={top} width={rw} height={rh} style={{ fill: c, stroke: c }} fillOpacity={0.42} strokeWidth={large ? 4 : 8}
              strokeDasharray={p.pulled_from ? (large ? "18 10" : "30 18") : undefined}>
              {large && <title>{`${p.model} ${p.assy} · ${p.part}${p.pulled_from ? ` · from ${p.pulled_from}` : ""}`}</title>}
            </rect>
            {p.pulled_from && <rect x={rx} y={top} width={rw} height={rh} fill="url(#sheet-hatch)" pointerEvents="none" />}
            {fs >= 22 && (
              <text x={rx + rw / 2} y={top + rh / 2} fontSize={fs} textAnchor="middle" dominantBaseline="central" className="sheet-label" pointerEvents="none">
                {label}
              </text>
            )}
          </g>
        );
      })}
    </svg>
  );
});

// one observer for every thumbnail on the page (each registers what to do when it comes into view)
const waiting = new Map<Element, () => void>();
let observer: IntersectionObserver | null = null;
function watch(el: Element, show: () => void) {
  if (!observer) {
    observer = new IntersectionObserver((es) => {
      for (const e of es) {
        if (!e.isIntersecting) continue;
        waiting.get(e.target)?.(); waiting.delete(e.target); observer?.unobserve(e.target);
      }
    }, { rootMargin: "300px" });
  }
  waiting.set(el, show); observer.observe(el);
  return () => { waiting.delete(el); observer?.unobserve(el); };
}

/** the thumbnail: an empty box of the sheet's shape until it scrolls into view */
export const LazySheet = memo(function LazySheet({ sheet, colors }: { sheet: PreviewSheet; colors: Map<string, string> }) {
  const ref = useRef<HTMLSpanElement>(null);
  const [seen, setSeen] = useState(() => typeof IntersectionObserver === "undefined");   // no observer: draw at once
  useEffect(() => (ref.current && !seen ? watch(ref.current, () => setSeen(true)) : undefined), [seen]);
  const [sw, sh] = dims(sheet.size);
  return (
    <span ref={ref} className="sheet-box" style={{ aspectRatio: `${Math.max(sw, sh)} / ${Math.min(sw, sh)}` }}>
      {seen && <SheetSvg sheet={sheet} colors={colors} />}
    </span>
  );
});

/** the models on the sheets with their colour, and the pulled-piece mark */
export function SheetLegend({ colors, models }: { colors: Map<string, string>; models: string[] }) {
  return (
    <div className="flex flex-wrap items-center gap-x-4 gap-y-1 text-xs text-muted">
      <Legend items={models.map((m) => ({ label: m, color: colors.get(m) ?? "var(--viz-other)" }))} />
      <span className="inline-flex items-center gap-1.5">
        <span className="inline-block w-2.5 h-2.5 rounded-sm border border-dashed border-current sheet-hatch-swatch" aria-hidden />pulled from a later day
      </span>
    </div>
  );
}
