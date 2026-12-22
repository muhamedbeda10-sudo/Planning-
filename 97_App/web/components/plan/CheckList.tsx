"use client";

import { CircleCheck, CircleX, ClipboardCheck, Download } from "lucide-react";
import { urls, type Plan } from "@/lib/api";
import { EmptyState } from "@/components/primitives";
import { Badge } from "@/components/Badge";

/** The plan's release check (release_check.txt), item by item, the failures first: the body of the dialog the
 *  plan's release badge opens (components/plan/PlanView). */
export function CheckList({ plan }: { plan: Plan }) {
  const c = plan.check;
  if (!c.total) return <EmptyState icon={ClipboardCheck} title="No check file for this plan" hint="This plan was built without a release_check.txt next to it." />;
  const items = [...c.items].sort((a, b) => (a.status === b.status ? a.n - b.n : a.status === "FAIL" ? -1 : 1));
  return (
    <div className="space-y-3">
      <ol className="divide-y border rounded-lg overflow-hidden" dir="ltr">
        {items.map((i) => (
          <li key={i.n} className={`flex gap-3 px-3 py-2.5 ${i.status === "FAIL" ? "bg-[color-mix(in_srgb,var(--bad-bg)_55%,transparent)]" : ""}`}>
            {i.status === "PASS" ? <CircleCheck size={17} className="text-ok-fg shrink-0 mt-0.5" aria-label="PASS" /> : <CircleX size={17} className="text-bad-fg shrink-0 mt-0.5" aria-label="FAIL" />}
            <div className="min-w-0 flex-1">
              <div className="text-sm"><b className="tabnum me-1.5">{i.n}.</b>{i.text}</div>
              {i.detail.length > 0 && <pre className="mt-1.5 text-xs text-muted whitespace-pre-wrap break-words code">{i.detail.join("\n")}</pre>}
            </div>
            <Badge tone={i.status === "PASS" ? "success" : "danger"} className="shrink-0">{i.status}</Badge>
          </li>
        ))}
      </ol>
      {plan.check_path && <a className="btn btn-secondary btn-sm" href={urls.download(plan.check_path)} download><Download size={14} aria-hidden />Check file</a>}
    </div>
  );
}
