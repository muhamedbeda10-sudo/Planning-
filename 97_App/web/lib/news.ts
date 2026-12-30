/** What came out, for the window "What is new" (components/frame): it opens once by itself, and again from Settings. The newest
 *  first; an `id` is never used again. */
export interface NewsLine { id: string; date: string; title: string; body: string; page: string }

/** Who opens the planner for the first time is told nothing that is older than this. */
export const SINCE = "2026-12-28";
export const NEWS: NewsLine[] = [
  { id: "projects", date: "2026-12-30", page: "/projects/", title: "A project keeps its drawing", body: "Upload the combined drawing of a model once, DXF or DWG. The page shows its parts by thickness and asks only what the drawing does not say. The plan still reads today's data; confirmed projects come into it in a later release." },
  { id: "new-plan-line", date: "2026-12-30", page: "/new/", title: "New plan in one line", body: "Week, first day and order of work stand in one line, the rest under More. What needs a look comes first, then a card for each day. Nesting is generated on the plan's Nesting tab." },
  { id: "one-line-tables", date: "2026-12-30", page: "/", title: "Tables: one line a row", body: "A value that is the same in every row is said once above the table, and a row's Delete waits behind its three dots. The CSV files are the same as before." },
  { id: "stop-again-delete", date: "2026-12-30", page: "/free-nest/", title: "Stop, nest again, delete", body: "A free nesting can be stopped, its parts put back to be nested again, and deleted. A lab trial can be run again and deleted. A copy of what is deleted stays in the backup." },
  { id: "week-over", date: "2026-12-30", page: "/new/", title: "A week that is over is said at once", body: "When the demand file has no day left on or after the first cutting day, New plan says so before the build, with what to change. It no longer fails after minutes without a reason." },
  { id: "less-on-screen", date: "2026-12-30", page: "/", title: "Less on the screens, and quicker", body: "Plans are named by their week and method, a figure stands once, and the columns that said nothing are gone. A plan's data comes to the browser at about a tenth of its size." },
  { id: "dxf-machine", date: "2026-12-30", page: "/free-nest/", title: "The DXF goes to the machine as it is", body: "Round holes and rounded ends are true arcs, and an edge two parts share is one line, cut once. Files made before today stay as they were: make the nesting again to get the new ones." },
  { id: "build-button", date: "2026-12-30", page: "/new/", title: "A plan is built when you press Build", body: "Changing an input builds nothing any more: what the demand file holds shows at once, and Build works the plan out. Stop ends a build that runs, and the inputs stay." },
  { id: "late-units", date: "2026-12-30", page: "/", title: "Late units, and those outside the week", body: "A plan's Overview has a card for each, and its orders open beside it. Files holds the whole plan as a PDF and its other lists." },
  { id: "cuts-by-file", date: "2026-12-30", page: "/", title: "Actual cuts by an Excel file", body: "On an accepted plan's Actual cuts: download its open rows, fill them, upload. You see what changes before it is recorded." },
  { id: "laser-loading", date: "2026-12-30", page: "/", title: "Laser hours count loading the sheet", body: "A new plan adds the minutes to load and unload each sheet to its laser hours, so they are higher than before and nearer to the real ones. Days and quantities follow the same rules. A plan made before keeps its hours." },
  { id: "look-lab", date: "2026-12-30", page: "/nesting-lab/", title: "Two trials stand beside each other", body: "Tick two trials of the Nesting lab and compare them: each figure with its bar, the better one in green." },
  { id: "bell-story", date: "2026-12-30", page: "/", title: "The bell, the story and the weekly round", body: "The bell tells which build or nesting ended and which actual cuts wait. The book beside it tells how the page stands today. The weekly round leads from the demand to the actual cuts." },
  { id: "look-nest", date: "2026-12-30", page: "/free-nest/", title: "Drawings open large, with the arrow keys", body: "A drawing fills the window, can be made larger, and the arrow keys lead to the next one." },
  { id: "look-days", date: "2026-12-30", page: "/", title: "One list for a day", body: "Laser parts, finished units, sheets, profiles and fins of a day stand in one list with a switch, and a part opens beside it." },
  { id: "look-plans", date: "2026-12-30", page: "/", title: "Plans begins with what wants a decision", body: "The plan that waits for its actual cuts, the plan that can be accepted, and what speaks against it stand first." },
];
