# The machines a plan may put work on (#256, ADR 0033; Plant setup owns the machine list, ADR 0014). The runner reads
# Plant setup and passes each plan code's record as PLAN_MACHINES: {plan code: {active, thk: [thinnest, thickest] mm, an
# open end = null, speed: its cutting speed setting in %, null = 100, handling: min a 1220 x 2440 sheet, null = 0}} (#492, ADR 0054;
# speed #493, ADR 0057; handling #526, ADR 0068; a build
# made before them kept the active flag alone: {plan code: active}, still read). plan.py keeps it in machines.json beside its rows, so the later steps of the build (release_check2, a nesting
# re-run) read the same list. No list (Production Control not connected, no plan codes in Plant setup, a build made
# before #256) = every machine and every thickness, as before.
import json, os

CODE = {'Bodor 1': 'BOD1', 'Bodor 2': 'BOD2', 'Hegstar': 'HEG', 'Saw': 'SAW', 'Fin machine': 'FIN'}   # lib/domain/cutPlan.ts
BODORS = ('Bodor 1', 'Bodor 2')
FILE = 'machines.json'
INACTIVE, UNKNOWN = 'inactive in Plant setup', 'not in Plant setup'


def _records(ms):
    """the list as every helper here reads it: one record per plan code (a build made before #492 kept the active flag
    alone: no thickness range)"""
    return ms and {c: v if isinstance(v, dict) else {'active': bool(v)} for c, v in ms.items()}


def from_env():
    """PLAN_MACHINES of this build, kept in machines.json for its later steps; None = not known"""
    s = os.environ.get('PLAN_MACHINES', '').strip()
    ms = json.loads(s) if s else None
    with open(FILE, 'w', newline='\n') as f:
        json.dump(ms, f, indent=1, sort_keys=True)
    return _records(ms)


def load():
    """the list the build was made with (machines.json), None = not known"""
    if not os.path.exists(FILE):
        return None
    with open(FILE) as f:
        return _records(json.load(f))


def cuts(machine, thk, ms):
    """Plant setup's thickness range of the machine holds this plate thickness (#492, ADR 0054). No list, no plan code
    there or no range typed = it does"""
    lo, hi = (ms or {}).get(CODE.get(machine), {}).get('thk') or (None, None)
    return (lo is None or thk >= lo) and (hi is None or thk <= hi)


def speed(machine, ms):
    """the share of its parameter speed the machine really cuts at: Plant setup's "Cutting speed (%)" (#493, ADR 0057).
    No list, no plan code there or nothing typed = 1"""
    pct = (ms or {}).get(CODE.get(machine), {}).get('speed')
    return pct / 100 if pct else 1.0


def handling(machine, ms):
    """the minutes the machine takes to load, unload and handle one 1220 x 2440 sheet: Plant setup's "Handling (min / sheet)"
    (#526, ADR 0068), since ADR 0110 machines.csv's handling_min_sheet: 8 on both lasers, from the plant's one timed sheet
    and the owner's answer (30-12). No list, no plan code there or nothing typed = 0 (the cut and the pierces alone)"""
    v = (ms or {}).get(CODE.get(machine), {}).get('handling')
    return float(v) if v else 0.0


def off(machine, ms, thk=None):
    """why the plan may not put work on this machine (thk = the plate thickness of a laser row), '' when it may"""
    if ms is None:
        return ''
    code = CODE.get(machine)
    if code not in ms:
        return UNKNOWN
    if not ms[code]['active']:
        return INACTIVE
    return '' if thk is None or cuts(machine, thk, ms) else f'does not cut {thk:g} mm in Plant setup'


def inactive(machine, ms):
    """Plant setup has the machine and has it switched off: no work goes on it (one with no plan code still gets work)"""
    return off(machine, ms) == INACTIVE


def lasers(ms):
    """the Bodors the assignment uses: all but the inactive ones; all inactive = both, so the plan is still made and its
    release check fails on every row"""
    return [m for m in BODORS if not inactive(m, ms)] or list(BODORS)


def share(weights, can):
    """One day's nest groups between the lasers. weights = {laser: {group: weight}}, a (model, thk) group's weight on
    EACH laser (its minutes there; its sheets when the library has no laser parameters), the groups in the plan's order;
    can(thk) = the lasers a group of that thickness may go on (none = it stays planned on all of them, ADR 0054; the
    caller flags it). The heaviest group first (ties in the given order), each
    on the laser that would finish it first, a thickness kept on the laser that already cuts it while that costs under
    120; then whole groups move or swap between the most and the least loaded laser while the heavier one gets lighter.
    The weights only share the groups, never a day or a quantity. -> {group: laser}, in the order they were placed"""
    ld = {k: 0.0 for k in weights}; th = {k: set() for k in weights}; asg = {}
    may = lambda t: can(t) or list(weights)
    groups = sorted(next(iter(weights.values()), {}), key=lambda g: -max(w[g] for w in weights.values()))
    for g in groups:
        t = g[1]
        o = sorted(may(t), key=lambda k: ld[k] + weights[k][g]); a, b = o[0], o[-1]
        k = b if t in th[b] and t not in th[a] and ld[b] + weights[b][g] - ld[a] < 120 else a
        ld[k] += weights[k][g]; th[k].add(t); asg[g] = k
    for _ in range(200 if len(weights) > 1 else 0):
        o = sorted(ld, key=lambda k: -ld[k]); a, b = o[0], o[-1]; best = None; cur = ld[a]
        for g1 in groups:
            if asg[g1] != a or b not in may(g1[1]): continue
            nm = max(ld[a] - weights[a][g1], ld[b] + weights[b][g1])
            if nm < cur - 0.5 and (best is None or nm < best[0]): best = (nm, g1, None)
            for g2 in groups:
                if asg[g2] != b or weights[a][g2] >= weights[a][g1] or a not in may(g2[1]): continue
                nm = max(ld[a] - weights[a][g1] + weights[a][g2], ld[b] + weights[b][g1] - weights[b][g2])
                if nm < cur - 0.5 and (best is None or nm < best[0]): best = (nm, g1, g2)
        if not best: break
        _, g1, g2 = best
        ld[a] -= weights[a][g1]; ld[b] += weights[b][g1]; asg[g1] = b
        if g2 is not None: ld[b] -= weights[b][g2]; ld[a] += weights[a][g2]; asg[g2] = a
    return asg


# a profile / rod line of the plan (plan.py writes it by these names, other.json `prof`): the columns of the frame its
# readers make of the lines, so a plan with no such line (its profile pieces all cut already, ADR 0071) is an empty
# frame with the lines' columns
PROFILE_LINE = ['day', 'machine', 'model', 'so', 'mo', 'assy', 'part', 'size', 'units', 'qty', 'conf', 'note']
FIN_LINE = ['day', 'model', 'so', 'mo', 'assy', 'part', 'size', 'units', 'qty', 'uom']           # a plan of drawn models alone has no fins
SPLIT_OVER = 0.6           # a day is split by units only while one laser holds more than this share of its work
LINE_UNITS = 'line_units'  # #550: the column of a split plan's rows with the units the row's order line cuts that day


def line_units(rows):
    """the column of plan rows to count a day's units by: the units of the row's order line (a plan that splits a heavy
    BoM between the lasers by units, ADR 0070, where a row's own `units` are its laser's share), else the rows' `units`"""
    return LINE_UNITS if LINE_UNITS in rows.columns else 'units'


def split(weights, asg, units, can):
    """#550 (ADR 0070, Beda 12-12 "split by units"): share() gives a (model, thk) group whole to one laser, so a BoM that
    is most of a day leaves that laser with the day. After it, while one laser holds more than SPLIT_OVER of the day's
    weight, its heaviest group another laser cuts is split by UNITS: units(group) = the group's units in the plan's
    order, each {laser: its weight there} (a unit = every piece of it in that thickness, so it stays whole on one
    laser; () = the group may not be split). The units are tried from the end of that list: one goes to the least
    loaded laser that cuts the thickness when that leaves it under the heavier laser's load (a unit too heavy to move
    is passed over, the ones before it are still tried); the first unit stays. A group is split once.
    -> {group: (laser, [the places in units(group) of the units that go to that laser])}"""
    ld = {k: sum(w[g] for g, on in asg.items() if on == k) for k, w in weights.items()}
    out, tried = {}, set()
    while len(ld) > 1:
        a = max(ld, key=ld.get)
        if ld[a] <= SPLIT_OVER * sum(ld.values()): break
        for g in sorted((g for g, on in asg.items() if on == a and g not in tried), key=lambda g: -weights[a][g]):
            tried.add(g)
            others = [k for k in can(g[1]) or () if k != a]; us = units(g) if others else ()
            if len(us) > 1: break
        else: break
        b = min(others, key=lambda k: (ld[k], k)); moved = []
        for i in range(len(us) - 1, 0, -1):
            if ld[b] + us[i][b] < ld[a]:
                ld[a] -= us[i][a]; ld[b] += us[i][b]; moved.append(i)
        if moved: out[g] = (b, moved[::-1])
    return out


def pick(machine, ms):
    """a part Hegstar or Saw can make goes to the other one when its own is inactive and the other is not"""
    other = 'Saw' if machine == 'Hegstar' else 'Hegstar'
    return other if inactive(machine, ms) and not inactive(other, ms) else machine


def unused(ms):
    """active plan codes in Plant setup that the plan build cannot put work on yet (a new machine)"""
    return sorted(c for c, r in (ms or {}).items() if r['active'] and c not in CODE.values())
