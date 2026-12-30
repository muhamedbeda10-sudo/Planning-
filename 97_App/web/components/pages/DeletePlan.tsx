"use client";

import { useState, type ReactNode } from "react";
import { ClipboardList, Trash2 } from "lucide-react";
import { Button, Dialog, IconButton } from "hadi-ui";
import { useToast } from "@/components/Toast";
import type { DeleteCheck } from "@/lib/api";
import { planHref } from "@/lib/format";
import { LinkButton } from "./bits";

interface Ask {
  what: string; /** What kind of thing it is, for the window's question. */ thing?: string; detail: ReactNode; check?: () => Promise<DeleteCheck>; onDelete: () => Promise<unknown>; onDone: () => void; onActuals?: () => void;
}

/** Delete, asked first, as a button. */
export function DeletePlan({ word, ...ask }: Ask & { /** The button with its word, where there is room for it. */ word?: boolean }) {
  const { start, dialog } = useDelete(ask);
  return (
    <>
      {word ? <Button icon={<Trash2 />} aria-label={`Delete ${ask.what}`} onClick={start}>Delete</Button> : <IconButton label={`Delete ${ask.what}`} icon={<Trash2 />} onClick={start} />}
      {dialog}
    </>
  );
}

/** The question a delete asks, for a button or a line of a menu: `start` opens it, `dialog` stands beside. Nothing is erased:
 *  the server moves it to 98_Backup/<date>_deleted and writes it in the change history, and the window says so. `check` is
 *  asked when the window opens: what the server would refuse (an accepted plan, D223) is not offered, the window says why and
 *  leads to the plan's Actual cuts; `onActuals` opens them where that plan is the page itself. */
export function useDelete({ what, thing = "plan", detail, check, onDelete, onDone, onActuals }: Ask) {
  const [open, setOpen] = useState(false), start = () => { setNo(null); setOpen(true); ask(); };
  const [busy, setBusy] = useState(false);
  const [asking, setAsking] = useState(false);
  const [no, setNo] = useState<DeleteCheck | null>(null);      // the server's refusal
  const toast = useToast();
  // an answer that does not come leaves the window as it was: the delete itself refuses too
  const ask = () => { if (!check) return; setAsking(true); check().then((r) => setNo(r.ok ? null : r), () => undefined).finally(() => setAsking(false)); };
  const close = () => setOpen(false);
  const go = async () => {
    setBusy(true);
    try { await onDelete(); toast("Deleted. A copy is kept in the backup"); setOpen(false); onDone(); }
    catch (e) { toast((e as Error).message, true); ask(); }
    setBusy(false);
  };
  const dialog = (
    <>
      {no ? (
        <Dialog open={open} onClose={close} title={`This ${thing} cannot be deleted`} actions={<>
          <Button onClick={close}>Close</Button>
          {no.actuals && (onActuals
            ? <Button variant="main" icon={<ClipboardList />} onClick={() => { close(); onActuals(); }}>Open Actual cuts</Button>
            : <LinkButton main icon={<ClipboardList />} href={planHref(no.actuals, "&tab=actuals")}>Open Actual cuts</LinkButton>)}
        </>}>
          <div className="pg-words"><p><b>{what}</b></p><p>{no.reason}.</p></div>
        </Dialog>
      ) : (
        <Dialog open={open} onClose={() => { if (!busy) close(); }} kind="alert" title={`Delete this ${thing}?`} actions={<>
          <Button onClick={close} disabled={busy}>Cancel</Button>
          <Button variant="danger" icon={<Trash2 />} busy={busy || asking} onClick={go}>Delete</Button>
        </>}>
          <div className="pg-words">
            <p><b>{what}</b></p>
            <p>{detail}</p>
            <p>A copy is kept in the backup and the delete stands in the change history, so it can be put back on request.</p>
          </div>
        </Dialog>
      )}
    </>
  );
  return { start, dialog };
}
