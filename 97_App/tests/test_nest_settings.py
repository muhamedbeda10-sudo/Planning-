"""The nesting settings file (core/nest_settings.py) and the build's reader of it (engine nest_modes.settings): it lives in
the data volume, holds the user's options alone, and a changed library rule neither stops a build nor is hidden by it."""
import csv, json, os, shutil, sqlite3, subprocess, sys, tempfile, unittest

APP = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ROOT = os.path.dirname(APP)
PLAN = os.path.join(APP, 'engine', 'plan_build', 'plan')
sys.path.insert(0, APP)
from core import nest_settings as S     # noqa: E402

RULES = os.path.join(ROOT, S.RULES)


class Root:
    """a fresh copy of what the settings read of the code: the library's rules, and its settings file as given"""
    def __init__(self, old=None, data=None, **rules):
        self.dir = tempfile.mkdtemp(); self.cfg = dict(library_root=self.dir)
        os.makedirs(os.path.dirname(os.path.join(self.dir, S.RULES)))
        rows = list(csv.reader(open(RULES, encoding='utf-8', newline='')))
        for r in rows:
            if r and r[0] in rules: r[2] = str(rules[r[0]])
        with open(os.path.join(self.dir, S.RULES), 'w', encoding='utf-8', newline='') as f: csv.writer(f).writerows(rows)
        if old is None: shutil.copy(os.path.join(ROOT, S.REL_OLD), os.path.join(self.dir, S.REL_OLD))
        else: self.put(S.REL_OLD, old)
        if data: shutil.copytree(data, os.path.join(self.dir, '97_App', 'data'))

    def put(self, rel, vals):
        p = os.path.join(self.dir, rel); os.makedirs(os.path.dirname(p), exist_ok=True)
        json.dump(vals, open(p, 'w', encoding='utf-8'))

    def saved(self):
        return json.load(open(S.path(self.cfg), encoding='utf-8'))

    def build(self):
        """(values, rules) as a build on this root reads them: a process of its own, as the app starts it"""
        env = {k: v for k, v in os.environ.items() if k not in ('NEST_SETTINGS', 'CUT_PATH', 'SHEET_LIMIT')}
        r = subprocess.run([sys.executable, '-c', 'import json, nest_modes as M; s, _, r = M.settings([]); print(json.dumps([s, r]))'],
                           cwd=PLAN, env=dict(env, CL_ROOT=self.dir), capture_output=True, text=True, check=True)
        return json.loads(r.stdout)


OLD = {'cut_path': 'short', 'sheet_limit': 'none', '_about': 'x', 'gap': 0.0, 'edge': 3.0, 'edge_min': 1.5, 'nestbolt_seconds': 30,
       'seed': 1, 'nest_mode': 'hybrid'}      # a file of before 30-12: copies of the rules, a removed setting


class NestSettings(unittest.TestCase):
    def test_a_saved_setting_outlives_a_release(self):
        a = Root(); S.save(a.cfg, {'sheet_limit': 'pct:5'})
        b = Root(data=os.path.join(a.dir, '97_App', 'data'))                 # the new release: fresh code, the same data volume
        self.assertEqual(S.read(b.cfg)['values']['sheet_limit'], 'pct:5')
        self.assertEqual(b.build()[0]['sheet_limit'], 'pct:5')

    def test_a_copy_of_a_rule_stops_no_build_and_hides_no_rule(self):
        for place in (S.REL, S.REL_OLD):
            r = Root(NR23=0.5); r.put(place, OLD)
            self.assertEqual(r.build()[1]['edge_min'], '0.5')
            self.assertEqual(S.read(r.cfg)['values']['edge_min'], 0.5)
            self.assertEqual(r.build()[1]['edge_min'], '0.5')                # and after the app has read it
            S.save(r.cfg, {'cut_path': 'off', 'edge_min': 9})
            self.assertEqual(r.saved(), {'cut_path': 'off'})                 # the options alone
            self.assertEqual(S.read(r.cfg)['values']['edge_min'], 0.5)

    def test_the_old_file_is_copied_once(self):
        r = Root(old=dict(OLD, sheet_limit='zero_extra'))
        self.assertEqual(r.build()[0]['sheet_limit'], 'zero_extra')          # a build before the app made its own file
        S.read(r.cfg); self.assertEqual(r.saved(), {'sheet_limit': 'zero_extra'})
        r.put(S.REL_OLD, dict(OLD, sheet_limit='pct:9'))
        self.assertEqual(S.read(r.cfg)['values']['sheet_limit'], 'zero_extra')
        self.assertEqual(r.build()[0]['sheet_limit'], 'zero_extra')

    def test_an_option_left_alone_follows_the_library(self):
        a = Root(); S.save(a.cfg, dict(S.read(a.cfg)['values'], cut_path='off'))      # the screen sends every value back
        self.assertEqual(a.saved(), {'cut_path': 'off'})
        b = Root(data=os.path.join(a.dir, '97_App', 'data'), NR30='zero_extra')
        for vals in (S.read(b.cfg)['values'], b.build()[0]):
            self.assertEqual((vals['sheet_limit'], vals['cut_path']), ('zero_extra', 'off'))

    def test_a_save_is_audited_backed_up_and_checked(self):
        r = Root(); conn = sqlite3.connect(':memory:'); conn.row_factory = sqlite3.Row
        conn.execute('CREATE TABLE audit_log (id INTEGER PRIMARY KEY, ts, actor, table_name, row_key, op, before_json, after_json, source, note)')
        self.assertTrue(S.save(r.cfg, {'cut_path': 'off'}, conn=conn)['changed'])
        self.assertFalse(S.save(r.cfg, {'cut_path': 'off'}, conn=conn)['changed'])
        back = S.save(r.cfg, {'cut_path': 'short'}, conn=conn)
        self.assertEqual((back['changed'], r.saved()), (True, {}))           # back to the library's value
        rows = conn.execute('SELECT row_key, before_json, after_json FROM audit_log ORDER BY id').fetchall()
        self.assertEqual([tuple(x) for x in rows], [('97_App/data/nest_settings.json', None, '{"cut_path": "off"}'),
                                                    ('97_App/data/nest_settings.json', '{"cut_path": "off"}', '{}')])
        self.assertTrue(any(f.startswith('nest_settings_') for _, _, fs in os.walk(os.path.join(r.dir, '98_Backup')) for f in fs))
        for bad in ({'cut_path': 'long'}, {'sheet_limit': 'half'}, {'sheet_limit': 'pct:0'}):
            with self.assertRaises(ValueError): S.save(r.cfg, bad)
        with self.assertRaises(RuntimeError): S.save(r.cfg, {'cut_path': 'off'}, busy=True)
        self.assertEqual(r.saved(), {})

    def test_the_committed_file_holds_only_options(self):
        with open(os.path.join(ROOT, S.REL_OLD), encoding='utf-8') as f: keys = [k for k in json.load(f) if not k.startswith('_')]
        self.assertEqual(sorted(keys), sorted(S.OPTIONS))
        self.assertEqual(S._own(json.load(open(os.path.join(ROOT, S.REL_OLD), encoding='utf-8')), S._library(dict(library_root=ROOT))), {})


if __name__ == '__main__':
    unittest.main()
