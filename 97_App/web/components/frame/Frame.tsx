"use client";

import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { useEffect, useMemo, useRef, useState, type ReactNode } from "react";
import { FolderKanban, Moon, Sun } from "lucide-react";
import { AppShell, Banner, CommandPalette, DataStamp, HadiProvider, IconButton, Sign, ToastProvider, type Command } from "hadi-ui";
import { api, BASE, type DemandFile } from "@/lib/api";
import { planLabel } from "@/lib/format";
import { look } from "@/lib/look";
import { planHref, weekOf } from "@/lib/plan";
import { setTheme, useDark } from "@/lib/theme";
import { SEE_LOG, useApi, usePoll } from "@/lib/useApi";
import { popupOpen } from "@/components/Modal";
import { isOn, PAGES } from "./menu";

// The application's frame: Hadi's (hadi-ui) with ATC's logo and colours. The menu at the side, the day of the data at the
// start of each page's first line, the search at its end; on a phone the menu stands at the foot.

/** The logo, on the light and on the dark ground; it goes home. */
const Home = ({ light, dark }: { light: string; dark: string }) => (
  <Link href="/" className="home-link" aria-label="ATC: home">
    {/* eslint-disable-next-line @next/next/no-img-element */}
    <img src={`${BASE}/brand/${light}`} alt="" className="light-only" />
    {/* eslint-disable-next-line @next/next/no-img-element */}
    <img src={`${BASE}/brand/${dark}`} alt="" className="dark-only" />
  </Link>
);

/** Whether the planner answers, and whether a plan is being built: asked often while one is. */
function useServer() {
  const [s, setS] = useState({ down: false, running: false });
  usePoll(() => {
    const now = (down: boolean, running: boolean) => setS((was) => (was.down === down && was.running === running ? was : { down, running }));
    api.runStatus().then((r) => now(false, r.running), () => now(true, false));
  }, s.running ? 5000 : 15000, true);
  return s;
}

/** "WEEK - 49 PLAN.xlsx" → "Week 49 workbook"; any other name as it is. */
const workbook = (f: DemandFile) => (weekOf(f.name) ? `${weekOf(f.name)} workbook` : f.name);

/** The newest demand workbook, read once for all pages and again on another page or after a build (one may have come in);
 *  undefined while it is not known, null when there is none or it could not be read. */
function useNewestWorkbook(path: string, running: boolean) {
  const { data, error, reload } = useApi("demand", api.demand);
  const seen = useRef(`${path}|${running}`);
  useEffect(() => {
    const now = `${path}|${running}`;
    if (seen.current !== now) { seen.current = now; reload(); }
  }, [path, running, reload]);
  if (!data) return error ? null : undefined;
  return data.reduce<DemandFile | null>((a, f) => (!a || f.received > a.received ? f : a), null);
}

/** What every page stands on: the newest demand workbook and its day; while a plan is being built, that. Its place is kept
 *  while it is read, so the page's first line does not move. */
function Stamp({ newest, running }: { newest: DemandFile | null | undefined; running: boolean }) {
  if (running) return <span role="status" className="contents"><Link href="/new/#build-log" className="hd-stamp" onClick={() => window.dispatchEvent(new Event(SEE_LOG))}><Sign name="machine" /><span><b>Building a plan now</b><small>Open the build</small></span></Link></span>;
  if (newest) return <DataStamp date={newest.received.slice(0, 10)} staleAfter={8} href="/new/" sign={<Sign name="files" />}>{workbook(newest)}</DataStamp>;
  return newest === null ? null : <span className="hd-stamp stamp-wait" aria-hidden><Sign name="files" /><span><b>&nbsp;</b><small>&nbsp;</small></span></span>;
}

function Search({ open, onOpen }: { open: boolean; onOpen: (open: boolean) => void }) {
  const router = useRouter();
  const [asked, setAsked] = useState(false);
  if (open && !asked) setAsked(true);
  const plans = useApi(asked ? "search:plans" : null, api.plans), reload = plans.reload;
  const was = useRef(false);
  useEffect(() => { if (open && !was.current && plans.data) reload(); was.current = open; }, [open, plans.data, reload]);   // opened again: the list of before shows, and is read again behind it
  const commands = useMemo<Command[]>(() => [
    ...PAGES.map((p) => ({ id: p.href, group: "Pages", label: p.label, words: p.hint, icon: p.sign, run: () => router.push(p.href) })),
    ...[...(plans.data ?? [])].sort((a, b) => b.mtime - a.mtime).map((p) => ({ id: p.path, group: "Plans", label: planLabel(p.name), words: `${p.folder} ${p.name}`, icon: <FolderKanban />, run: () => router.push(planHref(p.path)) })),
  ], [plans.data, router]);
  return <CommandPalette open={open} onOpen={onOpen} commands={commands} />;
}

export function Frame({ children }: { children: ReactNode }) {
  const path = usePathname() ?? "/";
  const dark = useDark();
  const server = useServer();
  const newest = useNewestWorkbook(path, server.running);
  const [search, setSearch] = useState(false);
  // not over a window, of the kit of before or the library's: a page picked there would close it, a save in it still running
  const openSearch = (open: boolean) => setSearch(open && !popupOpen() && !document.querySelector(".hd-dialog:not(.hd-palette)"));
  const here = PAGES.find((p) => isOn(path, p));
  return (
    <HadiProvider fullPage locale="en-GB" density="compact" look={look} theme={dark ? "dark" : "light"} link={Link}>
      <ToastProvider>
        <AppShell
          brand={<Home light="atc-logo-horizontal.svg" dark="atc-logo-horizontal-white.svg" />} mark={<Home light="atc-mark.svg" dark="atc_white.svg" />} top="corner" menu="narrow" bottomBar
          title={here?.label ?? "Planner"}
          items={PAGES.map((p) => ({ href: p.href, label: p.label, short: p.short, icon: p.sign, group: p.group, current: isOn(path, p) }))}
          start={<Stamp newest={newest} running={server.running} />}
          onSearch={() => openSearch(true)} searchWords="Page or plan"
          banner={server.down ? <Banner kind="offline">The planner does not answer. What you typed is still on the page; it tries again by itself.</Banner> : undefined}
          foot={<IconButton label={dark ? "Light" : "Dark"} aria-label="Switch between light and dark mode" icon={dark ? <Sun /> : <Moon />} onClick={() => setTheme(dark ? "light" : "dark")} />}
        >
          {children}
        </AppShell>
        <Search open={search} onOpen={openSearch} />
      </ToastProvider>
    </HadiProvider>
  );
}
