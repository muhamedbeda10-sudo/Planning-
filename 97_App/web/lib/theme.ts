"use client";

import { useSyncExternalStore } from "react";
import type { Theme } from "hadi-ui";

/** Light or dark, kept in this browser under `theme` (no value: the device's own setting) and shown by the class `dark` on
 *  <html>, which THEME_INIT_SCRIPT sets before the first paint. */
const CHOSEN = "planner:theme";
const prefersDark = () => window.matchMedia("(prefers-color-scheme: dark)").matches;

export function setTheme(next: Theme) {
  try {
    if (next === "system") localStorage.removeItem("theme"); else localStorage.setItem("theme", next);
  } catch { /* storage blocked */ }
  document.documentElement.classList.toggle("dark", next === "dark" || (next === "system" && prefersDark()));
  window.dispatchEvent(new Event(CHOSEN));
}

const watch = (tell: () => void) => {
  const seen = new MutationObserver(tell);
  seen.observe(document.documentElement, { attributes: true, attributeFilter: ["class"] });
  return () => seen.disconnect();
};
/** Whether the page is dark now, whoever changed it: the button, Settings, another tab or the device. */
export const useDark = () => useSyncExternalStore(watch, () => document.documentElement.classList.contains("dark"), () => false);

const follow = (tell: () => void) => {
  const kept = (e: StorageEvent) => { if (e.key === "theme" || e.key === null) tell(); };
  window.addEventListener(CHOSEN, tell); window.addEventListener("storage", kept);
  return () => { window.removeEventListener(CHOSEN, tell); window.removeEventListener("storage", kept); };
};
const choice = (): Theme => { try { const s = localStorage.getItem("theme"); return s === "light" || s === "dark" ? s : "system"; } catch { return "system"; } };
/** What was chosen: light, dark, or as the device has it. */
export const useThemeChoice = () => useSyncExternalStore(follow, choice, (): Theme => "system");
