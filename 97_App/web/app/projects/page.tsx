"use client";

import { Suspense, useEffect, useRef, useState } from "react";
import { useRouter, useSearchParams } from "next/navigation";
import { ArrowLeft } from "lucide-react";
import { Beside, DataTable, Empty, Fold, Loading, Notice, PageBar, PageHead, SidePanel, Status, Button, type Column } from "hadi-ui";
import { Page } from "hadi-ui/templates";
import { useToast } from "@/components/Toast";
import { LinkButton, useTable } from "@/components/pages/bits";
import { Project } from "@/components/pages/projects/Project";
import { useUpload, type Kept } from "@/components/pages/projects/Upload";
import { projects } from "@/lib/api";
import { mayLeave } from "@/lib/leave";
import { PLAN_NOTE, planReads, waits, type Project as Row } from "@/lib/projects";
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
  const rows = list.data?.projects ?? [];
  const at = (m: string, v: number, whole = full) => router.replace(href(m, v, whole), { scroll: false });
  const open = (m: string) => { const p = rows.find((r) => r.model === m); if (p) at(p.model, p.latest.version); };
  const close = () => router.replace("/projects/", { scroll: false });
  const kept = (k: Kept) => {
    if (k.same) toast(`This is the drawing of version ${k.version} already`);
    list.reload();
    void mayLeave().then((yes) => { if (yes) at(k.model, k.version); });
  };
  usePoll(list.reload, 5000, !!list.data?.reading, false);
  const upload = useUpload(list.data?.reading, kept);

  // an address that names a project without its version gets the version that was opened
  const listed = rows.find((r) => r.model === model)?.latest.version;
  const fill = useRef(at);
  useEffect(() => { fill.current = at; });
  useEffect(() => { if (model && !version && listed) fill.current(model, listed); }, [model, version, listed]);

  const project = model && (version || (!listed && (list.data || list.error))) ? { model, version } : null;      // not read twice: the version comes first
  const shownProject = (children: Parameters<typeof Project>[0]["children"]) => project && (
    <Project key={`${project.model}:${project.version}`} model={project.model} version={project.version} onVersion={(v) => { list.reload(); at(project.model, v); }} onChanged={list.reload}>{children}</Project>
  );

  if (full && project) {
    return (
      <Page>
        <PageHead named title={project.model} />
        <PageBar label="Project: back to the list, upload" actions={<><LinkButton quiet icon={<ArrowLeft />} href="/projects/">All projects</LinkButton>{upload.button}</>} />
        {upload.status}
        {shownProject(({ sub, body, actions }) => (
          <div className="hd-stack">
            <p className="hd-muted">{sub}</p>
            {body}
            {actions && <div className="hd-savebar" role="region" aria-label="Confirm the list">{actions}</div>}
          </div>
        ))}
      </Page>
    );
  }

  const reads = !!list.data?.plan_reads;
  const columns: Column<Row>[] = [
    { id: "model", header: "Project", pinned: true, width: 160, value: (r) => r.model, cell: (r) => <b className="pg-nowrap">{r.model}</b> },
    { id: "file", header: "Drawing", width: 150, value: (r) => `${r.file} ${r.latest.version}`, cell: (r) => <span className="pg-wrap">{r.file} <span className="hd-muted">· version {r.latest.version}</span></span> },
    { id: "parts", header: "Parts read", kind: "number", width: 90, value: (r) => r.latest.parts },
    { id: "waits", header: "Waits for", width: 130, value: (r) => waits(r.latest).text, cell: (r) => <Status tone={waits(r.latest).tone}>{waits(r.latest).text}</Status> },
    { id: "reads", header: "Plan reads", width: 115, value: (r) => planReads(reads, r.use) },
  ];
  return (
    <Page>
      <PageHead title="Projects" />
      <PageBar label="Projects: upload" actions={upload.button} />
      {upload.status}
      {list.error && !!list.data && <Notice tone="warning" action={<Button onClick={list.reload}>Try again</Button>}>The projects could not be read again, so this list may be out of date: {list.error}</Notice>}
      {list.data && !rows.length && !project ? (
        <Empty title="No project yet">Press Upload drawing and pick the combined drawing of a project: a DXF or DWG file, up to 30 MB. The app reads it and keeps it.</Empty>
      ) : (
        <Beside name="projects" width={660} panel={shownProject(({ sub, body, actions, dirty }) => (
          <SidePanel panelKey={`${project!.model}:${project!.version}`} title={project!.model} sub={sub} actions={actions} dirty={dirty}
            full={project!.version ? href(project!.model, project!.version, true) : undefined} onClose={close}
            steps={shown.length > 1 ? { keys: shown, now: project!.model, onGo: open } : undefined}>
            {body}
          </SidePanel>
        ))}>
          {!reads && (!list.data || rows.length > 0) && <p className="hd-muted">{PLAN_NOTE}</p>}      {/* there while the list is read, so the table does not move */}
          <DataTable name="projects-list" {...table} label="Projects" noun={{ one: "project", other: "projects" }} rows={rows} columns={columns} rowKey={(r) => r.model} phone="cards"
            openKey={model} onOpen={(r) => open(r.model)} onShown={setShown} loading={!list.data && list.loading}
            error={list.error && !list.data ? { title: "The projects could not be read", body: list.error, onRetry: list.reload } : undefined}
            empty={<Empty title="No project yet">Press Upload drawing.</Empty>} />
          {!!list.data?.without.length && <Fold title="Models that need a drawing" count={list.data.without.length}><p className="hd-muted">Until it is uploaded they are planned from the old data.</p><p className="pg-wrap">{list.data.without.join(" · ")}</p></Fold>}
        </Beside>
      )}
    </Page>
  );
}

export default function ProjectsPage() {
  return <Suspense fallback={<Page><PageHead title="Projects" /><Loading rows={6} label="Reading the projects" /></Page>}><Projects /></Suspense>;
}
