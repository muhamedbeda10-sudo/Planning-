# Steel Fabrication cutting plan

Planning the cutting of transformer (TX) and LV sheet-metal parts on the Bodor lasers, from the weekly plan down to the nest of every sheet.

## Nesting

**Block**:
All the pieces one plan day cuts on one machine from one material, thickness and **Sheet size**; the unit that is nested.
_Avoid_: batch, job

**Sheet size**:
The stock plate the block is cut from, short side x long side in mm (1220x2440, 1500x3000).

**Unit**:
One transformer (or LV panel) of a model, in a plan row; its pieces of one thickness are the parts it needs times their quantity per unit.
_Avoid_: set, piece

**Repeat kit**:
The pieces of K **Units** of one model nested once and cut again and again; K is the **Kit size**.
_Avoid_: unit nest, template

**Kit size**:
How many **Units** one **Repeat kit** holds. The operator chooses it so the kit fills its sheets (3 units per sheet, or 3 units on 2 sheets).
_Avoid_: K (in prose), units per layout

**Rest nest**:
The nest of the pieces left after the last whole **Repeat kit** copy: units that do not make a whole kit and loose pieces.
_Avoid_: tail nest, remainder

**Cutting program**:
One distinct sheet layout; every sheet with the same parts in the same places is the same program.
_Avoid_: layout (alone), nest result

**Operator pattern**:
A sheet layout the operator really cut in CypNest for a model and thickness: which pieces of how many **Units**, where, on which **Sheet size**, at what **Utilization**.
_Avoid_: old nest, template

**Pattern library**:
All **Operator patterns**, found by **Sheet size** and thickness. A pattern is reused as it is when all its pieces are the same parts (same size and shape, any model) as parts to be cut now; for a new model the nearest model's pattern is the target to match.
_Avoid_: nest library (that name is the index of operator nest files)

**Filler**:
A small part (arrester bracket, pushing plate, support plate, earthing, 5 mm cable box welding part) that never opens a sheet of its own; it goes into free space.

**Part-in-hole**:
A small piece placed inside the cut-out of a bigger piece (the top plate window, a pressing beam window).
_Avoid_: part-in-part, nesting inside

**Edge**:
The strip along the sheet border that no piece may enter.
_Avoid_: margin, plate margin (CypNest's word)

**Common line**:
Two pieces touching with gap 0, so one cut separates both.

**Utilization**:
True area of the pieces on a sheet divided by the sheet area (CypNest's definition).
_Avoid_: efficiency, yield

**Split piece**:
One drawn part cut as two smaller pieces to be welded back, as the operator sometimes does to fit a sheet. Only cut when the drawing or library has the two pieces.

## Planning

**Plan method**:
How the days of a plan are chosen: As file, Batch by model, Complete sets, Least scrap (automatic), or **Manual**.
_Avoid_: objective, mode

**Manual plan**:
A plan whose days Beda chooses himself in the editor (D190): the engine checks it and builds it like any other plan.
_Avoid_: hand plan, custom plan

**Day layout**:
The units of each order line on each day of a **Manual plan**, in Beda's order inside the day (`manual_days` in the plan's parameters).
_Avoid_: layout (alone: a sheet's layout is a **Cutting program**), draft (the day layout saved before building), arrangement

**Order line**:
One model + SO + MO of the demand, with its open units of CF / TC / TN / CB.
_Avoid_: row, order (alone)
