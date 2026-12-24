import { CircleCheck, CircleX, Loader2, ShieldAlert, ShieldCheck } from "lucide-react";
import { releaseState } from "@/lib/format";
import { Badge } from "@kit/components/Badge";

// The badge is the app's (kit/components/Badge, copied: ADR 0038); a plan's and a run's badges are the planner's.
export * from "@kit/components/Badge";

/** A plan's release check: RELEASE OK / BLOCKED, with the pass count. */
export function ReleaseBadge({ verdict, passed, total }: { verdict: string | null | undefined; passed?: number; total?: number }) {
  if (!verdict && !total) return <Badge tone="neutral">No check</Badge>;
  const ok = releaseState({verdict,passed,total}) === "ok";
  const count = total ? ` ${passed}/${total}` : "";
  return (
    <Badge tone={ok ? "success" : "danger"} icon={ok ? <ShieldCheck size={12} /> : <ShieldAlert size={12} />} title={verdict ?? undefined}>
      <span className="ltr">{ok ? "RELEASE OK" : "BLOCKED"}{count}</span>
    </Badge>
  );
}

/** A run's state. */
export function RunBadge({ status }: { status: string }) {
  if (status === "done") return <Badge tone="success" icon={<CircleCheck size={12} />}>Done</Badge>;
  if (status === "failed") return <Badge tone="danger" icon={<CircleX size={12} />}>Failed</Badge>;
  if (status === "release_failed") return <Badge tone="danger" icon={<CircleX size={12} />}>Release not OK</Badge>;
  return <Badge tone="info" icon={<Loader2 size={12} className="animate-spin" />}>Running</Badge>;
}
