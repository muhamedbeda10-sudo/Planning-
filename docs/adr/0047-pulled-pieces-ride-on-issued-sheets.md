# Free space is filled even when the day's plan is whole sheets; pulled pieces ride on the sheets already issued

Beda 12-12 (thread "Fix app nesting quality rules", #428 / #458, on a card): "fill it, and issue only the drawn sheets". The pull-ahead (D045, NR14, ADR 0044) moved a later day's pieces into a drawn sheet's free space only if the day's sheets to issue did not go up, and it measured that with the piece's whole plan share: `max(ceil(net + share), drawn) > issue`. A block whose own plan was exactly a whole number (8.0 sheets, 8 drawn) refused even 0.01 of a share (8.01 -> 9 to issue), so its free space stayed empty: on W50 the 3 mm 1500 x 3000 repeat-kit sheets kept their strips and the R1 828 x 990 empty while the same pieces were cut on later days' sheets.

## Decision

1. **The pulled row carries at most the block's spare sheets:** `min(share, issue0 - net)`, where `issue0 = max(ceil(net), drawn)` before the day's pulls; on a block whose plan is a whole number it carries 0. The pieces sit on sheets already issued.
2. **Its own day gives up its full share,** as before, so the later day issues fewer sheets (or the same). A piece is taken only while the block's net part area stays under its sheets to issue, and the Bodor hours count the share moved.
3. **Unchanged:** the day's sheets to issue never go up; a later day's sheets never go up (the pull is undone otherwise); nothing is cut twice; pulls come only from later days of the horizon (NR18); Bodor hours (D074); a line is pulled whole or leaves at least its net area.
4. **Follow-up (#479):** a second pull of the same part from the same day into the same block adds to its pull row (one row per part per block); a block whose rows gave pieces to an earlier day takes no D072 repeat layout over the hybrid's sheets (no repeat layout with more sheets than its hybrid nest; its note says so), so a pull never lifts the day it took pieces from.
5. **Release check:** a pull-ahead row may carry 0 sheets and fewer sheets than its net part area. The block checks stay: issue = ceil(sum of the rows), issue >= drawn, issued sheets >= the parts' net area.

## Considered options

- **Leave the space empty while the plan is whole sheets (as before).** Rejected by Beda: the space is cut as scrap and the same pieces take a sheet on a later day.
- **Issue = ceil of the block's own rows only, pulled rows outside the sum.** Rejected: the Excel's Calc formulas (issue = ceil of the block's rows) and the D039 raise would both change.

## Consequences

- The week issues fewer sheets: W50 replay, 3 mm 111 -> 103 sheets to issue (96 -> 90 drawn), thick plates 40 -> 33; 0 overlaps.
- A pulled row's sheets no longer equal its share of the source row: the plan's total sheets go down by the shares that rode on issued sheets. Data_Pull `Sheets` = what the pulled row carries.
- More pieces are cut ahead of their day (W50 thick: 797 -> 1804 pieces); they are recorded as cut ahead (D076, ADR 0046) as before.
- Transformers only: LV and MB have no cutting planner (ADR 0026).
