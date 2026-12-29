"use client";

import { useCallback, useEffect, useRef, useState, useSyncExternalStore } from "react";
import { nextWorkDay } from "@/lib/format";

export interface Loaded<T> {
  data: T | null;
  error: string | null;
  loading: boolean;
  reload: () => void;
}

/** Load once (and again whenever `key` changes); `reload()` fetches again and
 *  keeps the old data on screen meanwhile. A null key loads nothing. */
export function useApi<T>(key: string | null, load: () => Promise<T>): Loaded<T> {
  const [state, setState] = useState<{ key: string | null; data: T | null; error: string | null; loading: boolean }>({
    key, data: null, error: null, loading: key !== null,
  });
  const [tick, setTick] = useState(0);
  const loadRef = useRef(load);
  useEffect(() => { loadRef.current = load; });

  // a new key: forget the old data at once (adjusted during render)
  if (state.key !== key) setState({ key, data: null, error: null, loading: key !== null });

  useEffect(() => {
    if (key === null) return;
    let live = true;
    loadRef.current().then(
      (data) => { if (live) setState({ key, data, error: null, loading: false }); },
      (e: unknown) => { if (live) setState((s) => ({ ...s, key, error: e instanceof Error ? e.message : String(e), loading: false })); },
    );
    return () => { live = false; };
  }, [key, tick]);

  const reload = useCallback(() => {
    setState((s) => ({ ...s, loading: s.key !== null }));
    setTick((t) => t + 1);
  }, []);
  useEffect(() => {
    const on = (e: Event) => { if (key !== null && (e as CustomEvent<string>).detail === key) reload(); };
    window.addEventListener(CHANGED, on);
    return () => window.removeEventListener(CHANGED, on);
  }, [key, reload]);
  return { data: state.data, error: state.error, loading: state.loading, reload };
}

const CHANGED = "planner:changed";
/** What stands under `key` was changed: everything on the page that shows it asks again (the picker and the frame's day of the data). */
export const changed = (key: string) => window.dispatchEvent(new CustomEvent(CHANGED, { detail: key }));

/** Run `fn` every `ms` while `on`; the first call right away. */
export function usePoll(fn: () => void, ms: number, on: boolean) {
  const ref = useRef(fn);
  useEffect(() => { ref.current = fn; });
  useEffect(() => {
    if (!on) return;
    ref.current();
    const t = window.setInterval(() => ref.current(), ms);
    return () => window.clearInterval(t);
  }, [ms, on]);
}

/** A value kept in localStorage (a per-browser convenience; never required). */
export function useStored<T>(name: string, initial: T): [T, (v: T) => void] {
  const [v, setV] = useState<T>(initial);
  useEffect(() => {
    try {
      const s = localStorage.getItem(name);
      // eslint-disable-next-line react-hooks/set-state-in-effect -- read once after mount (no SSR access to storage)
      if (s !== null) setV(JSON.parse(s) as T);
    } catch { /* storage blocked */ }
  }, [name]);
  const set = useCallback((x: T) => {
    setV(x);
    try { localStorage.setItem(name, JSON.stringify(x)); } catch { /* storage blocked */ }
  }, [name]);
  return [v, set];
}

const noSubscribe = () => () => {};
/** The next working day in this browser ("" while prerendering, so the static
 *  page never bakes in the build date). */
export function useNextWorkDay(): string {
  return useSyncExternalStore(noSubscribe, () => nextWorkDay(), () => "");
}