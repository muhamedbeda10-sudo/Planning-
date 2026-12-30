/** What was typed and is not saved is asked about before the page is left: by a tab, a link, the search or a step of the weekly
 *  round. The page that holds it says how to ask; the ones that lead away ask first. */
let ask: (() => Promise<boolean>) | null = null;

/** From now on `f` is asked; what comes back ends it. */
export function askBeforeLeaving(f: () => Promise<boolean>) {
  ask = f;
  return () => { if (ask === f) ask = null; };
}
export const somethingTyped = () => ask !== null;
export const mayLeave = () => (ask ? ask() : Promise.resolve(true));
