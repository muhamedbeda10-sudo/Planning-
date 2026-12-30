import type { ReactNode } from "react";

/** A page, or a part of one, still drawn with the planner's kit of before: its styles (app/globals.css, app/kit.css) hold inside
 *  `.old` alone, so they touch nothing of the library's. It goes when the last page has moved over. */
export function Old({ children, className = "" }: { children: ReactNode; className?: string }) {
  return <div className={`old planning-space ${className}`}>{children}</div>;
}
