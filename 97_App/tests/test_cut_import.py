"""core/cut_import.py: the actual cuts of an accepted plan by a file, in place of typing them."""
import io, os, sys, tempfile, unittest, zipfile
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import openpyxl
from core import backlog, cut_import, db

ROWS = [('M1', '0101', '0042', 'TC'), ('M1', '0101', '0042', 'TN'), ('M2', '=S2', 'MO2', 'CF')]
STATE = "SELECT plan_id, model, so, mo, assy, planned_units, cut_units, open_units, status, cut_source, cut_confidence, actual_at IS NULL FROM open_demand ORDER BY 1, 2, 3, 4, 5"


class CutFile(unittest.TestCase):
    def setUp(self): self.c = self.store()

    def store(self):
        d = tempfile.TemporaryDirectory(); self.addCleanup(d.cleanup); self.d = d.name
        c = db.connect(':memory:'); self.addCleanup(c.close); db.migrate(c)
        with open(os.path.join(self.d, 'demand_all.csv'), 'w', encoding='utf-8', newline='') as f:
            f.write('model,so,mo,assy,open_units,source,due,kind\n' + ''.join(f'{m},{s},{o},{a},4,weekly plan,2026-12-05,new\n' for m, s, o, a in ROWS))
        backlog.record_plan(c, 'P1', self.d)
        return c

    def state(self, c=None): return [tuple(r) for r in (c or self.c).execute(STATE)]

    def file(self, *cut, edit=None):
        """the template with the cuts typed in, in the rows' order, saved by Excel; edit(sheet) changes it further"""
        wb = openpyxl.load_workbook(io.BytesIO(cut_import.workbook(cut_import.template(self.c, 'P1')))); ws = wb.active
        col = [c.value for c in ws[1]].index('cut') + 1
        for i, n in enumerate(cut, 2): ws.cell(i, col).value = n
        if edit: edit(ws)
        out = io.BytesIO(); wb.save(out)
        return out.getvalue()

    def apply(self, f, dry_run=False): return cut_import.apply(self.c, 'P1', f, 'Beda', dry_run)

    def test_the_template_is_every_open_row_with_an_empty_cut(self):
        t = cut_import.template(self.c, 'P1')
        self.assertEqual([tuple(r[k] for k in backlog.KEY) for r in t], ROWS)
        self.assertEqual([(r['plan_id'], r['planned_units'], r['cut']) for r in t], [('P1', 4, None)] * 3)
        self.assertEqual({r['seen'] for r in t}, {backlog.actuals(self.c, 'P1', self.d)['seen']})      # the screen's own mark
        ws = openpyxl.load_workbook(io.BytesIO(cut_import.workbook(t))).active
        self.assertEqual([c.value for c in ws[1]], list(cut_import.COLS))
        self.assertEqual((ws.cell(2, 3).value, ws.cell(2, 4).value, ws.cell(4, 3).value, ws.cell(4, 3).data_type), ('0101', '0042', '=S2', 's'))
        with self.assertRaises(FileNotFoundError): cut_import.template(self.c, 'P9')

    def test_the_file_gives_the_records_typing_gives(self):
        typed = self.store()
        backlog.set_actuals(typed, 'P1', [dict(zip(backlog.KEY, k), cut=n) for k, n in zip(ROWS, (4, 1, 0))])
        before, f = self.state(), self.file(4, 1, 0)
        dry = self.apply(f, dry_run=True)
        self.assertEqual(self.state(), before)                                           # a dry run writes nothing
        self.assertEqual((dry['ok'], dry['applied'], dry['units']), (True, False, dict(cut_before=0, cut=5, open_before=12, open_after=7)))
        self.assertEqual([(r['assy'], r['planned_units'], r['cut_before'], r['cut'], r['open_after']) for r in dry['rows']],
                         [('TC', 4, None, 4, 0), ('TN', 4, None, 1, 3), ('CF', 4, None, 0, 4)])
        r = self.apply(f)
        self.assertEqual((r['ok'], r['applied'], r['updated'], r['units']), (True, True, 3, dry['units']))
        self.assertEqual(self.state(), self.state(typed))
        self.assertEqual(self.c.execute("SELECT COUNT(*) FROM audit_log WHERE note LIKE '%Beda (cut file)%'").fetchone()[0], 3)

    def test_the_same_file_twice_changes_nothing(self):
        f = self.file(4, 1, 0); self.apply(f); after = self.state()
        r = self.apply(f)
        self.assertEqual((r['ok'], r['stale'], r['applied']), (False, True, False)); self.assertEqual(self.state(), after)

    def test_one_wrong_row_refuses_the_whole_file_and_each_is_named(self):
        before = self.state()
        def add(ws): ws.append(['P1', 'M9', 'S9', 'MO9', 'CF', 4, 1, ws.cell(2, 8).value])
        def twice(ws): ws.append([c.value for c in ws[2]])
        for cut, edit, named in (((4, None, 5), None, [(3, 'TN', 'no actual cut'), (4, 'CF', "from 0 to 4, got '5'")]),
                                 ((4, 1.5, -1), None, [(3, 'TN', '1.5'), (4, 'CF', '-1')]), ((4, True, 'all'), None, [(3, 'TN', 'True'), (4, 'CF', 'all')]),
                                 ((4, 1, 0), add, [(5, 'CF', 'no such row')]), ((4, 1, 0), twice, [(5, 'TC', 'twice')]),
                                 ((4, 1, 0), lambda ws: ws.delete_rows(3), [(None, 'TN', 'not in the file')]),
                                 ((4, 1, 0), lambda ws: setattr(ws.cell(3, 1), 'value', 'P2'), [(3, 'TN', 'a row of plan P2'), (None, 'TN', 'not in the file')])):
            for dry in (True, False):
                r = self.apply(self.file(*cut, edit=edit), dry)
                self.assertEqual((r['ok'], r['applied'], [(e['row'], e['assy']) for e in r['errors']]), (False, False, [n[:2] for n in named]), r['errors'])
                for e, n in zip(r['errors'], named): self.assertIn(n[2], e['error'])
                self.assertEqual(self.state(), before)

    def test_a_file_made_before_the_records_changed_is_refused(self):
        f = self.file(4, 1, 0)
        backlog.set_actuals(self.c, 'P1', [dict(zip(backlog.KEY, k), cut=2) for k in ROWS]); typed = self.state()       # on the screen
        for dry in (True, False):
            r = self.apply(f, dry)
            self.assertEqual((r['ok'], r['stale'], r['errors'][0]['error']), (False, True, cut_import.STALE))
        self.assertEqual(self.state(), typed)
        r = self.apply(self.file(4, 2, 3)); self.assertTrue(r['applied'])               # downloaded again: a correction goes
        self.assertEqual([x['cut_before'] for x in r['rows']], [2, 2, 2])

    def test_a_row_a_later_plan_took_units_of_holds_the_rest(self):
        self.c.execute("UPDATE open_demand SET carried_units=1, open_units=3, carried_to_plan='P2' WHERE assy='CF'")
        self.assertEqual([r['planned_units'] for r in cut_import.template(self.c, 'P1')], [4, 4, 3])
        self.assertIn('from 0 to 3', self.apply(self.file(4, 4, 4))['errors'][0]['error'])
        self.assertTrue(self.apply(self.file(4, 4, 3))['applied'])
        self.assertEqual(cut_import.template(self.c, 'P1'), [])                          # all cut: nothing is open

    def test_numbers_a_sheet_kept_as_text_and_ids_it_made_numbers(self):
        self.c.execute("UPDATE open_demand SET so='101', mo='42' WHERE model='M1'")
        def numbers(ws):
            for i in (2, 3): ws.cell(i, 3).value = 101; ws.cell(i, 4).value = 42.0
        self.assertTrue(self.apply(self.file('4', 1.0, ' 0 ', edit=numbers))['applied'])

    def test_a_column_moved_on_its_own_is_refused(self):
        self.c.execute("UPDATE open_demand SET planned_units=9, open_units=9 WHERE assy='CF'"); before = self.state()
        def sort_one(ws): ws.cell(3, 6).value, ws.cell(4, 6).value = ws.cell(4, 6).value, ws.cell(3, 6).value
        r = self.apply(self.file(1, 1, 1, edit=sort_one))
        self.assertEqual([(e['assy'], e['error'][:23]) for e in r['errors']], [('TN', 'the planned units are 4'), ('CF', 'the planned units are 9')])
        r = self.apply(self.file(1, 1, 1, edit=lambda ws: setattr(ws.cell(1, 9), 'value', 'cut')))
        self.assertIn('the column cut twice', r['errors'][0]['error']); self.assertEqual(self.state(), before)

    def test_what_is_no_such_file(self):
        other = openpyxl.Workbook(); other.active.append(['a', 'b']); b = io.BytesIO(); other.save(b)
        for f, text in ((b'nothing', 'not an Excel file'), (b.getvalue(), 'no column plan_id'),
                        (self.file(edit=lambda ws: ws.delete_rows(2, 9)), 'no rows')):
            r = self.apply(f); self.assertFalse(r['ok']); self.assertIn(text, r['errors'][0]['error'])
        half = io.BytesIO()                                       # it opens, and its sheet is cut in the middle
        with zipfile.ZipFile(io.BytesIO(self.file(1, 1, 1))) as z, zipfile.ZipFile(half, 'w') as o:
            for n in z.namelist(): o.writestr(n, z.read(n)[:-200] if 'sheets/sheet' in n else z.read(n))
        self.assertIn('damaged', self.apply(half.getvalue())['errors'][0]['error'])
        with self.assertRaises(FileNotFoundError): cut_import.apply(self.c, 'P9', b'nothing', 'Beda', True)


if __name__ == '__main__':
    unittest.main()
