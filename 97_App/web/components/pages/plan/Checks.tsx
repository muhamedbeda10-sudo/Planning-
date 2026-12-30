"use client";

import { Download } from "lucide-react";
import { Button, Dialog, Empty, Status } from "hadi-ui";
import { urls, type Plan } from "@/lib/api";
import { LinkButton, Release } from "../bits";

/** The plan's release check (release_check.txt), item by item, the failures first. */
export function Checks({ plan, open, onClose }: { plan: Plan; open: boolean; onClose: () => void }) {
  const c = plan.check;
  const items = [...c.items].sort((a, b) => (a.status === b.status ? a.n - b.n : a.status === "FAIL" ? -1 : 1));
  return (
    <Dialog wide open={open} onClose={onClose} title="Release check" actions={<>
      <Button onClick={onClose}>Close</Button>
      {plan.check_path && <LinkButton download icon={<Download />} href={urls.download(plan.check_path)}>Check file</LinkButton>}
    </>}>
      {!c.total ? <Empty title="No check file for this plan">This plan was built without a release_check.txt next to it.</Empty> : (
        <div className="pg-words">
          <p className="hd-row"><Release check={c} />{c.verdict && <span className="hd-muted">{c.verdict}</span>}</p>
          <ol className="pg-checks">
            {items.map((i) => (
              <li key={i.n} data-bad={i.status === "FAIL" || undefined}>
                <Status tone={i.status === "PASS" ? "success" : "danger"}>{i.status === "PASS" ? "Passed" : "Failed"}</Status>
                <div><b>{i.n}.</b> {i.text}{i.detail.length > 0 && <pre>{i.detail.join("\n")}</pre>}</div>
              </li>
            ))}
          </ol>
        </div>
      )}
    </Dialog>
  );
}
