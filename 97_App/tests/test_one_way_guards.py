"""ADR 0073 (#464) guards: the nesting has one way and one place that says so, and the engine holds no script that
nothing runs.

  python -m pytest 97_App/tests/test_one_way_guards.py
"""
import ast
import os
import re
import unittest

APP = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ENG = os.path.join(APP, 'engine')
SKIP_DIRS = {'tests', 'node_modules', 'out', '.next', '__pycache__', 'data', 'nest_cache'}

# the switches that chose a way to nest, removed with the ways themselves: none comes back under its old name
REMOVED = ('NEST_MODE', 'REPEAT_EXTRA_MAX', 'NEST_EDGE', 'NEST_SPARROW_DAYS', 'NEST_LOOP', 'NEST_METHODS', 'NestMethodPicker')
# `nest_mode` is no setting any more: the engine writes the one mode with every block (nest_modes.MODE, nesting.py) and
# the settings file takes in the known options only
LAB = 'nestlab'      # the Nesting lab (docs/nesting/): a package of its own, never part of a plan (NestingLabApart below)
NEST_MODE_FILES = {'engine/plan_build/plan/nest_modes.py', 'engine/plan_build/plan/nesting.py'}

# Engine scripts a person runs by hand, each with why it stays. Nothing else in the engine may be without a caller.
HAND_RUN = {
    # the library's generators (ERP export -> A.pkl / B.pkl -> parts -> the library files), in this order; plan.py
    # still reads A.pkl / B.pkl, so they stay until the assemblies and ERP lines are library tables (#466)
    'plan_build/build.py': 'generator 1: ERP export -> A.pkl / B.pkl (#466)',
    'plan_build/erp.py': 'the ERP reader of build.py (#466)',
    'plan_build/parts.py': 'generator 2: the parts of every model (#466)',
    'plan_build/cb_parts.py': 'the conservator / cable box parts of parts.py (#466)',
    'plan_build/geom_apply.py': 'generator 3: the size decisions applied to the parts (#466)',
    'plan_build/part_ids.py': 'the part ids of geom_apply.py and lib.py (#466)',
    'plan_build/excel.py': 'generator 4: the component master workbook (#466)',
    'plan_build/lib.py': 'generator 5: the library files (#466)',
    # the check of a built plan against its demand file (README_APP.md, the scheduler's own tests)
    'scheduler/verify_plan.py': 'the P1 verification matrix, run by hand on a plan folder',
}


def _files(root, exts):
    for d, dirs, names in os.walk(root):
        dirs[:] = [x for x in dirs if x not in SKIP_DIRS]
        for n in names:
            if n.endswith(exts): yield os.path.join(d, n)


def _read(path):
    return open(path, encoding='utf-8-sig', errors='replace').read()


def _rel(path, root=APP):
    return os.path.relpath(path, root).replace(os.sep, '/')


class OneWayToNest(unittest.TestCase):
    def test_no_removed_switch_comes_back(self):
        """a removed switch of the nesting (environment name, methods table, picker) is named nowhere in the planner's code"""
        pat = re.compile(r'\b(' + '|'.join(REMOVED) + r')\b')
        hits = [f'{_rel(f)}: {m.group(1)}' for f in _files(APP, ('.py', '.ts', '.tsx'))
                for m in [pat.search(_read(f))] if m]
        self.assertEqual(hits, [])

    def test_the_mode_has_one_resolver(self):
        """the mode is nest_modes.MODE (its values: the engine's test_nest_modes): no other file names `nest_mode` or the
        mode's value (the lab compares ways of its own and builds no plan)"""
        named = {_rel(f) for f in _files(APP, ('.py',)) if re.search(r'\bnest_mode\b', _read(f))}
        self.assertEqual(named - NEST_MODE_FILES, set())
        literal = {_rel(f) for f in _files(APP, ('.py',)) if re.search(r"['\"]repeat_first['\"]", _read(f)) and not _in_lab(f)}
        self.assertEqual(literal, {'engine/plan_build/plan/nest_modes.py'})


def _in_lab(path):
    return _rel(path, ENG).startswith(LAB + '/')


def _engine_scripts():
    """the scripts of a plan, imported by their bare name from sys.path; the lab's modules are imported through their package"""
    return sorted(f for f in _files(ENG, ('.py',)) if not _in_lab(f))


_SCRIPT = re.compile(r'(?<![\w.])(\w+)\.py\b')


def _names(path, by_name):
    """the engine scripts a file names in code: a module it imports (an engine script is imported by its own name, from
    sys.path; the app's package `core` has modules of the same names and is no engine script), or a string that is not a
    docstring and holds '<name>.py'. by_name = {script name: path}, the names unique (test below)."""
    docs, mods, text = set(), set(), []
    for n in ast.walk(ast.parse(_read(path))):
        if isinstance(n, ast.Expr) and isinstance(n.value, ast.Constant): docs.add(id(n.value))
        elif isinstance(n, ast.Import): mods |= {a.name.split('.')[0] for a in n.names}
        elif isinstance(n, ast.ImportFrom) and not n.level and n.module: mods.add(n.module.split('.')[0])
        elif isinstance(n, ast.Constant) and isinstance(n.value, str): text.append(n)
    mods.discard('core')
    mods |= {m for t in text if id(t) not in docs for m in _SCRIPT.findall(t.value)}
    return {by_name[m] for m in mods if m in by_name} - {path}


class NoScriptWithoutACaller(unittest.TestCase):
    def test_every_engine_script_is_run_by_the_app(self):
        """every engine script is reached from the app (app.py, core, tools), straight or through another engine
        script, or is on the short list of scripts run by hand, each with its reason"""
        scripts = _engine_scripts()
        by_name = {os.path.basename(f)[:-3]: f for f in scripts if os.path.basename(f) != 'clroot.py'}
        todo = set()
        for f in _files(APP, ('.py',)):
            if not f.startswith(ENG + os.sep): todo |= _names(f, by_name)
        seen = set()
        while todo:
            f = todo.pop()
            if f in seen: continue
            seen.add(f); todo |= _names(f, by_name) - seen
        dead = {_rel(f, ENG) for f in by_name.values()} - {_rel(f, ENG) for f in seen}
        self.assertEqual(dead - set(HAND_RUN), set(), 'an engine script nothing runs: delete it, or list it in HAND_RUN with why')
        # the list never outlives its scripts: one that is gone, or that the app runs now, leaves it
        self.assertEqual(set(HAND_RUN) - dead, set(), 'a HAND_RUN script is gone or has a caller now: take it off the list')


    def test_every_engine_script_has_its_own_name(self):
        """an engine script is imported by its name alone (sys.path), so two scripts of one name are one too many: the
        caller reaches one of them and the other is dead or a copy to keep in step (clroot.py, the paths of each folder,
        excepted)"""
        names = [os.path.basename(f) for f in _engine_scripts() if os.path.basename(f) != 'clroot.py']
        self.assertEqual(sorted({n for n in names if names.count(n) > 1}), [])


def _lab_imports(path):
    """the lab's modules a lab file imports, as paths from engine/ ('nestlab/place/rects.py')"""
    pkg = _rel(path, ENG).split('/')[:-1]
    out = set()
    for n in ast.walk(ast.parse(_read(path))):
        if isinstance(n, ast.Import): names = [a.name.split('.') for a in n.names]
        elif isinstance(n, ast.ImportFrom):
            head = pkg[:len(pkg) - n.level + 1] if n.level else []
            head = head + (n.module.split('.') if n.module else [])
            names = [head] + [head + [a.name] for a in n.names]
        else: continue
        for parts in names:
            if parts[:1] != [LAB]: continue
            for k in range(1, len(parts) + 1):          # a module's packages run too
                for f in ('/'.join(parts[:k]) + '.py', '/'.join(parts[:k]) + '/__init__.py'):
                    if os.path.isfile(os.path.join(ENG, f)): out.add(f)
    return out


class NestingLabApart(unittest.TestCase):
    def test_a_plan_reads_the_lab_through_one_door(self):
        """a plan calls one part of the lab, its ways of laying a block and the choice between them, through one script
        (nest_ways.py, R12 of the sheet laser's plan); its other users are the lab's own service in the app, the
         projects, which have a drawing read by it (T015), and the bench's lane that
        measures it (D243), which nothing but the bench itself reaches"""
        users = {_rel(f) for f in _files(APP, ('.py',)) if not _in_lab(f) and re.search(r'\bnestlab\b', _read(f))}
        self.assertEqual(users, {'core/nest_lab.py', 'core/projects.py', 'engine/plan_build/plan/nest_ways.py', 'engine/runner/run_thu.py', 'tools/nest_bench/lab_lane.py',
                                 'engine/plan_build/plan/nest_modes.py'})        # run_thu.py: the build record's list of files; nest_modes.py: in its words alone
        self.assertNotRegex(_read(os.path.join(ENG, 'plan_build', 'plan', 'nest_modes.py')), r'(?m)^[^#"]*(from|import|-m)\s+nestlab')
        door = set(re.findall(r'^\s*(?:from|import) (nestlab[.\w]*)', _read(os.path.join(ENG, 'plan_build', 'plan', 'nest_ways.py')), re.M))
        self.assertEqual(door, {'nestlab.place', 'nestlab.place.settle', 'nestlab.place.strips', 'nestlab.produce', 'nestlab.produce.rows', 'nestlab.produce.strategy', 'nestlab.produce.ways',
                                'nestlab.rules'})
        lane = {_rel(f) for f in _files(APP, ('.py',)) if re.search(r'\blab_lane\b', _read(f))}
        self.assertEqual(lane, {'tools/nest_bench/bench.py'})

    def test_every_lab_module_is_reached(self):
        """every module of the lab is reached from one of its programs (python -m nestlab.<part>) or its library door"""
        files = {_rel(f, ENG) for f in _files(os.path.join(ENG, LAB), ('.py',))}
        todo = {f for f in files if f.endswith('/__main__.py')}
        self.assertTrue(todo)
        seen = set()
        while todo:
            f = todo.pop()
            if f in seen: continue
            seen.add(f); todo |= _lab_imports(os.path.join(ENG, f)) - seen
        self.assertEqual({f for f in files - seen if not f.endswith('/__init__.py')}, set())


if __name__ == '__main__':
    unittest.main()
