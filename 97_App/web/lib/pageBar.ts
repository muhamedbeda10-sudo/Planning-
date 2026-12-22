// D178 the page's bar as data. Inside Production-Control's frame the planner draws no bar of its own: the page's one
// bar (components/LiftedBar) stays in the document, hidden, and what it holds is read here as a short list — buttons,
// choices (a switch, tabs, a select) and status pills — that the framing page draws in ITS top bar, with its own
// components. A press there comes back as the item's id and is played on the real control, so every handler, dialog
// and download stays where it is. Nothing a page writes changes for it: a button, link, select, tab strip, switch or
// pill added to a page's bar is carried. Only explicit planner searches travel. Other text inputs keep the bar local: it
// is shown in the frame (`whole` false). While a dialog is open here the framing page's copy is locked.

export const BAR_MESSAGE = "planning:bar";
export const BAR_PRESS = "planning:bar-press";
/** The framing page's answer to a bar it was told: the bar's number (`n`) and how many of its items it draws
 *  (`drawn`). Without an answer, or with fewer drawn than told, the bar is shown in the frame. */
export const BAR_HEARD = "planning:bar-heard";
/** The framing page asking for the bar again (it started listening after the bar was first told). */
export const BAR_ASK = "planning:bar-ask";
/** A label longer than this is cut (the framing page takes no longer one), and so is the id it is part of. */
const MAX_LABEL = 100;

type BarTone = "primary" | "secondary" | "ghost" | "danger";
type PillTone = "ok" | "warn" | "bad" | "info" | "muted" | "brand";
interface BarOption { value: string; label: string; icon?: string; count?: string }
export type BarItem =
  | { kind: "search"; id: string; label: string; value: string; end?: true }
  | { kind: "button"; id: string; label: string; icon?: string; tone: BarTone; /** A status that is pressed (the release badge): drawn as its pill. */ status?: PillTone;
      /** Drawn as its icon alone, the label for a screen reader and the tooltip. */ compact?: true; disabled?: true; busy?: true; title?: string; end?: true }
  | { kind: "choice"; id: string; look: "seg" | "tabs" | "select"; label: string; value: string; options: BarOption[]; end?: true }
  | { kind: "text"; id: string; label: string; icon?: string; tone: PillTone; busy?: true; title?: string; end?: true };

/** An item as it is read off a control, before its place gives it an id. */
type Draft = BarItem extends infer I ? (I extends unknown ? Omit<I, "id" | "end"> : never) : never;

const text = (el: Element | null | undefined) => (el?.textContent ?? "").replace(/\s+/g, " ").trim();
const cut = (s: string) => (s.length > MAX_LABEL ? `${s.slice(0, MAX_LABEL - 1)}…` : s);

/** The lucide icon a control shows, by its name ("refresh-cw"), and whether it spins. */
function iconOf(el: Element): { icon?: string; busy?: true } {
  const svg = el.querySelector("svg.lucide");
  if (!svg) return {};
  // an icon drawn under an older name carries both ("lucide-trash2 lucide-trash-2"): the last is its name today
  const name = [...svg.classList].filter((c) => c.startsWith("lucide-") && c !== "lucide-icon").at(-1)?.slice(7);
  return { ...(name ? { icon: name } : {}), ...(svg.classList.contains("animate-spin") ? { busy: true as const } : {}) };
}

const BUTTON_TONES: [string, BarTone][] = [["btn-primary", "primary"], ["btn-danger", "danger"], ["btn-ghost", "ghost"], ["icon-btn", "ghost"]];
const PILL_TONES: PillTone[] = ["ok", "warn", "bad", "info", "brand"];
/** A switch's option as it travels: its own value (primitives Seg `data-value`), else its place in the switch. */
const segValue = (b: HTMLElement | undefined, opts: HTMLElement[]) => (b ? b.dataset.value ?? String(opts.indexOf(b)) : "");
const isOn = (b: Element) => b.getAttribute("aria-pressed") === "true" || b.getAttribute("aria-checked") === "true";
const pillTone = (el: Element): PillTone => PILL_TONES.find((t) => el.classList.contains(`pill-${t}`)) ?? "muted";

/** What the bar holds, in the order it is drawn, and the real control behind each item's id. `whole` is false when
 *  the bar holds a control that is not carried (something to type in): such a bar stays in the frame. */
export function readBar(root: Element): { items: BarItem[]; targets: Map<string, Element>; whole: boolean } {
  const items: BarItem[] = [];
  const targets = new Map<string, Element>();
  let whole = true;
  const add = (el: Element, item: Draft, end: boolean) => {
    const label = cut(item.label);
    const id = `${items.length}:${label}`;   // a press on a bar that has changed since finds no such id
    items.push({ ...item, label, id, ...(end ? { end: true } : {}) } as BarItem);
    targets.set(id, el);
  };
  const visit = (el: Element, end: boolean) => {
    if (el instanceof HTMLElement && (el.hidden || el.getAttribute("aria-hidden") === "true")) return;
    if (el instanceof HTMLInputElement && el.type === "search" && el.hasAttribute("data-bar-search")) {
      add(el, { kind: "search", label: el.placeholder, value: el.value }, end);
    } else if (el instanceof HTMLInputElement || el instanceof HTMLTextAreaElement) whole = false;
    else if (el instanceof HTMLSelectElement) {
      add(el, { kind: "choice", look: "select", label: el.getAttribute("aria-label") ?? "", value: el.value,
        options: [...el.options].map((o) => ({ value: o.value, label: cut(text(o)) })) }, end);
    } else if (el.getAttribute("role") === "tablist") {
      const tabs = [...el.querySelectorAll<HTMLElement>('[role="tab"]')];
      add(el, { kind: "choice", look: "tabs", label: el.getAttribute("aria-label") ?? "",
        value: tabs.find((t) => t.getAttribute("aria-selected") === "true")?.dataset.tab ?? "",
        options: tabs.map((t) => {
          const count = text(t.querySelector(".tab-count")), { icon } = iconOf(t);
          return { value: t.dataset.tab ?? "", label: text(t.querySelector("span:not(.tab-count)")) || text(t), ...(icon ? { icon } : {}), ...(count ? { count } : {}) };
        }) }, end);
    } else if (el.classList.contains("seg")) {
      const opts = [...el.querySelectorAll<HTMLElement>("button")];
      add(el, { kind: "choice", look: "seg", label: el.getAttribute("aria-label") ?? "",
        value: segValue(opts.find(isOn), opts),
        options: opts.map((b) => {
          const { icon } = iconOf(b);
          return { value: segValue(b, opts), label: text(b) || (b.getAttribute("aria-label") ?? ""), ...(icon ? { icon } : {}) };
        }) }, end);
    } else if (el instanceof HTMLButtonElement || (el instanceof HTMLAnchorElement && el.hasAttribute("href"))) {
      const label = el.getAttribute("aria-label") || text(el) || el.title;
      if (!label) return;
      const title = el.title && el.title !== label ? el.title : undefined;
      const pill = el.querySelector(".pill");
      add(el, { kind: "button", label, tone: BUTTON_TONES.find(([c]) => el.classList.contains(c))?.[1] ?? "secondary", ...iconOf(el),
        ...(pill ? { status: pillTone(pill) } : {}), ...(text(el) ? {} : { compact: true as const }),
        ...(el instanceof HTMLButtonElement && el.disabled ? { disabled: true as const } : {}), ...(title ? { title } : {}) }, end);
    } else if (el.classList.contains("pill")) {
      const label = text(el);
      if (label) add(el, { kind: "text", label, tone: pillTone(el), ...iconOf(el), ...(el instanceof HTMLElement && el.title ? { title: el.title } : {}) }, end);
    } else {
      const last = end || el.classList.contains("actions");
      for (const child of el.children) visit(child, last);
    }
  };
  for (const child of root.children) visit(child, false);
  return { items, targets, whole };
}

/** A press on the framing page's copy, played on the real control: a click, or the option picked. */
export function pressBar(targets: ReadonlyMap<string, Element>, id: string, value?: string): void {
  const el = targets.get(id);
  if (!el || !el.isConnected) return;
  if (el instanceof HTMLInputElement && el.type === "search" && el.hasAttribute("data-bar-search")) {
    if (value === undefined || value.length > 256 || el.disabled) return;
    Object.getOwnPropertyDescriptor(HTMLInputElement.prototype, "value")?.set?.call(el, value);
    el.dispatchEvent(new Event("input", { bubbles: true }));
  } else if (el instanceof HTMLSelectElement) {
    if (value === undefined || ![...el.options].some((o) => o.value === value)) return;
    // the value through the element's own setter, then the event React listens for
    Object.getOwnPropertyDescriptor(HTMLSelectElement.prototype, "value")?.set?.call(el, value);
    el.dispatchEvent(new Event("change", { bubbles: true }));
  } else if (el.getAttribute("role") === "tablist") {
    [...el.querySelectorAll<HTMLElement>('[role="tab"]')].find((t) => t.dataset.tab === value)?.click();
  } else if (el.classList.contains("seg")) {
    const opts = [...el.querySelectorAll<HTMLElement>("button")];
    opts.find((b) => segValue(b, opts) === value)?.click();
  } else (el as HTMLElement).click();
}
