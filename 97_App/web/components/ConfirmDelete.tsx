"use client";

import { useState, type ReactNode } from "react";
import { Trash2 } from "lucide-react";
import { Modal, ModalActions } from "@/components/Modal";
import { Button } from "@/components/primitives";
import { useToast } from "@/components/Toast";

/** Delete with a confirm (Beda 03-12). Nothing is erased: the server moves it to 98_Backup/<date>_deleted and writes
 *  an audit row, so the dialog says where it goes. */
export function DeleteButton({ what, detail, onDelete, onDone, label = "Delete", iconOnly = false, className = "", disabled }: {
  what: ReactNode; detail?: ReactNode; onDelete: () => Promise<unknown>; onDone?: () => void; label?: string; iconOnly?: boolean; className?: string; disabled?: boolean;
}) {
  const [open, setOpen] = useState(false);
  const [busy, setBusy] = useState(false);
  const toast = useToast();
  const go = async () => {
    setBusy(true);
    try { await onDelete(); toast("Deleted (kept in 98_Backup)"); setOpen(false); onDone?.(); }
    catch (e) { toast((e as Error).message, true); }
    setBusy(false);
  };
  return (
    <>
      <button type="button" className={`btn btn-sm btn-danger ${className}`} disabled={disabled} title={typeof what === "string" ? `Delete ${what}` : "Delete"}
        aria-label={iconOnly ? (typeof what === "string" ? `Delete ${what}` : "Delete") : undefined}
        onClick={(e) => { e.stopPropagation(); setOpen(true); }}>
        <Trash2 size={14} aria-hidden />{!iconOnly && label}
      </button>
      {/* The dialog is a portal, so its clicks still bubble to the React parents: in a plan row of the Plans list, Delete
          also opened the plan being deleted (Beda 14-12: its cards failed, its file gone). None of them leaves this span. */}
      {open && <span className="contents" onClick={(e) => e.stopPropagation()}>
        <Modal title="Delete?" icon={Trash2} tone="danger" width="max-w-md" busy={busy} onClose={() => setOpen(false)}>
          <div className="space-y-2 text-sm">
            <p className="font-semibold break-all">{what}</p>
            {detail && <div className="text-muted">{detail}</div>}
            <p className="text-muted">It is moved to <b>98_Backup/&lt;date&gt;_deleted</b> and recorded in the change history, so it can be put back by hand.</p>
          </div>
          <ModalActions>
            <Button onClick={() => setOpen(false)} disabled={busy}>Cancel</Button>
            <Button variant="danger-solid" icon={<Trash2 size={15} aria-hidden />} busy={busy} onClick={go}>Delete</Button>
          </ModalActions>
        </Modal>
      </span>}
    </>
  );
}
