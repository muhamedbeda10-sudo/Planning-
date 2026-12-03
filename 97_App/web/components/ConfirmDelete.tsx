"use client";

import { useState, type ReactNode } from "react";
import { Loader2, Trash2 } from "lucide-react";
import { Modal } from "@/components/Modal";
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
      {open && (
        <Modal title="Delete?" icon={Trash2} width="max-w-md" onClose={() => !busy && setOpen(false)}
          footer={<>
            <button type="button" className="btn btn-secondary" onClick={() => setOpen(false)} disabled={busy}>Cancel</button>
            <button type="button" className="btn btn-primary !bg-[var(--bad-fg)]" onClick={go} disabled={busy}>
              {busy ? <Loader2 size={15} className="animate-spin" aria-hidden /> : <Trash2 size={15} aria-hidden />}Delete
            </button>
          </>}>
          <div className="space-y-2 text-sm" onClick={(e) => e.stopPropagation()}>
            <p className="font-semibold break-all">{what}</p>
            {detail && <div className="text-muted">{detail}</div>}
            <p className="text-muted">It is moved to <b>98_Backup/&lt;date&gt;_deleted</b> and recorded in the change history, so it can be put back by hand.</p>
          </div>
        </Modal>
      )}
    </>
  );
}
