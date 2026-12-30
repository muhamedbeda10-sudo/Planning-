"use client";

import { useCallback, useEffect, useRef, useState, useSyncExternalStore } from "react";
import { nextWorkDay } from "@/lib/format";

export interface Loaded<T> {
  data: T | null;
  error: string | null;
  loading: boolean;
  reload: () => void;
}

/** What is being asked right now, by key: two parts of a page that open together and read the same thing ask once. */
const asked = new Map<string, Promise<unknown>>();
const once = <T>(key: string, load: () => Promise<T>) => {
  const going = asked.get(key) as Promise<T> | undefined;
  if (going) return going;
  const p = load();
  asked.set(key, p);
  const done = () => { if (asked.get(key) === p) asked.delete(key); };
  p.then(done, done);
  return p;
};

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
    // asked again (reload) is always a new request: the one on its way may be older than what was just saved
    (tick ? loadRef.current() : once(key, () => loadRef.current())).then(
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

/** The log of the build is asked for from outside its page (the frame's "Open the build"); New plan opens it. */
export const SEE_LOG = "planner:see-log";

/** Asks again when `mark` changes; the first one known (null: not known yet) is what was read already. */
export function useAgain(mark: string | null, reload: () => void) {
  const seen = useRef<string | null>(null);
  useEffect(() => {
    if (mark === null) return;
    if (seen.current !== null && seen.current !== mark) reload();
    seen.current = mark;
  }, [mark, reload]);
}

/** Run `fn` every `ms` while `on`; the first call right away, or not (`now`: false, where it was just read). */
export function usePoll(fn: () => void, ms: number, on: boolean, now = true) {
  const ref = useRef(fn);
  useEffect(() => { ref.current = fn; });
  useEffect(() => {
    if (!on) return;
    if (now) ref.current();
    const t = window.setInterval(() => ref.current(), ms);
    return () => window.clearInterval(t);
  }, [ms, on, now]);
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