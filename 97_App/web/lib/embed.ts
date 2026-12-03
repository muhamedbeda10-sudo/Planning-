// D088 shown inside Production-Control's own frame (an iframe there): its sidebar and top bar are the frame, so ours
// are hidden before paint (globals.css html.embedded). Plain string for the layout's <head> (not a client module).
export const EMBED_INIT_SCRIPT = `(function(){try{if(window.self!==window.top){document.documentElement.classList.add("embedded")}}catch(e){document.documentElement.classList.add("embedded")}})()`;

const ORIGIN_KEY = "planning-parent-origin";

/** True inside Production-Control's frame (the class EMBED_INIT_SCRIPT set before paint). */
export const isEmbedded = (): boolean => typeof document !== "undefined" && document.documentElement.classList.contains("embedded");

/** The framing page's origin: the browser's ancestor list, else the referrer of the FIRST load in this frame (kept for
 *  the tab: a later full reload inside the frame has the planner itself as referrer), else our own origin (same-site
 *  frame). A message goes only there, and only one from there is heard. */
export function parentOrigin(): string {
  const anc = (window.location as Location & { ancestorOrigins?: DOMStringList }).ancestorOrigins;
  if (anc && anc.length) return anc[0];
  const ref = document.referrer ? new URL(document.referrer).origin : window.location.origin;
  try {
    const kept = sessionStorage.getItem(ORIGIN_KEY);
    if (kept) return kept;
    sessionStorage.setItem(ORIGIN_KEY, ref);
  } catch { /* no storage: this load's referrer */ }
  return ref;
}
