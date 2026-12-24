-- 0007_carried_units (review 10-12, PLN-2, #255): a plan built mid-week takes as backlog only what an accepted plan still
-- running owes for its PAST days; the units on its own days still to come stay its own (ADR 0031). carried_units = the
-- units of the row later plans took as backlog while the row stays open (status 'carried' = the whole remainder taken).
-- open_units = planned_units - cut_units - carried_units.
ALTER TABLE open_demand ADD COLUMN carried_units INTEGER NOT NULL DEFAULT 0 CHECK (carried_units >= 0);
