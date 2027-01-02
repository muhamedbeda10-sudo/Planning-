"use client";

import { Suspense, useEffect, useRef, useState } from "react";
import { useRouter, useSearchParams } from "next/navigation";
import { ArrowLeft } from "lucide-react";
import { Beside, DataTable, Empty, Loading, Notice, PageBar, PageHead, SidePanel, Status, Button, type Column } from "hadi-ui";
import { Page } from "hadi-ui/templates";
import { useToast } from "@/components/Toast";
import { LinkButton, useTable } from "@/components/pages/bits";
import { Part } from "@/components/pages/PartSign";
import { Counts } from "@/components/pages/projects/Counts";
import { Project } from "@/components/pages/projects/Project";
import { useUpload, type Kept } from "@/components/pages/projects/Upload";
import { projects } from "@/lib/api";
import { mayLeave } from "@/lib/leave";
import { planReads, waits, type Project as Row } from "@/lib/projects";
import { useApi, usePoll } from "@/lib/useApi";

// Projects: a model's combined drawing, uploaded once, is kept. The list of them; a project opens beside it (?model=&version=)
// and, enlarged, as a page of its own (&full=1).

const href = (model: string, version: number, full?: boolean) => `/projects/?model=${model}&version=${version}${full ? "&full=1" : ""}`;

function Projects() {
  const router = useRouter(), toast = useToast();
  const sp = useSearchParams();
  const model = sp.get("model"), version = Number(sp.get("version")) || null, full = !!sp.get("full");
  const list = useApi("projects", projects.list);
  const table = useTable();
  const [shown, setShown] = useState<string[]>([]);
  const [again, setAgain] = useState(0);      // a file of counts was applied: the open project is read again
  const rows = list.data?.projects ?? [], waiting = rows.filter((r) => !r.latest.confirmed).length;
  const at = (m: string, v: number, whole = full) => router.replace(href(m, v, whole), { scroll: false });
  const open = (m: string) => { const p = rows.find((r) => r.model === m); if (p) at(p.model, p.latest.version); };
  const close = () => router.replace("/projects/", { scroll: false });
  const kept = (k: Kept) => {
    if (k.same) toast(`This is the drawing of version ${k.version} already`);
    list.reload();
    void mayLeave().then((yes) => { if (yes) at(k.model, k.version); });
  };
  usePoll(list.reload, 5000, !!list.data?.reading, false);
  const upload = useUpload(list.data?.reading, kept, list.reload);

  // an address that names a project without its version gets the version that was opened
  const listed = rows.find((r) => r.model === model)?.latest.version;
  const fill = useRef(at);
  useEffect(() => { fill.current = at; });
  useEffect(() => { if (model && !version && listed) fill.current(model, listed); }, [model, version, listed]);

  const project = model && (version || (!listed && (list.data || list.error))) ? { model, version } : null;      // not read twice: the version comes first
  const shownProject = (children: Parameters<typeof Project>[0]["children"]) => project && (
    <Project key={`${project.model}:${project.version}:${again}`} model={project.model} version={project.version} onVersion={(v) => { list.reload(); at(project.model, v); }} onChanged={list.reload}>{children}</Project>
  );

  if (full && project) {
    return (
      <Page>
        <PageHead title={project.model} />
        {shownProject(({ sub, body, actions }) => (
          <>
            <PageBar label="Project: back to the list, upload" views={<><LinkButton quiet icon={<ArrowLeft />} href="/projects/">All projects</LinkButton><span className="pg-project-name"><b>{project.model}</b><span className="hd-muted">{sub}</span></span></>} actions={upload.button} />
            {upload.status}
            {body}
            {actions && <div className="hd-savebar" role="region" aria-label="Confirm the list">{actions}</div>}
          </>
        ))}
      </Page>
    );
  }

  const columns: Column<Row>[] = [
    { id: "model", header: "Project", pinned: true, width: 160, value: (r) => r.model, cell: (r) => <b className="pg-nowrap">{r.model}</b> },
    { id: "file", header: "Drawing", width: 150, value: (r) => `${r.file} ${r.latest.version}`, cell: (r) => <span className="pg-wrap">{r.file} <span className="hd-muted">· version {r.latest.version}</span></span> },
    { id: "parts", header: "Parts read", kind: "number", width: 90, value: (r) => r.latest.parts },
    { id: "waits", header: "Waits for", width: 130, value: (r) => waits(r.latest).text, cell: (r) => <Status tone={waits(r.latest).tone}>{waits(r.latest).text}</Status> },
    { id: "reads", header: "Plan reads", width: 115, value: (r) => planReads(r.use) },
  ];
  return (
    <Page>
      <PageHead title="Projects" />
      <PageBar label="Projects: upload" actions={upload.button} />
      {upload.status}
      {list.error && !!list.data && <Notice tone="warning" action={<Button onClick={list.reload}>Try again</Button>}>The projects could not be read again, so this list may be out of date: {list.error}</Notice>}
      {waiting > 0 && <Counts waiting={waiting} disabled={upload.busy} onApplied={() => { list.reload(); void mayLeave().then((yes) => { if (yes) setAgain((n) => n + 1); }); }} />}
      {list.data && !rows.length && !project ? (
        <Empty title="No project yet">Press Upload drawings and pick the combined drawing of a project, or of several at once: DXF or DWG files, up to 30 MB each. The app reads them and keeps them.</Empty>
      ) : (
        <Beside name="projects" width={660} panel={shownProject(({ sub, body, actions, dirty }) => (
          <SidePanel panelKey={`${project!.model}:${project!.version}`} title={project!.model} sub={sub} actions={actions} dirty={dirty}
            full={project!.version ? href(project!.model, project!.version, true) : undefined} onClose={close}
            steps={shown.length > 1 ? { keys: shown, now: project!.model, onGo: open } : undefined}>
            {body}
          </SidePanel>
        ))}>
          <DataTable name="projects-list" {...table} label="Projects" noun={{ one: "project", other: "projects" }} rows={rows} columns={columns} rowKey={(r) => r.model} phone="cards"
            openKey={model} onOpen={(r) => open(r.model)} onShown={setShown} loading={!list.data && list.loading}
            error={list.error && !list.data ? { title: "The projects could not be read", body: list.error, onRetry: list.reload } : undefined}
            empty={<Empty title="No project yet">Press Upload drawings.</Empty>} />
          {!!list.data?.without.length && <Part className="pg-after" sign="transformer" hue={1} title={`Models that need a drawing (${list.data.without.length})`} note="Until it is uploaded they are planned from the old data"><ul className="pg-models">{list.data.without.map((m) => <li key={m}>{m}</li>)}</ul></Part>}
        </Beside>
      )}
    </Page>
  );
}

export default function ProjectsPage() {
  return <Suspense fallback={<Page><PageHead title="Projects" /><Loading rows={6} label="Reading the projects" /></Page>}><Projects /></Suspense>;
}
