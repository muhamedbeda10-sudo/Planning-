"use client";

import dynamic from "next/dynamic";
import { usePathname, useRouter } from "next/navigation";
import { useEffect, useMemo, useRef, useState, type ReactNode } from "react";
import { FolderKanban, Moon, Newspaper, Route, Scaling, Sun } from "lucide-react";
import { AppShell, Banner, CommandPalette, DataStamp, HadiProvider, IconButton, Sign, SizeDialog, StoryButton, ToastProvider, useNews, WhatsNew, type Command } from "hadi-ui";
import { AskLink } from "@/components/AskLink";
import { api, type DemandFile, type RunRow } from "@/lib/api";
import { planHref, planTitle, weekOf } from "@/lib/format";
import { look } from "@/lib/look";
import { NEWS, SINCE } from "@/lib/news";
import { setSizes, USUAL, useSizes } from "@/lib/sizes";
import { setTheme, useDark } from "@/lib/theme";
import { mayLeave } from "@/lib/leave";
import { SEE_LOG, useAgain, useApi, usePoll } from "@/lib/useApi";
import { FrameContext, type FrameActions } from "./actions";
import { Bell } from "./Bell";
import { Brand, Mark } from "./Brand";
import { isOn, norm, PAGES, STORIES } from "./menu";
import { useRound } from "./Round";

// The application's frame: Hadi's (hadi-ui) with ATC's logo and colours. The menu at the side, the day of the data at the
// start of each page's first line, the search, the story and the bell at its end; on a phone the menu stands at the foot.

const PageStory = dynamic(() => import("./Stories"), { ssr: false });      // read when it is opened
const news = NEWS.map((n) => ({ ...n, href: n.page, sign: PAGES.find((p) => p.href === n.page)?.sign }));

/** Whether the planner answers, whether a plan is being built (asked often while one is), and the builds for the bell. */
function useServer() {
  const [s, setS] = useState<{ down: boolean; running: boolean; runs: RunRow[] | null }>({ down: false, running: false, runs: null });
  const key = (runs: RunRow[] | null) => runs?.map((r) => r.run_id + r.status).join() ?? "";
  usePoll(() => {
    const now = (down: boolean, running: boolean, runs?: RunRow[]) => setS((was) => {
      const same = !runs || (was.runs !== null && key(was.runs) === key(runs));
      return was.down === down && was.running === running && same ? was : { down, running, runs: same ? was.runs : runs };
    });
    api.runStatus().then((r) => now(false, r.running, r.runs), () => now(true, false));
  }, s.running ? 5000 : 15000, true);
  return s;
}

/** "WEEK - 49 PLAN.xlsx" → "Week 49 workbook"; any other name as it is. */
const workbook = (f: DemandFile) => (weekOf(f.name) ? `${weekOf(f.name)} workbook` : f.name);

/** The newest demand workbook, read once for all pages and again on another page or after a build (one may have come in);
 *  undefined while it is not known, null when there is none or it could not be read. */
function useNewestWorkbook(path: string, running: boolean) {
  const { data, error, reload } = useApi("demand", api.demand);
  useAgain(`${path}|${running}`, reload);
  if (!data) return error ? null : undefined;
  return data.reduce<DemandFile | null>((a, f) => (!a || f.received > a.received ? f : a), null);
}

/** What every page stands on: the newest demand workbook and its day; while a plan is being built, that. Its place is kept
 *  while it is read, so the page's first line does not move. */
function Stamp({ newest, running }: { newest: DemandFile | null | undefined; running: boolean }) {
  if (running) return <span role="status" style={{ display: "contents" }}><AskLink href="/new/#build-log" className="hd-stamp" onClick={() => window.dispatchEvent(new Event(SEE_LOG))}><Sign name="machine" /><span><b>Building a plan now</b><small>Open the build</small></span></AskLink></span>;
  if (newest) return <DataStamp date={newest.received.slice(0, 10)} staleAfter={8} href="/new/" sign={<Sign name="files" />}>{workbook(newest)}</DataStamp>;
  return newest === null ? null : <span className="hd-stamp stamp-wait" aria-hidden><Sign name="files" /><span><b>&nbsp;</b><small>&nbsp;</small></span></span>;
}

function Search({ open, onOpen, act }: { open: boolean; onOpen: (open: boolean) => void; act: FrameActions }) {
  const router = useRouter();
  const [asked, setAsked] = useState(false);
  if (open && !asked) setAsked(true);
  const plans = useApi(asked ? "search:plans" : null, api.plans), reload = plans.reload;
  const was = useRef(false);
  useEffect(() => { if (open && !was.current && plans.data) reload(); was.current = open; }, [open, plans.data, reload]);   // opened again: the list of before shows, and is read again behind it
  const commands = useMemo<Command[]>(() => {
    const go = (href: string) => void mayLeave().then((yes) => { if (yes) router.push(href); });
    return [
    ...PAGES.map((p) => ({ id: p.href, group: "Pages", label: p.label, words: p.hint, icon: p.sign, run: () => go(p.href) })),
    ...[...(plans.data ?? [])].sort((a, b) => b.mtime - a.mtime).map((p) => ({ id: p.path, group: "Plans", label: planTitle(p.name), words: `${p.folder} ${p.name}`, icon: <FolderKanban />, run: () => go(planHref(p.path)) })),
    { id: "round", group: "Actions", label: "Weekly round", words: "Drawing, demand, check, accept, nest, cutting files, actual cuts", icon: <Route />, run: act.round },
    { id: "sizes", group: "Actions", label: "Size of text and rows", words: "Larger words, more room", icon: <Scaling />, run: act.sizes },
    { id: "news", group: "Actions", label: "What is new", words: "What came out lately", icon: <Newspaper />, run: act.news },
    ];
  }, [plans.data, router, act]);
  return <CommandPalette open={open} onOpen={onOpen} commands={commands} />;
}

export function Frame({ children }: { children: ReactNode }) {
  const dark = useDark(), sizes = useSizes();
  return (
    <HadiProvider fullPage locale="en-GB" density={sizes.density} textSize={sizes.text} look={look} theme={dark ? "dark" : "light"} link={AskLink}>
      <ToastProvider><Shell dark={dark}>{children}</Shell></ToastProvider>
    </HadiProvider>
  );
}

function Shell({ dark, children }: { dark: boolean; children: ReactNode }) {
  const path = usePathname() ?? "/", at = norm(path);
  const server = useServer(), sizes = useSizes();
  const newest = useNewestWorkbook(path, server.running);
  const [search, setSearch] = useState(false);
  const [sizing, setSizing] = useState(false);
  const [story, setStory] = useState<string | null>(null);      // the page whose story is open: on another page it is over
  const round = useRound(), begin = round.start;
  const { again, window: whatsNew } = useNews({ items: news, since: SINCE });
  const readNews = useRef(again);
  useEffect(() => { readNews.current = again; });
  const act = useMemo<FrameActions>(() => ({ news: () => readNews.current(), sizes: () => setSizing(true), round: begin }), [begin, setSizing]);
  // not over a window: a page picked there would close it, a save in it still running
  const openSearch = (open: boolean) => setSearch(open && !document.querySelector(".hd-dialog:not(.hd-palette)"));
  const here = PAGES.find((p) => isOn(path, p));
  return (
    <FrameContext value={act}>
      <AppShell
        brand={<Brand works={server.running} />} mark={<Mark works={server.running} />} top="corner" menu="narrow" bottomBar
        title={here?.label ?? "Planner"}
        items={PAGES.map((p) => ({ href: p.href, label: p.label, short: p.short, icon: p.sign, group: p.group, current: isOn(path, p) }))}
        start={at === "/new" ? undefined : <Stamp newest={newest} running={server.running} />}      // New plan says its week itself
        onSearch={() => openSearch(true)} searchWords="Page or plan"
        story={(STORIES as readonly string[]).includes(at) ? <StoryButton open={story === at} onOpen={() => setStory(at)} /> : undefined}
        notifications={<Bell path={path} runs={server.runs} />}
        banner={server.down ? <Banner kind="offline">The planner does not answer. What you typed is still on the page; it tries again by itself.</Banner> : undefined}
        foot={<IconButton label={dark ? "Light" : "Dark"} aria-label="Switch between light and dark mode" icon={dark ? <Sun /> : <Moon />} onClick={() => setTheme(dark ? "light" : "dark")} />}
      >
        {children}
      </AppShell>
      {round.bar}
      {story === at && <PageStory path={at} onClose={() => setStory(null)} />}
      <SizeDialog open={sizing} onClose={() => setSizing(false)} value={sizes} usual={USUAL} onChange={setSizes} />
      <WhatsNew {...whatsNew} />
      <Search open={search} onOpen={openSearch} act={act} />
    </FrameContext>
  );
}
