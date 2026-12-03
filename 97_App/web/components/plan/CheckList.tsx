"use client";

import { CircleCheck, CircleX, ClipboardCheck, Download } from "lucide-react";
import { urls, type Plan } from "@/lib/api";
import { ReleaseBadge } from "@/components/Badge";
import { EmptyState, Ltr, SectionCard } from "@/components/primitives";

/** The plan's release check (release_check.txt), item by item, the failures first. */
export function CheckList({ plan }: { plan: Plan }) {
  const c = plan.check;
  if (!c.total) return <div className="card"><EmptyState icon={ClipboardCheck} warn title="No check file for this plan" hint="This plan was built without a release_check.txt next to it." /></div>;
  const items = [...c.items].sort((a, b) => (a.status === b.status ? a.n - b.n : a.status === "FAIL" ? -1 : 1));
  return (
    <SectionCard
      icon={ClipboardCheck} tone={c.verdict && /OK/.test(c.verdict) ? 1 : 8}
      title={<span className="inline-flex items-center gap-2">Release check <ReleaseBadge verdict={c.verdict} passed={c.passed} total={c.total} /></span>}
      description={c.verdict ? <Ltr>{c.verdict}</Ltr> : undefined}
      end={plan.check_path ? <a className="btn btn-secondary btn-sm" href={urls.download(plan.check_path)} download><Download size={14} aria-hidden />Check file</a> : undefined}
    >
      <ol className="divide-y border rounded-lg overflow-hidden" dir="ltr">
        {items.map((i) => (
          <li key={i.n} className={`flex gap-3 px-3 py-2.5 ${i.status === "FAIL" ? "bg-[color-mix(in_srgb,var(--bad-bg)_55%,transparent)]" : ""}`}>
            {i.status === "PASS" ? <CircleCheck size={17} className="text-ok-fg shrink-0 mt-0.5" aria-label="PASS" /> : <CircleX size={17} className="text-bad-fg shrink-0 mt-0.5" aria-label="FAIL" />}
            <div className="min-w-0 flex-1">
              <div className="text-sm"><b className="tabnum me-1.5">{i.n}.</b>{i.text}</div>
              {i.detail.length > 0 && <pre className="mt-1.5 text-xs text-muted whitespace-pre-wrap break-words code">{i.detail.join("\n")}</pre>}
            </div>
            <span className={`pill ${i.status === "PASS" ? "pill-ok" : "pill-bad"} shrink-0`}>{i.status}</span>
          </li>
        ))}
      </ol>
    </SectionCard>
  );
}
