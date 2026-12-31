import { useCallback, useSyncExternalStore } from "react";

/** Whether the window is at least so wide; as on a desk while the page is sent out. */
export function useWide(px: number): boolean {
  const words = `(min-width: ${px}px)`;
  const watch = useCallback((again: () => void) => { const m = window.matchMedia(words); m.addEventListener("change", again); return () => m.removeEventListener("change", again); }, [words]);
  return useSyncExternalStore(watch, () => window.matchMedia(words).matches, () => true);
}
