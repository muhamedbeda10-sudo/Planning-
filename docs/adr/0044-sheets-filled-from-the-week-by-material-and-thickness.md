# A sheet's free space takes the week's pieces of any model and sheet size; low-use sheets are merged, then flagged

Formerly D167 (pull scope, Beda 03-12), widening D045 (pull-ahead) for the sheet size.

Beda 11-12 and 12-12 (thread "Fix app nesting quality rules", W50 review, #428): week 50's nests left thick sheets nearly empty: 16 mm at 4 %, a 20 mm layout at 21 %, 5 mm 1500 x 3000 sheets half empty. The pull-ahead (D045) only took later pieces of a model already on the sheet, or fillers (D167, "one model per sheet, like the operator"), and only from the same sheet size. His rule: fill a partly empty sheet from the rest of the week's plan, **same material + thickness**, nearest due first. A sheet still low after that is cut from a remnant; nothing is pulled from next week.

## Decision

1. **Any model (NR31 `pull_scope` = `any`).** The free space of every drawn sheet of a day takes later-day pieces of the week's plan of any model: nearest day first, then standard/shared drawings, the same models, other models; bigger parts first. `same_model_fillers` stays a setting.
2. **Any sheet size of the same material + thickness.** A piece of a 1220 x 2440 row may fill a 1500 x 3000 sheet (and back) when it fits. The pull row takes the sheet's size, and its sheets are counted in sheets of that size. The free nesting filler (#398) does the same: its own size first, and a filler row goes into one block only.
3. **Low-use sheets merged (NR42 `low_use` = 0.40).** In a block the emptiest sheet's pieces move into the other sheets' free space while a whole sheet empties, and the sheets still under NR42 are nested again together, kept only if fewer. A repeat layout is left alone (its programs were chosen, D072 / D180).
4. **Flagged, not pulled from next week.** A sheet still under NR42 is flagged "cut from a remnant": on the Nesting sheet's Review and in the DXF index (`use_pct`, `remnant`).

The existing limits stay: the day's sheets to issue never go up (NR14; since ADR 0047 a pulled row carries at most the block's spare sheets, so a whole-sheet day is filled too), a later day's sheets never go up, nothing is cut twice, and pulls come only from later days of the week (NR18).

## Considered options

- **Keep one model per sheet (D167).** Rejected: thick and GI sheets ran at 4-40 % because a week has few parts of one model in that thickness.
- **Pull from next week as well.** Rejected (Beda 12-12): the week's plan is the horizon; a remnant is cheaper than cutting next week's parts now.

## Consequences

- An operator sheet holds more models; the DXF index and Nesting sheet name each part's model and MO as before.
- W50 replay (thick plates 8-20 mm, rectangles): 44 sheets drawn → 34, sheets under 40 % 13 → 3. The whole week: 427 → 403 drawn, 483 → 465 issued.
- Nests and DXF of an old plan built again differ on purpose; set NR31 to `same_model_fillers` and NR42 to 0 for a like-for-like comparison.
- Transformers only. LV and MB have no cutting library (ADR 0026).
