"use client";

import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { useEffect, useMemo, useState, type ReactNode } from "react";
import { FolderKanban, Moon, Sun } from "lucide-react";
import { AppShell, Banner, CommandPalette, DataStamp, HadiProvider, IconButton, Sign, ToastProvider, type Command } from "hadi-ui";
import { api, BASE, type DemandFile } from "@/lib/api";
import { planLabel } from "@/lib/format";
import { look } from "@/lib/look";
import { planHref } from "@/lib/plan";
import { setTheme, useDark } from "@/lib/theme";
import { useApi, usePoll } from "@/lib/useApi";
import { popupOpen } from "@/components/Modal";
import { Old } from "./Old";
import { isOn, PAGES } from "./menu";

// The application's frame: Hadi's (hadi-ui) with ATC's logo and colours. The menu at the side, the day of the data at the
// start of each page's first line, the search at its end; on a phone the menu stands at the foot.

const Brand = () => (
  <Link href="/" className="home-link" aria-label="ATC: home">
    {/* eslint-disable-next-line @next/next/no-img-element */}
    <img src={`${BASE}/brand/atc-logo-horizontal.svg`} alt="" height={26} className="light-only" />
    {/* eslint-disable-next-line @next/next/no-img-element */}
    <img src={`${BASE}/brand/atc-logo-horizontal-white.svg`} alt="" height={26} className="dark-only" />
  </Link>
);
const Mark = () => (
  <Link href="/" className="home-link" aria-label="ATC: home">
    {/* eslint-disable-next-line @next/next/no-img-element */}
    <img src={`${BASE}/brand/atc-mark.svg`} alt="" height={26} className="light-only" />
    {/* eslint-disable-next-line @next/next/no-img-element */}
    <img src={`${BASE}/brand/atc_white.svg`} alt="" height={26} className="dark-only" />
  </Link>
);

/** Whether the planner answers, and whether a plan is being built: asked often while one is. */
function useServer() {
  const [s, setS] = useState({ down: false, running: false });
  usePoll(() => {
    api.runStatus().then((r) => setS({ down: false, running: r.running }), () => setS({ down: true, running: false }));
  }, s.running ? 5000 : 15000, true);
  return s;
}

/** "WEEK - 49 PLAN.xlsx" → "Week 49 workbook"; any other name as it is. */
const workbook = (f: DemandFile) => { const w = /week\W*(\d+)/i.exec(f.name)?.[1]; return w ? `Week ${w} workbook` : f.name; };

/** What every page stands on: the newest demand workbook and its day; while a plan is being built, that. Its place is kept
 *  while it is read, so the page's first line does not move. */
function Stamp({ running }: { running: boolean }) {
  const path = usePathname();
  const { data, error, reload } = useApi("demand", api.demand);
  useEffect(() => { reload(); }, [path, running, reload]);   // a workbook may have come in meanwhile: what is shown stays until then
  const newest = data?.reduce<DemandFile | null>((a, f) => (!a || f.received > a.received ? f : a), null);
  if (running) return <span role="status" className="contents"><Link href="/new/" className="hd-stamp"><Sign name="machine" /><span><b>Building a plan now</b><small>Open the build</small></span></Link></span>;
  if (newest) return <DataStamp date={newest.received.slice(0, 10)} staleAfter={8} href="/new/" sign={<Sign name="files" />}>{workbook(newest)}</DataStamp>;
  return data || error ? null : <span className="hd-stamp stamp-wait" aria-hidden><Sign name="files" /><span><b>&nbsp;</b><small>&nbsp;</small></span></span>;
}

function Search({ open, onOpen }: { open: boolean; onOpen: (open: boolean) => void }) {
  const router = useRouter();
  const plans = useApi(open ? "search:plans" : null, api.plans);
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
  const [search, setSearch] = useState(false);
  // not over a window of the kit of before: a page picked there would close it, a save in it still running
  const openSearch = (open: boolean) => setSearch(open && !popupOpen());
  const here = PAGES.find((p) => isOn(path, p));
  return (
    <HadiProvider fullPage locale="en-GB" density="compact" look={look} theme={dark ? "dark" : "light"} link={Link}>
      <ToastProvider>
        <AppShell
          brand={<Brand />} mark={<Mark />} top="corner" menu="narrow" bottomBar
          title={here?.label ?? "Planner"}
          items={PAGES.map((p) => ({ href: p.href, label: p.label, short: p.short, icon: p.sign, group: p.group, current: isOn(path, p) }))}
          start={<Stamp running={server.running} />}
          onSearch={() => openSearch(true)} searchWords="Page or plan"
          banner={server.down ? <Banner kind="offline">The planner does not answer. What you typed is still on the page; it tries again by itself.</Banner> : undefined}
          foot={<IconButton label={dark ? "Light" : "Dark"} aria-label="Switch between light and dark mode" icon={dark ? <Sun /> : <Moon />} onClick={() => setTheme(dark ? "light" : "dark")} />}
        >
          <Old>{children}</Old>
        </AppShell>
        <Search open={search} onOpen={openSearch} />
      </ToastProvider>
    </HadiProvider>
  );
}
