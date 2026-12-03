"use client";

import { isValidElement, useEffect, useRef, type ComponentType, type ReactElement, type ReactNode } from "react";
import type { LucideProps } from "lucide-react";
import { AlertTriangle, CircleCheck, Info, OctagonAlert } from "lucide-react";
import { LiftedBar } from "@/components/LiftedBar";

// The small shared pieces every screen is built from (Production-Control
// components/primitives): an empty state, a switch, a row of tabs, a section
// card, a field, a strip of figures. Styles live in app/globals.css.

type Icon = ComponentType<LucideProps>;
type IconProp = Icon | ReactElement;
const drawIcon = (icon: IconProp, size: number) => (isValidElement(icon) ? icon : (() => { const I = icon as Icon; return <I size={size} aria-hidden />; })());

export function EmptyState({ icon, title, hint, action, compact = false, warn = false }: {
  icon: IconProp; title: ReactNode; hint?: ReactNode; action?: ReactNode; compact?: boolean; warn?: boolean;
}) {
  return (
    <div className={`empty ${compact ? "empty-compact" : ""}`} role="status">
      <span className={`empty-icon ${warn ? "warn" : ""}`}>{drawIcon(icon, compact ? 18 : 22)}</span>
      <p className="empty-title">{title}</p>
      {hint && <p className="empty-hint">{hint}</p>}
      {action && <div className="empty-action">{action}</div>}
    </div>
  );
}

export function Switch({ on, onChange, disabled, label, id }: { on: boolean; onChange: (v: boolean) => void; disabled?: boolean; label: string; id?: string }) {
  return (
    <button id={id} type="button" role="switch" aria-checked={on} aria-label={label} disabled={disabled} onClick={() => onChange(!on)} className={`switch ${on ? "switch-on" : ""}`}>
      <span className="switch-knob" />
    </button>
  );
}

export interface TabItem { id: string; label: ReactNode; icon?: Icon; count?: number }

/** A row of tabs under a line, the open one underlined in the brand green.
 *  Arrow keys move between tabs (WAI-ARIA tabs pattern). */
export function Tabs({ items, value, onChange, label, className = "", end }: {
  items: TabItem[]; value: string; onChange: (id: string) => void; label: string; className?: string; end?: ReactNode;
}) {
  const onKey = (e: React.KeyboardEvent<HTMLDivElement>) => {
    const i = items.findIndex((t) => t.id === value);
    const step = e.key === "ArrowRight" ? 1 : e.key === "ArrowLeft" ? -1 : 0;
    if (!step) return;
    e.preventDefault();
    const next = items[(i + step + items.length) % items.length];
    onChange(next.id);
    (e.currentTarget.querySelector(`[data-tab="${CSS.escape(next.id)}"]`) as HTMLElement | null)?.focus();
  };
  // a strip wider than the screen (a phone) keeps its open tab in view
  const strip = useRef<HTMLDivElement>(null);
  useEffect(() => {
    const box = strip.current;
    const on = box?.querySelector<HTMLElement>(`[data-tab="${CSS.escape(value)}"]`);
    if (!box || !on) return;
    const b = box.getBoundingClientRect(), o = on.getBoundingClientRect(), edge = 8;   // a little of the next tab shows
    if (o.left < b.left) box.scrollLeft -= b.left - o.left + edge;
    else if (o.right > b.right) box.scrollLeft += o.right - b.right + edge;
  }, [value, items.length]);
  const reach = items.some((t) => t.id === value) ? value : items[0]?.id;   // no tab open (an address that names none): Tab still reaches the strip
  return (
    <div className={`tab-strip flex items-center gap-1 ${className}`}>
      <div ref={strip} role="tablist" aria-label={label} className="no-scrollbar flex items-center min-w-0" onKeyDown={onKey}>
        {items.map((t) => {
          const on = t.id === value;
          return (
            <button key={t.id} data-tab={t.id} type="button" role="tab" aria-selected={on} tabIndex={t.id === reach ? 0 : -1} onClick={() => onChange(t.id)} className={`tab ${on ? "tab-active" : ""}`} title={typeof t.label === "string" ? t.label : undefined}>
              {t.icon && <t.icon size={15} aria-hidden />}
              <span>{t.label}</span>
              {t.count !== undefined && <span className="tab-count">{t.count > 999 ? "999+" : t.count}</span>}
            </button>
          );
        })}
      </div>
      {end && <div className="ms-auto flex items-center gap-2 shrink-0 ps-2">{end}</div>}
    </div>
  );
}

/** A card with a titled head (Production-Control rule: a quiet uppercase label with the page's accent bar, a muted
 *  line beside it, whatever sits at the end of the head). `flat` is the same head with no card: for a section whose
 *  body is cards itself (no card around cards). `icon` / `tone` are kept for callers but not drawn. */
export function SectionCard({ title, description, end, children, className = "", padded = true, flat = false }: {
  icon?: IconProp; tone?: number; title: ReactNode; description?: ReactNode; end?: ReactNode; children: ReactNode; className?: string; padded?: boolean; flat?: boolean;
}) {
  return (
    <section className={`${flat ? "section-flat" : "section-card"} ${className}`}>
      <header className="sc-head">
        <h2 className="sc-title">{title}</h2>
        {description && <p className="sc-desc">{description}</p>}
        {end && <div className="sc-end">{end}</div>}
      </header>
      <div className={padded ? "sc-body" : ""}>{children}</div>
    </section>
  );
}

/** A form field: its small label over the control. */
export function Field({ label, hint, className = "", children, htmlFor }: { label: ReactNode; hint?: ReactNode; className?: string; children: ReactNode; htmlFor?: string }) {
  return (
    <div className={`flex flex-col gap-1 min-w-0 ${className}`}>
      <label className="filter-label" htmlFor={htmlFor}>{label}</label>
      {children}
      {hint && <span className="text-xs text-muted leading-snug">{hint}</span>}
    </div>
  );
}

export function KpiStrip({ children, label, tight = false, className = "" }: { children: ReactNode; label?: string; tight?: boolean; className?: string }) {
  return <div className={`kpi-strip ${tight ? "kpi-strip-tight" : ""} ${className}`} role={label ? "group" : undefined} aria-label={label}>{children}</div>;
}

export function Kpi({ label, value, unit, sub, tone = "", icon }: { label: ReactNode; value: ReactNode; unit?: string; sub?: ReactNode; tone?: string; icon?: Icon }) {
  const I = icon;
  return (
    <div className="kpi">
      <div className="kpi-label">{I && <I size={13} aria-hidden />}{label}</div>
      <div>
        <span className={`kpi-value ${tone}`}>{typeof value === "number" ? value.toLocaleString("en-US", { maximumFractionDigits: 2 }) : value}</span>
        {unit && <span className="kpi-unit">{unit}</span>}
      </div>
      {sub && <div className="kpi-sub">{sub}</div>}
    </div>
  );
}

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

/** A segmented control: one of a few. */
export function Seg<T extends string>({ value, onChange, options, label }: { value: T; onChange: (v: T) => void; options: { value: T; label: ReactNode; icon?: Icon }[]; label: string }) {
  return (
    <div className="seg" role="group" aria-label={label}>
      {options.map((o) => (
        <button key={o.value} type="button" data-value={o.value} aria-pressed={o.value === value} onClick={() => onChange(o.value)}>
          {o.icon && <o.icon size={14} aria-hidden />}{o.label}
        </button>
      ))}
    </div>
  );
}

/** A code, a model or a day label, kept left-to-right (isolated from the text around it). */
export function Ltr({ children, className = "" }: { children: ReactNode; className?: string }) {
  return <bdi dir="ltr" className={`ltr ${className}`}>{children}</bdi>;
}
