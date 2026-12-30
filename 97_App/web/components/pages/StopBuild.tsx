"use client";

import { useState } from "react";
import { Square } from "lucide-react";
import { Button, useConfirm } from "hadi-ui";
import { useToast } from "@/components/Toast";
import { api } from "@/lib/api";

/** Stops a build that runs, with all it started (E2): its row says Stopped and it leaves no plan. A nesting has done minutes of
 *  work, so it is asked about first. The server stops only the build that is named: one that ended meanwhile, or the next one,
 *  is never hit. `onStopped` reads the builds again, also when it was refused. */
export function StopBuild({ runId, nesting, onStopped }: { runId: string; nesting?: boolean; onStopped: () => void }) {
  const toast = useToast();
  const [busy, setBusy] = useState(false);
  const [confirm, question] = useConfirm();
  const stop = async () => {
    if (nesting && !(await confirm({ title: "Stop this nesting?", body: "The sheets nested so far are lost. The plan it was started from stays as it is, and can be nested again.", confirm: "Stop the nesting", cancel: "Let it run", danger: true }))) return;
    setBusy(true);
    try { await api.runCancel(runId); toast(`Stopped (${runId})`); }
    catch (e) { toast((e as Error).message, true); }
    setBusy(false);
    onStopped();
  };
  return <><Button icon={<Square />} busy={busy} onClick={stop} title={`Stop ${runId}`}>Stop</Button>{question}</>;
}
