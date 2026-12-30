# The bench's lane of the lab engine (engine/nestlab): the pieces of one order, laid whole by the lab's own defaults
# (Config: strategy, seconds, seed), so the lab is measured against the plan's engine and the operator on the same pieces.
import os, sys, time


def lay(cl, types, units, sheet, least_margin, low_use):
    """types: [{key, pcs, geom}], geom = the operator's own outline with its holes. -> what bench.py writes of a result."""
    sys.path.insert(0, os.path.join(cl, '97_App', 'engine'))
    from nestlab.copilot.lab import Config
    from nestlab.place import Need, Nestbolt, Rectangles
    from nestlab.produce import PRESETS, Order, Search, produce
    from nestlab.rules import Profile, Shape, Sheet
    c = Config('', units)
    shapes = {t['key']: Shape.of_polygon(t['key'], t['geom']) for t in types}
    each = [Need(shapes[t['key']], t['pcs'] // units) for t in types if t['pcs'] >= units]
    extra = [Need(shapes[t['key']], t['pcs'] % units) for t in types if t['pcs'] % units]
    if not each: units, each, extra = 1, [Need(shapes[t['key']], t['pcs']) for t in types], []      # fewer pieces than units: laid once, whole
    w, h = sheet
    order = Order(Sheet(float(max(w, h)), float(min(w, h))), each, units,
                  Profile.from_rules(os.path.join(cl, '10_TX_Library', 'nesting', 'tx_nest_rules.csv')), extra)
    engines = [Rectangles(), *([Nestbolt()] if os.path.isfile(os.environ.get('NESTBOLT', '')) else [])]
    strategy = next(s for s in PRESETS if s.name == c.strategy)
    t0 = time.time()
    r, _ = produce(order, strategy, engines, how=Search(c.seed, c.seconds, least_margin))
    area = {k: s.polygon.area for k, s in shapes.items()}
    use = [(sum(area[n] * q for n, q in p.pieces.items()) / (w * h), p.runs) for p in r.programs]
    return dict(sheets=r.sheets, programs=r.unique, weak=sum(n for u, n in use if u < low_use), runtime_s=round(time.time() - t0, 1),
                engine='+'.join(e.name for e in engines), kit=r.kit, note='; '.join(r.notes), n_bad=sum(len(p.report.violations) * p.runs for p in r.programs),
                bad=[str(v) for p in r.programs for v in p.report.violations][:5], pieces=sum(r.made.values()), placed_ok=r.ok,
                edge=min(p.run.job.profile.margins.left for p in r.programs), seconds=c.seconds)
