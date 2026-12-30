"use client";

import type { ReactNode } from "react";
import { AlertTriangle, CircleCheck, Info, OctagonAlert } from "lucide-react";
import { PageBar } from "hadi-ui";

// The small shared pieces every screen is built from are the app's (kit/components/primitives, copied: ADR 0038).
// The planner's own: a message in a coloured box (Alert), the page's head (PageTitle, over the library's PageBar) and a
// code kept left-to-right (Ltr).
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

/** The screen's head: the <h1> for screen readers (the menu says where you are), then the page's one bar: its controls, then
 *  its actions at the end. The bar is the library's, so the day of the data and the search stand at one place on every page. */
export function PageTitle({ title, sub, actions, children }: { title: string; sub?: ReactNode; actions?: ReactNode; children?: ReactNode }) {
  return (
    <>
      <h1 className="sr-only">{title}</h1>
      <PageBar label={title} views={children ? <div className="page-bar" title={typeof sub === "string" ? sub : undefined}>{children}</div> : undefined}
        actions={actions ? <div className="page-bar">{actions}</div> : undefined} />
    </>
  );
}

/** A code, a model or a day label, kept left-to-right (isolated from the text around it). */
export function Ltr({ children, className = "" }: { children: ReactNode; className?: string }) {
  return <bdi dir="ltr" className={`ltr ${className}`}>{children}</bdi>;
}
