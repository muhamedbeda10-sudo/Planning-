"use client";

import { Moon, Sun } from "lucide-react";

/** Light/dark toggle (Production-Control components/ThemeToggle). The initial
 *  class is applied pre-paint by THEME_INIT_SCRIPT; this flips and remembers it.
 *  The icon is chosen by CSS (dark:), so no state is needed. Inside Production-Control's frame the same
 *  origin shares the choice: a switch there reaches this page at once (the storage event). */
export function setTheme(next: "light" | "dark" | "system") {
  try {
    if (next === "system") localStorage.removeItem("theme"); else localStorage.setItem("theme", next);
  } catch { /* storage blocked */ }
  const dark = next === "dark" || (next === "system" && window.matchMedia("(prefers-color-scheme: dark)").matches);
  document.documentElement.classList.toggle("dark", dark);
}

export function ThemeToggle({ className = "top-icon" }: { className?: string }) {
  const toggle = () => setTheme(document.documentElement.classList.contains("dark") ? "light" : "dark");
  return (
    <button type="button" onClick={toggle} title="Light / dark" aria-label="Switch between light and dark mode" className={className}>
      <span className="dark:hidden"><Moon size={17} aria-hidden /></span>
      <span className="hidden dark:inline"><Sun size={17} aria-hidden /></span>
    </button>
  );
}

// Applied before paint so there is no light/dark flash: the remembered choice,
// else the device's own setting (followed while the page stays open).
export const THEME_INIT_SCRIPT = `(function(){var m=window.matchMedia?window.matchMedia("(prefers-color-scheme: dark)"):null;function k(){try{return localStorage.getItem("theme")}catch(e){return null}}function a(){var t=k();document.documentElement.classList.toggle("dark",t==="dark"||(t!=="light"&&!!m&&m.matches))}a();if(m&&m.addEventListener){m.addEventListener("change",a)}window.addEventListener("storage",function(e){if(e.key==="theme"||e.key===null)a()})})()`;
