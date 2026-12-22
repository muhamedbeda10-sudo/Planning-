# Same inputs, same plan

Formerly D035 (with D168).

A cutting plan is code: the same inputs always give the same plan and nesting, whatever the machine or its load. There is no random step (nesting uses a fixed seed and an evaluation budget, not a time limit); Build info lists the input file hashes and the plan + nesting fingerprints, and the release check re-runs the build and must get the same fingerprints. Workshop staff must be able to trust that a re-run does not reshuffle a plan already issued.

## Considered Options

- Time-limited nesting searches (better utilization on a fast machine): rejected, the result depended on the PC's load.
