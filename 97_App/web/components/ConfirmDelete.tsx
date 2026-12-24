"use client";

import { useState, type ReactNode } from "react";
import Link from "next/link";
import { ClipboardList, Lock, Trash2 } from "lucide-react";
import { Modal, ModalActions } from "@/components/Modal";
import { Button } from "@/components/primitives";
import { useToast } from "@/components/Toast";
import type { DeleteCheck } from "@/lib/api";
import { planHref } from "@/lib/plan";

/** Delete with a confirm (Beda 03-12). Nothing is erased: the server moves it to 98_Backup/<date>_deleted and writes
 *  an audit row, so the dialog says where it goes.
 *  check: asked when the dialog opens. What the server would refuse (an accepted plan, D223) is not offered: the dialog
 *  says why and leads to the plan's Actual cuts; onActuals opens them where that plan is the page itself. */
export function DeleteButton({ what, detail, onDelete, onDone, check, onActuals, label = "Delete", iconOnly = false, className = "", disabled }: {
  what: ReactNode; detail?: ReactNode; onDelete: () => Promise<unknown>; onDone?: () => void;
  check?: () => Promise<DeleteCheck>; onActuals?: () => void; label?: string; iconOnly?: boolean; className?: string; disabled?: boolean;
}) {
  const [open, setOpen] = useState(false);
  const [busy, setBusy] = useState(false);
  const [no, setNo] = useState<DeleteCheck | null>(null);      // the server's refusal
  const [asking, setAsking] = useState(false);
  const toast = useToast();
  // an answer that does not come leaves the dialog as it was: the delete itself refuses too
  const ask = () => { if (!check) return; setAsking(true); check().then((r) => setNo(r.ok ? null : r), () => undefined).finally(() => setAsking(false)); };
  const show = () => { setNo(null); setOpen(true); ask(); };
  const close = () => setOpen(false);
  const go = async () => {
    setBusy(true);
    try { await onDelete(); toast("Deleted (kept in 98_Backup)"); setOpen(false); onDone?.(); }
    catch (e) { toast((e as Error).message, true); ask(); }
    setBusy(false);
  };
  return (
    <>
      <button type="button" className={`btn btn-sm btn-danger ${className}`} disabled={disabled} title={typeof what === "string" ? `Delete ${what}` : "Delete"}
        aria-label={iconOnly ? (typeof what === "string" ? `Delete ${what}` : "Delete") : undefined}
        onClick={(e) => { e.stopPropagation(); show(); }}>
        <Trash2 size={14} aria-hidden />{!iconOnly && label}
      </button>
      {/* The dialog is a portal, so its clicks still bubble to the React parents: in a plan row of the Plans list, Delete
          also opened the plan being deleted (Beda 14-12: its cards failed, its file gone). None of them leaves this span. */}
      {open && <span className="contents" onClick={(e) => e.stopPropagation()}>
        {no ? <Modal key="no" title="This plan cannot be deleted" icon={Lock} width="max-w-md" onClose={close}>
          <div className="space-y-2 text-sm">
            <p className="font-semibold break-all">{what}</p>
            <p>{no.reason}.</p>
          </div>
          <ModalActions>
            <Button onClick={close}>Close</Button>
            {no.actuals && (onActuals
              ? <Button variant="primary" icon={<ClipboardList size={15} aria-hidden />} onClick={() => { close(); onActuals(); }}>Open Actual cuts</Button>
              : <Link className="btn btn-primary" href={planHref(no.actuals, "&tab=actuals")} onClick={close}><ClipboardList size={15} aria-hidden />Open Actual cuts</Link>)}
          </ModalActions>
        </Modal> : <Modal key="ask" title="Delete?" icon={Trash2} tone="danger" width="max-w-md" busy={busy} onClose={close}>
          <div className="space-y-2 text-sm">
            <p className="font-semibold break-all">{what}</p>
            {detail && <div className="text-muted">{detail}</div>}
            <p className="text-muted">It is moved to <b>98_Backup/&lt;date&gt;_deleted</b> and recorded in the change history, so it can be put back by hand.</p>
          </div>
          <ModalActions>
            <Button onClick={close} disabled={busy}>Cancel</Button>
            <Button variant="danger-solid" icon={<Trash2 size={15} aria-hidden />} busy={busy || asking} onClick={go}>Delete</Button>
          </ModalActions>
        </Modal>}
      </span>}
    </>
  );
}
