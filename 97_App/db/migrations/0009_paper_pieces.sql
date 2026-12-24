-- 0009_paper_pieces (ADR 0071, #463): the pieces the cutting papers recorded for an order's item beyond its complete
-- units, per part, as Production Control answers them with the actual cuts. Not a ledger: replaced at every read. They
-- sit on the open row whose next units they belong to, and a build takes them off the plan beside the pieces a nesting
-- pulled ahead (open_demand_pieces): per part the larger of the two.
CREATE TABLE open_demand_paper_pieces (
    plan_id         TEXT NOT NULL,
    model           TEXT NOT NULL,
    so              TEXT NOT NULL DEFAULT '',
    mo              TEXT NOT NULL DEFAULT '',
    assy            TEXT NOT NULL,
    part_id         TEXT NOT NULL,                  -- the plan's part label, as Production Control's plan line names it
    qty             INTEGER NOT NULL CHECK (qty > 0),
    read_at         TEXT NOT NULL,                  -- UTC ISO
    PRIMARY KEY (plan_id, model, so, mo, assy, part_id),
    FOREIGN KEY (plan_id, model, so, mo, assy) REFERENCES open_demand (plan_id, model, so, mo, assy) ON DELETE CASCADE
);
