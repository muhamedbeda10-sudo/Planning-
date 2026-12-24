"use client";

import type { ReactNode } from "react";
import { AlertTriangle, CircleCheck, Info, OctagonAlert } from "lucide-react";
import { LiftedBar } from "@/components/LiftedBar";

// The small shared pieces every screen is built from are the app's (kit/components/primitives, copied: ADR 0038).
// The planner's own: a message in a coloured box (Alert), the page's head (PageTitle, its bar lifted into
// Production-Control's top bar) and a code kept left-to-right (Ltr).
export * from "@kit/components/primitives";

const ALERT_ICON = { ok: CircleCheck, warn: AlertTriangle, bad: OctagonAlert, info: Info } as const;
export function Alert({ tone, children, className = "" }: { tone: keyof typeof ALERT_ICON; children: ReactNode; className?: string }) {
  const I = ALERT_ICON[tone];
  return (
    <div className={`alert alert-${tone} ${className}`} role={tone === "bad" ? "alert" : "status"}>
      <I size={16} aria-hidden />
      <div className="min-w-0">{children}</div>
    </div>
  );
}

/** A part of the page under its own heading, with no card around it: its body is cards itself (a sheet, a strip of
 *  figures), and a card is not put around cards. The heading is the page's quiet uppercase h2 (as on the app's pages). */
export function PageSection({ title, description, end, children }: { title: ReactNode; description?: ReactNode; end?: ReactNode; children: ReactNode }) {
  return (
    <section className="min-w-0">
      <header className="page-section-head">
        <h2>{title}</h2>
        {description && <p className="page-section-desc">{description}</p>}
        {end && <div className="page-section-end">{end}</div>}
      </header>
      {children}
    </section>
  );
}

/** The screen's head (Production-Control rule: a page shows no name of its own, the sidebar and the top bar say
 *  where you are): the <h1> for screen readers, then ONE bar with the page's actions at its end. From a laptop up the
 *  bar moves into the top bar while it fits there on one line (components/LiftedBar). */
export function PageTitle({ title, sub, actions, children }: { title: ReactNode; sub?: ReactNode; actions?: ReactNode; children?: ReactNode }) {
  return (
    <>
      <h1 className="sr-only">{title}</h1>
      {(children || actions) && (
        <LiftedBar className="page-bar" title={typeof sub === "string" ? sub : undefined}>
          {children}
          {actions && <div className="actions">{actions}</div>}
        </LiftedBar>
      )}
    </>
  );
}

/** A code, a model or a day label, kept left-to-right (isolated from the text around it). */
export function Ltr({ children, className = "" }: { children: ReactNode; className?: string }) {
  return <bdi dir="ltr" className={`ltr ${className}`}>{children}</bdi>;
}
