"use client";

import { ClipboardList, Clock, FileDown, FileText, FileWarning, Repeat } from "lucide-react";
import { Button, Menu, type MenuEntry } from "hadi-ui";
import { useToast } from "@/components/Toast";
import { downloadFile, urls, type Plan } from "@/lib/api";

const KNOWN: Record<string, { label: string; icon: React.ReactNode }> = {
  pdf: { label: "The whole plan, PDF", icon: <FileText /> },
  late: { label: "Late units, CSV", icon: <ClipboardList /> },
  backlog_same: { label: "Backlog the workbook lists too, CSV", icon: <Repeat /> },
  stage_times: { label: "How long each step of the build took", icon: <Clock /> },
};

/** The plan's files beside its Excel, those that are there. */
export function Files({ plan }: { plan: Plan }) {
  const toast = useToast();
  const get = (path: string) => () => void downloadFile(urls.download(path), path.split("/").at(-1)!).catch((e: Error) => toast(e.message, true));
  const items: MenuEntry[] = [
    ...(plan.flags_path ? [{ label: "Plan flags, Excel", icon: <FileWarning />, onSelect: get(plan.flags_path) }] : []),
    ...(plan.files ?? []).map((f) => ({ label: KNOWN[f.id]?.label ?? f.name, icon: KNOWN[f.id]?.icon ?? <FileDown />, onSelect: get(f.path) })),
  ];
  return items.length ? <Menu align="end" trigger={<Button icon={<FileDown />} title="The plan's other files">Files</Button>} items={items} /> : null;
}
