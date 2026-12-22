"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { useEffect, useRef, useState } from "react";
import { ArrowLeftToLine, Database, FlaskConical, FolderKanban, Library, Menu, PlusCircle, Settings, X, type LucideIcon } from "lucide-react";
import { ThemeToggle } from "@/components/ThemeToggle";
import { trapTab } from "@/components/Modal";
import { api, BASE } from "@/lib/api";
import { useApi, usePoll } from "@/lib/useApi";

// The app's frame (Production-Control components/AppNav): a dark sidebar that
// rests as a strip of icons and opens over the page while the pointer is on
// it, a white top bar with where you are and the build state, and below a
// laptop a drawer in place of the sidebar. The sidebar sits on the left
// (inline-start).

/** also: the routes under another path that light the entry too (a plan, opened from Plans) */
interface NavItem { href: string; label: string; icon: LucideIcon; hint: string; also?: string }
const GROUPS: { label: string; items: NavItem[] }[] = [
  {
    label: "Planning",
    items: [
      { href: "/", label: "Plans", icon: FolderKanban, hint: "The latest plan in figures and every plan", also: "/plans/" },
      { href: "/new/", label: "New plan", icon: PlusCircle, hint: "Build a plan from the week's plan" },
      { href: "/nesting-lab/", label: "Nesting lab", icon: FlaskConical, hint: "Try sheet layouts for a model and compare them" },
    ],
  },
  {
    label: "Data",
    items: [
      { href: "/library/", label: "Library", icon: Library, hint: "Library tables (CSV)" },
      { href: "/database/", label: "Database", icon: Database, hint: "Sync and change history" },
    ],
  },
  { label: "System", items: [{ href: "/settings/", label: "Settings", icon: Settings, hint: "Version, paths and appearance" }] },
];
const ALL = GROUPS.flatMap((g) => g.items);

const norm = (p: string) => (p.length > 1 ? p.replace(/\/+$/, "") : p) || "/";
function useActive() {
  const path = norm(usePathname() ?? "/");
  const under = (href: string) => (norm(href) === "/" ? path === "/" : path === norm(href) || path.startsWith(norm(href) + "/"));
  return (it: Pick<NavItem, "href" | "also">) => under(it.href) || (!!it.also && under(it.also));
}

/** D084 one app: back to Production-Control (the site root) when the planning pages are served inside it (the app
 *  server says so in /api/ping: a proxy took the /planning prefix off). Hidden when the planning app runs on its
 *  own (Start_App), where the root is this app itself. */
function MainAppLink({ onPick }: { onPick?: () => void }) {
  const ping = useApi("ping", api.ping);
  if (!BASE || !ping.data?.main_app) return null;
  return (
    <ul className="side-list">
      <li>
        {/* eslint-disable-next-line @next/next/no-html-link-for-pages -- the site root is Production-Control, outside this app's /planning base */}
        <a href="/" className="side-item" title="Production Control" onClick={onPick}>
          <ArrowLeftToLine size={18} className="side-icon" aria-hidden />
          <span className="side-text">Production Control</span>
        </a>
      </li>
    </ul>
  );
}

function NavList({ onPick }: { onPick?: () => void }) {
  const isOn = useActive();
  return (
    <>
      <MainAppLink onPick={onPick} />
      {GROUPS.map((g) => (
        <div key={g.label}>
          <p className="side-label">{g.label}</p>
          <ul className="side-list">
            {g.items.map((it) => {
              const on = isOn(it);
              return (
                <li key={it.href}>
                  <Link href={it.href} className={`side-item ${on ? "side-item-on" : ""}`} aria-current={on ? "page" : undefined} title={it.label} onClick={onPick}>
                    <it.icon size={18} className="side-icon" aria-hidden />
                    <span className="side-text">{it.label}</span>
                  </Link>
                </li>
              );
            })}
          </ul>
        </div>
      ))}
    </>
  );
}

/** The build / server state in the top bar: a dot and a word. */
function BuildState() {
  const [s, setS] = useState<{ server: boolean | null; running: boolean }>({ server: null, running: false });
  usePoll(() => {
    api.runStatus().then((r) => setS({ server: true, running: r.running }), () => setS({ server: false, running: false }));
  }, s.running ? 5000 : 15000, true);
  if (s.server === null) return null;
  if (!s.server) return <span className="top-status bad" role="status"><span className="dot" />Server not running</span>;
  if (s.running) return <Link href="/new/" className="top-status on" role="status"><span className="dot" />Building a plan now</Link>;
  return <span className="top-status ok" role="status" title="Local server is running (127.0.0.1:8765)"><span className="dot" />Connected</span>;
}

export function AppNav() {
  const isOn = useActive();
  const ping = useApi("ping", api.ping);
  const inMain = !!(BASE && ping.data?.main_app);     // D088 inside Production-Control: its brand, not a second one
  const here = ALL.find((i) => isOn(i));
  const [peek, setPeek] = useState(false);
  const [drawer, setDrawer] = useState(false);
  const timer = useRef<number | null>(null);
  const drawerRef = useRef<HTMLDivElement>(null);
  const peekSoon = (open: boolean, ms: number) => {
    if (timer.current !== null) window.clearTimeout(timer.current);
    timer.current = window.setTimeout(() => setPeek(open), ms);
  };
  useEffect(() => () => { if (timer.current !== null) window.clearTimeout(timer.current); }, []);

  // the drawer is a dialog: Esc closes it, Tab stays in it
  useEffect(() => {
    if (!drawer) return;
    const before = document.activeElement as HTMLElement | null;
    drawerRef.current?.querySelector<HTMLElement>("button")?.focus();
    const onKey = (e: KeyboardEvent) => { if (e.key === "Escape") setDrawer(false); trapTab(e, drawerRef.current); };
    document.addEventListener("keydown", onKey);
    return () => { document.removeEventListener("keydown", onKey); before?.focus?.(); };
  }, [drawer]);

  return (
    <>
      <aside
        className="app-side"
        aria-label="Main navigation"
        data-open={peek || undefined}
        onPointerEnter={(e) => { if (e.pointerType === "mouse") peekSoon(true, 120); }}
        onPointerLeave={(e) => { if (e.pointerType === "mouse") peekSoon(false, 200); }}
        onFocus={(e) => { if (e.target.matches(":focus-visible")) setPeek(true); }}
        onBlur={(e) => { if (!e.currentTarget.contains(e.relatedTarget as Node | null)) setPeek(false); }}
      >
        {inMain ? (
          <Link href="/" className="side-brand" aria-label="Planning — Home">
            <FolderKanban size={18} className="side-icon text-[var(--nav-active)]" aria-hidden />
            <span className="side-text font-bold text-[var(--nav-fg)]">Planning</span>
          </Link>
        ) : (
          <Link href="/" className="side-brand" aria-label="ATC — Home">
            {/* eslint-disable-next-line @next/next/no-img-element */}
            <img src={`${BASE}/brand/atc-logo-horizontal-white.svg`} alt="ATC — Arabian Transformers Co." className="side-logo-full" />
            {/* eslint-disable-next-line @next/next/no-img-element */}
            <img src={`${BASE}/brand/atc_white.svg`} alt="" aria-hidden className="side-logo-mark" />
          </Link>
        )}
        <nav className="side-nav" aria-label="Pages"><NavList onPick={() => setPeek(false)} /></nav>
        <div className="side-foot">
          <div className="side-item !h-9 !cursor-default" title="Cutting planning · Transformers (TX)">
            <span className="side-icon inline-grid place-items-center w-[18px] text-[10px] font-extrabold text-[var(--nav-active)]">TX</span>
            <span className="side-text text-xs">Cutting planning · Transformers</span>
          </div>
        </div>
      </aside>

      <header className="app-top">
        <button type="button" onClick={() => setDrawer(true)} aria-label="Open menu" aria-expanded={drawer} className="top-icon top-menu">
          <Menu size={20} aria-hidden />
        </button>
        {/* the page's name, until the page's own bar moves up into the slot (components/LiftedBar) and takes its
            place: the sidebar's lit link then says where you are — Production-Control rule */}
        <div className="top-crumb">
          <b>{here?.label ?? "—"}</b>
        </div>
        <div id="top-slot" className="top-slot" />
        <div className="ms-auto flex items-center gap-2 shrink-0">
          <BuildState />
          <ThemeToggle />
        </div>
      </header>

      {drawer && (
        <div className="drawer lg:hidden" role="dialog" aria-modal="true" aria-label="Menu">
          <button type="button" className="drawer-scrim" aria-label="Close" tabIndex={-1} onClick={() => setDrawer(false)} />
          <div ref={drawerRef} className="drawer-panel">
            <div className="flex items-center justify-between h-12 px-2">
              {/* eslint-disable-next-line @next/next/no-img-element */}
              <img src={`${BASE}/brand/atc-logo-horizontal-white.svg`} alt="ATC" className="h-5 w-auto" />
              <button type="button" className="top-icon !text-[var(--nav-fg)]" aria-label="Close menu" onClick={() => setDrawer(false)}><X size={18} aria-hidden /></button>
            </div>
            <nav className="overflow-y-auto" aria-label="Pages"><NavList onPick={() => setDrawer(false)} /></nav>
          </div>
        </div>
      )}
    </>
  );
}
