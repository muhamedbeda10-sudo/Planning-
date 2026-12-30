"use client";

import { useSyncExternalStore } from "react";
import type { Sizes } from "hadi-ui";

/** The size of the words and the room between the rows, kept in this browser: chosen in Settings, held by the frame. */
const KEY = "sizes";
export const USUAL: Sizes = { text: "usual", density: "compact" };
const TEXT = ["usual", "large", "larger"], ROOM = ["compact", "comfortable"];

const read = (): Sizes => {
  try {
    const s = JSON.parse(localStorage.getItem(KEY) ?? "null") as Partial<Sizes> | null;
    return { text: s?.text && TEXT.includes(s.text) ? s.text : USUAL.text, density: s?.density && ROOM.includes(s.density) ? s.density : USUAL.density };
  } catch { return USUAL; }
};
let now: Sizes | null = null;
const told = new Set<() => void>();
const again = (s: Sizes) => { now = s; told.forEach((tell) => tell()); };

export function setSizes(s: Sizes) {
  try { localStorage.setItem(KEY, JSON.stringify(s)); } catch { /* storage blocked: until the page is closed */ }
  again(s);
}
const watch = (tell: () => void) => {
  const other = (e: StorageEvent) => { if (e.key === KEY || e.key === null) again(read()); };      // chosen in another tab
  told.add(tell); window.addEventListener("storage", other);
  return () => { told.delete(tell); window.removeEventListener("storage", other); };
};
export const useSizes = () => useSyncExternalStore(watch, () => (now ??= read()), () => USUAL);
