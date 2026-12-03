import type { ReactNode } from "react";
import { CircleCheck, CircleX, Loader2, ShieldAlert, ShieldCheck } from "lucide-react";

/** The tones a badge can carry — status meanings only (Production-Control Badge). */
export type BadgeTone = "success" | "warning" | "danger" | "info" | "neutral" | "brand";

const TONE_CLASS: Record<BadgeTone, string> = {
  success: "pill-ok",
  warning: "pill-warn",
  danger: "pill-bad",
  info: "pill-info",
  neutral: "pill-muted",
  brand: "pill-brand",
};

/** The one badge: a single line, 20px tall, never wrapping. An icon sits before
 *  the label — a status never rests on colour alone. */
export function Badge({ tone = "neutral", icon, title, className = "", children }: {
  tone?: BadgeTone; icon?: ReactNode; title?: string; className?: string; children: ReactNode;
}) {
  return (
    <span className={`pill ${TONE_CLASS[tone]} max-w-full ${className}`} title={title}>
      {icon && <span className="shrink-0 inline-flex" aria-hidden>{icon}</span>}
      <span className="truncate">{children}</span>
    </span>
  );
}

/** A plan's release check: RELEASE OK / BLOCKED, with the pass count. */
export function ReleaseBadge({ verdict, passed, total }: { verdict: string | null | undefined; passed?: number; total?: number }) {
  if (!verdict && !total) return <Badge tone="neutral">No check</Badge>;
  const ok = !!verdict && /OK/.test(verdict);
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
