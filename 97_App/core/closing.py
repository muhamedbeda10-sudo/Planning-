"""Which program is cut first, so that whole assemblies come off the lasers as early as they can (D259): the delivery date first,
then the order that closes most assemblies soonest. The same programs, sheets and days: only their order changes.

A part is one of (model, assembly, part, thickness); its pieces serve any order of that model, the order with the nearest date
first. unit = one assembly of one order: dict(model, mo, assy, day, due, needs {part: how many of it have to be cut in all before
this one has its own}). program = dict(laser, plate, minutes (one sheet), runs, pieces {part: on one sheet}). Laser parts only: what
the saw cuts is not looked at."""
import collections, math

LOOKS = 1500                    # orders looked at for a day: about a second
CHANGE = 15                     # minutes, over all the assemblies together, that one more change of plate on a laser has to win


def _queue(lines): return sorted(lines, key=lambda l: (l['day'], l['due'], l['mo'], l['model'], l['assy']))


def units(lines):
    """the assemblies of these lines, the nearest first. line = dict(model, mo, assy, day, due, units, parts {part: (still to cut, cut before the plan)})"""
    out, before = [], collections.Counter()
    for l in _queue(lines):
        n = max(1, l['units'])
        for j in range(n):
            own = {k: math.ceil((j + 1) * (q + had) / n) - had for k, (q, had) in l['parts'].items()}
            out.append(dict({k: l[k] for k in ('model', 'mo', 'assy', 'day', 'due')}, needs={k: before[k] + x for k, x in own.items() if x > 0}))
        for k, (q, _) in l['parts'].items(): before[k] += q
    return out


def state(lines, have):
    """the lines with what the pieces cut so far make of them: whole = its assemblies that lack nothing, lacks = {part: pieces still to come}"""
    out, before = [], collections.Counter()
    for l in _queue(lines):
        n = max(1, l['units']); whole = n; lacks = {}
        for k, (q, had) in l['parts'].items():
            got = min(q, max(0, have.get(k, 0) - before[k])); before[k] += q
            if q + had: whole = min(whole, (got + had) * n // (q + had))
            if got < q: lacks[k] = q - got
        out.append(dict(l, units=n, whole=whole, lacks=lacks))
    return out


def pieces(programs):
    """{part: pieces} of all the sheets of these programs"""
    have = collections.Counter()
    for p in programs:
        for k, q in p['pieces'].items(): have[k] += q * p['runs']
    return have


class Day:
    """the programs of one day and the assemblies it can make whole; have = what was cut on the days before it. One that is planned for an
    earlier day stands before one of a later day whose pieces were pulled ahead, then the nearest delivery first"""
    def __init__(self, programs, todo, have):
        self.P = programs; self.min = [p['minutes'] or 1.0 for p in programs]; wants = collections.defaultdict(set); self.need = []
        made = pieces(programs)
        for u in todo:
            m = {k: n - have[k] for k, n in u['needs'].items() if n > have[k]}
            if not m or any(made[k] < n for k, n in m.items()): continue        # whole already, or not to be closed by this day
            self.need.append((u, m))
            for k, n in m.items(): wants[k].add(n)
        self.wants = {k: sorted(v) for k, v in wants.items()}; self.dues = sorted({(u['day'], u['due']) for u, _ in self.need})
        self.rank = [self.dues.index((u['day'], u['due'])) for u, _ in self.need]
        self.on = {k: [i for i, p in enumerate(programs) if p['pieces'].get(k)] for k in self.wants}

    def times(self, order):
        """when each assembly is whole, in minutes from the start of the day, the lasers side by side"""
        start, clock = {}, collections.Counter()
        for i in order: start[i] = clock[self.P[i]['laser']]; clock[self.P[i]['laser']] += self.min[i] * self.P[i]['runs']
        at = {}
        for k, ns in self.wants.items():
            ev = sorted((start[i] + self.min[i] * r, self.P[i]['pieces'][k]) for i in self.on[k] for r in range(1, self.P[i]['runs'] + 1)) if len(self.on[k]) > 1 else None
            if ev is None:
                i = self.on[k][0]; q = self.P[i]['pieces'][k]
                for n in ns: at[k, n] = start[i] + self.min[i] * math.ceil(n / q)
                continue
            h = 0; it = iter(ev); t = 0
            for n in ns:
                while h < n: t, q = next(it); h += q
                at[k, n] = t
        return [max(at[x] for x in m.items()) for _, m in self.need]

    def closes(self, order):
        """{position: the assemblies that are whole when that program is done, and were not before}"""
        clock, end = collections.Counter(), []
        for i in order: clock[self.P[i]['laser']] += self.min[i] * self.P[i]['runs']; end.append((clock[self.P[i]['laser']], len(end), i))
        have, left, out = collections.Counter(), list(self.need), {}
        for _, _, i in sorted(end):
            have.update({k: q * self.P[i]['runs'] for k, q in self.P[i]['pieces'].items()})
            now = [u for u, m in left if all(have[k] >= n for k, n in m.items())]; left = [(u, m) for u, m in left if any(have[k] < n for k, n in m.items())]
            if now: out[i] = now
        return out

    def changes(self, order):
        """how often a laser goes to another plate (material and thickness)"""
        last, n = {}, 0
        for p in map(self.P.__getitem__, order): n += last.get(p['laser'], p['plate']) != p['plate']; last[p['laser']] = p['plate']
        return n

    def cost(self, order):
        out = [float(CHANGE * self.changes(order))] * len(self.dues)
        for r, t in zip(self.rank, self.times(order)): out[r] += t
        return out

    def first(self):
        """always the assembly that can be whole soonest among those of the nearest date, with the programs it still lacks"""
        order, left = [], list(range(len(self.P))); have = collections.Counter(); clock = collections.Counter(); todo = list(range(len(self.need)))
        while todo and left:
            best = None; near = min(self.rank[u] for u in todo)
            for u in todo:
                if self.rank[u] != near: continue
                h, take, c = {}, [], collections.Counter()
                for k, n in self.need[u][1].items():
                    miss = n - have[k] - sum(self.P[i]['pieces'].get(k, 0) * self.P[i]['runs'] for i in take)
                    for i in sorted((i for i in self.on[k] if i in left and i not in take), key=lambda i: self.min[i] * self.P[i]['runs']):
                        if miss <= 0: break
                        take.append(i); miss -= self.P[i]['pieces'][k] * self.P[i]['runs']
                for i in take: c[self.P[i]['laser']] += self.min[i] * self.P[i]['runs']
                t = max((clock[l] + x for l, x in c.items()), default=0)
                if best is None or t < best[0]: best = (t, take)
            for i in best[1]: order.append(i); left.remove(i); clock[self.P[i]['laser']] += self.min[i] * self.P[i]['runs']; have.update({k: q * self.P[i]['runs'] for k, q in self.P[i]['pieces'].items()})
            todo = [u for u in todo if any(n > have[k] for k, n in self.need[u][1].items())]
        return order + left

    def best(self, looks=LOOKS):
        """the positions of the programs in the order to cut them; the one they came in when nothing is better"""
        came = list(range(len(self.P)))
        if not self.need: return came
        now = min((self.first(), came), key=self.cost); cost = self.cost(now); seen = 0; moved = True
        while moved and seen < looks:
            moved = False
            for i in list(now):         # each program put at every other place of its laser: the best place is kept
                mine = [x for x in now if self.P[x]['laser'] == self.P[i]['laser']]; rest = [x for x in now if x not in mine]; others = [x for x in mine if x != i]
                for at in range(len(others) + 1):
                    if others[:at] + [i] + others[at:] == mine: continue
                    seen += 1; z = others[:at] + [i] + others[at:] + rest; c = self.cost(z)
                    if c < cost: now, cost, moved = z, c, True
                if seen >= looks: break
        return now
