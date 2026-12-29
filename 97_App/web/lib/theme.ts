"use client";

import { useSyncExternalStore } from "react";

/** Light or dark, kept in this browser under `theme` (no value: the device's own setting) and shown by the class `dark` on
 *  <html>, which THEME_INIT_SCRIPT sets before the first paint. */
export type ThemeChoice = "light" | "dark" | "system";
const prefersDark = () => window.matchMedia("(prefers-color-scheme: dark)").matches;

export function setTheme(next: ThemeChoice) {
  try {
    if (next === "system") localStorage.removeItem("theme"); else localStorage.setItem("theme", next);
  } catch { /* storage blocked */ }
  document.documentElement.classList.toggle("dark", next === "dark" || (next === "system" && prefersDark()));
}

const watch = (tell: () => void) => {
  const seen = new MutationObserver(tell);
  seen.observe(document.documentElement, { attributes: true, attributeFilter: ["class"] });
  return () => seen.disconnect();
};
/** Whether the page is dark now, whoever changed it: the button, Settings, another tab or the device. */
export const useDark = () => useSyncExternalStore(watch, () => document.documentElement.classList.contains("dark"), () => false);
