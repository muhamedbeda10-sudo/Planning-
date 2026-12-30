"""core/project_counts.py: the counts of the projects' parts by an Excel file (docs/tasks/README.md, T026)."""
import io, json, unittest, zipfile
import openpyxl
from tests.test_projects import Case as Base, M, plate, row, text

M2 = '99998E01M01'


class Counts(Base):
    def file(self, fill, model=''):
        """the template with fill(row as a dict) -> what is typed over it, saved by Excel"""
        s, raw = self.call('projects/counts' + (f'?model={model}' if model else '')); self.assertEqual(s, 200, raw[:300])
        wb = openpyxl.load_workbook(io.BytesIO(raw)); ws = wb.active; head = [c.value for c in ws[1]]; self.rows = []
        self.pictures = len(ws._images)
        for r in ws.iter_rows(min_row=2):
            x = dict(zip(head, (c.value for c in r))); self.rows.append(x)
            for k, v in (fill(x) or {}).items(): r[head.index(k)].value = v
        out = io.BytesIO(); wb.save(out); return out.getvalue()

    def send(self, f, dry=False):
        s, a = self.call(f"projects/counts?dry_run={'true' if dry else 'false'}", f); return s, json.loads(a)

    def test_the_file_answers_what_is_typed_and_nothing_else(self):
        self.new(); self.new(*plate(0, 0, 333), *plate(0, -200, 444), text('5mm', 50, 160), model=M2); x = self.one(model=M2)
        self.assertEqual(sorted(p['length'] for p in x['parts']), [333, 444]); self.assertTrue(x['questions'])
        f = self.file(lambda r: dict(pieces=3, assembly='core frame', machine='laser') if r['length_mm'] == 333 else dict(pieces=0) if r['length_mm'] == 444 else None)
        self.assertEqual({r['model'] for r in self.rows}, {M, M2}); self.assertEqual(self.pictures, len(self.rows))
        s, a = self.send(f, dry=True); self.assertEqual((s, a['ok'], a['applied']), (200, True, False)); self.assertEqual([(p['model'], p['parts'], p['open_after']) for p in a['projects']], [(M2, 2, 0)])
        self.assertEqual(self.one(model=M2)['sign'], x['sign'])                      # a trial writes nothing
        before = self.one()['sign']; s, a = self.send(f); self.assertEqual((s, a['applied']), (200, True)); y = self.one(model=M2)
        self.assertEqual([(p['length'], p['pieces'], p['group'], p['basis']) for p in y['parts']], [(333, 3, 'CF', 'typed')]); self.assertEqual([p['length'] for p in y['out']], [444]); self.assertEqual(self.one()['sign'], before)
        # the same file again changes nothing; filled further, only what is new; and the outline comes back as a part
        s, a = self.send(f); self.assertEqual((s, a['projects']), (200, [])); wb = openpyxl.load_workbook(io.BytesIO(f)); ws = wb.active; head = [c.value for c in ws[1]]
        self.assertEqual(self.confirm(y)['use'], 1); self.assertEqual(self.send(f)[1]['projects'], [])          # confirmed: the file says nothing else
        for r in ws.iter_rows(min_row=2):
            if r[head.index('length_mm')].value == 333: r[head.index('pieces')].value = 5
        out = io.BytesIO(); wb.save(out); s, a = self.send(out.getvalue()); self.assertEqual(s, 400); self.assertIn('is confirmed', a['error'])

    def test_an_outline_taken_out_comes_back(self):
        self.new(*plate(0, 0, 333), text('5mm', 50, 160), model=M2); self.assertEqual(self.send(self.file(lambda r: dict(pieces=0)))[0], 200); self.assertFalse(self.one(model=M2)['parts'])
        self.assertEqual(self.send(self.file(lambda r: dict(pieces=2, assembly='TN')))[0], 200); self.assertEqual([p['pieces'] for p in self.one(model=M2)['parts']], [2])

    def test_a_wrong_row_refuses_the_whole_file(self):
        self.new(*plate(0, 0, 333), *plate(0, -200, 444), text('5mm', 50, 160), model=M2); sign = self.one(model=M2)['sign']; good = dict(pieces=2, assembly='TN')
        for says, bad in (('whole number', dict(pieces=1.5, assembly='TN')), ('whole number', dict(pieces='2 off', assembly='TN')), ('no assembly', dict(pieces=2)), ('assembly is one of', dict(pieces=2, assembly='XX')), ('0.3 to 60', dict(thickness_mm=99, material='MS')),
                          ('a number', dict(thickness_mm='5mm')), ('machine is one of', dict(machine='plasma')), ('no such part', dict(key='x')), ('no project', dict(model='../x')), ('newest drawing', dict(version=4)), ('twice', dict(key=None))):
            f = self.file(lambda r: good if r['length_mm'] == 333 else bad)
            if says == 'twice': f = self.file(lambda r: good | dict(key=self.rows[0]['key']))
            s, a = self.send(f); self.assertEqual(s, 400, says); self.assertIn(says, a['errors'][0]['error']); self.assertEqual(len(a['errors']), 1); self.assertEqual(self.one(model=M2)['sign'], sign)
        self.assertEqual(self.send(b'x')[0], 400)

    def test_answered_on_the_page_meanwhile(self):
        x = self.new(*plate(0, 0, 333), text('5mm', 50, 160), model=M2); f = self.file(lambda r: dict(pieces=2, assembly='TN')); x = self.one(model=M2)
        self.say(x, (dict(key='part:' + x['parts'][0]['key'], seen=0), dict(pieces=7, group='TC'))); s, a = self.send(f); self.assertEqual(s, 400); self.assertIn('answered after the file', a['error']); self.assertEqual(self.one(model=M2)['parts'][0]['pieces'], 7)

    def test_another_thickness_brings_no_other_count(self):
        """the filled cells stand as they are, also where today's data has a part of that size in the new thickness with another count"""
        self.data([row(f'{M2}-A', M2, 5, 333, 100, 4), row('B', '99997E01M01', 6, 333, 100, 9, group='CF')]); self.new(*plate(0, 0, 333), text('5mm', 50, 160), model=M2)
        p, = self.one(model=M2)['parts']; self.assertEqual((p['thickness'], p['pieces'], p['group']), (5, 4, 'TN'))
        s, a = self.send(self.file(lambda r: dict(thickness_mm=6))); self.assertEqual(s, 200, a); p, = self.one(model=M2)['parts']; self.assertEqual((p['thickness'], p['pieces'], p['group'], p['machine']), (6, 4, 'TN', 'laser'))

    def test_one_row_filled_bit_by_bit(self):
        """the same file again with more in it: an assembly, then its pieces, then a name; what a page answered otherwise is not written over"""
        self.new(*plate(0, 0, 333), text('5mm', 50, 160), model=M2); f = self.file(lambda r: dict(name='Side')); self.assertEqual(self.send(f)[0], 200)
        for more in (dict(assembly='TN'), dict(pieces=6), dict(name='Side wall')):
            wb = openpyxl.load_workbook(io.BytesIO(f)); ws = wb.active; head = [c.value for c in ws[1]]
            for k, v in more.items(): ws.cell(2, head.index(k) + 1).value = v
            out = io.BytesIO(); wb.save(out); f = out.getvalue(); s, a = self.send(f); self.assertEqual(s, 400 if more == dict(name='Side wall') else 200, a)
        p, = self.one(model=M2)['parts']; self.assertEqual((p['name'], p['pieces'], p['group']), ('Side', 6, 'TN'))

    def test_the_machine_of_a_part_that_waits_is_not_said(self):
        self.data([row('S', M2, 3, 333, 100, 4, machine='Saw / manual')]); self.new(*plate(0, 0, 333), text('5mm', 50, 160), model=M2)
        f = self.file(lambda r: dict(thickness_mm=3, material='MS')); self.assertFalse(self.rows[0]['machine']); self.assertEqual(self.send(f)[0], 200); a, = self.one(model=M2)['parts']
        self.assertEqual((a['machine'], a['pieces']), ('saw', 4)); self.assertEqual(self.send(f)[0], 200)

    def test_a_count_of_the_data_is_nobodys_word(self):
        """two outlines come to share one row of the data: its count, which stood in the file, is asked and not taken, however often the file is sent; one that is typed is taken"""
        self.data([row('S', M2, 5, 333, 100, 4), row('T', M2, 6, 333, 100, 2)]); self.new(*plate(0, 0, 333), text('5mm', 50, 160), *plate(3000, 0, 333), text('6mm', 3050, 160), model=M2)
        f = self.file(lambda r: dict(thickness_mm=5) if r['thickness_mm'] == 6 else None); self.assertEqual(sorted(r['pieces'] for r in self.rows), [2, 4])
        named = self.file(lambda r: dict(thickness_mm=5) if r['thickness_mm'] == 6 else dict(name='Side')); self.assertEqual(self.send(named, dry=True)[1]['projects'][0]['open_after'], 1)          # also where the sharing comes in the same file
        for _ in range(3):
            self.assertEqual(self.send(f)[0], 200); x = self.one(model=M2); self.assertEqual(len(x['questions']), 1, x['questions']); self.assertNotIn(4, [p['pieces'] for p in x['parts']])
        self.assertEqual(self.send(self.file(lambda r: dict(pieces=2, assembly='TN')))[0], 200); x = self.one(model=M2); self.assertEqual(([p['pieces'] for p in x['parts']], x['questions']), ([2, 2], []))

    def test_a_name_beside_a_suggested_one(self):
        """a part that waits for its count shows the name that other models give it; another one typed over it is taken"""
        self.data([row('A', '99997E01M01', 5, 333, 100, 2), row('B', '99996E01M01', 5, 333, 100, 3)]); self.new(*plate(0, 0, 333), text('5mm', 50, 160), model=M2)
        f = self.file(lambda r: dict(name='Side')); self.assertIn(self.rows[0]['name'], 'AB'); self.assertIsNone(self.rows[0]['pieces'])
        for _ in range(2): s, a = self.send(f); self.assertEqual(s, 200, a)
        self.assertEqual(a['same'], 1); self.assertEqual(self.send(self.file(lambda r: dict(pieces=2, assembly='TN')))[0], 200); self.assertEqual(self.one(model=M2)['parts'][0]['name'], 'Side')

    def test_the_count_of_the_data_brings_a_part_back(self):
        self.data([row('S', M2, 5, 333, 100, 4)]); self.new(*plate(0, 0, 333), text('5mm', 50, 160), model=M2); self.assertEqual(self.send(self.file(lambda r: dict(pieces=0)))[0], 200); self.assertFalse(self.one(model=M2)['parts'])
        self.assertEqual(self.send(self.file(lambda r: dict(pieces=4)))[0], 200); self.assertEqual([p['pieces'] for p in self.one(model=M2)['parts']], [4])

    def test_the_data_changed_since_the_file_was_made(self):
        self.data([row('S', M2, 5, 333, 100, 4)]); self.new(*plate(0, 0, 333), text('5mm', 50, 160), model=M2); f = self.file(lambda r: None)
        self.data([row('S', M2, 5, 333, 100, 5)]); s, a = self.send(f); self.assertEqual(s, 400); self.assertIn('download the counts again', a['error']); self.assertEqual(self.one(model=M2)['parts'][0]['pieces'], 5)
        f = self.file(lambda r: None); self.data([row('S', M2, 8, 333, 100, 7)]); s, a = self.send(f); self.assertEqual(s, 400, a); self.assertIn('another thickness now', a['error'])

    def test_taken_out_on_the_page_meanwhile(self):
        self.new(*plate(0, 0, 333), text('5mm', 50, 160), model=M2); x = self.one(model=M2); plain = self.file(lambda r: None); old = [self.file(lambda r, v=v: v) for v in (dict(pieces=3, assembly='TN'), dict(name='Side'))]
        self.say(x, (dict(key='part:' + x['parts'][0]['key'], seen=0), dict(out=True)))
        old += [plain]
        for f in old: self.assertEqual(self.send(f)[0], 200 if f is plain else 400); self.assertEqual(len(self.one(model=M2)['out']), 1)

    def test_the_pictures_go_with_their_rows(self):
        self.new()
        with zipfile.ZipFile(io.BytesIO(self.call('projects/counts')[1])) as z: self.assertIn('ref="A1:', z.read('xl/worksheets/sheet1.xml').decode()); self.assertIn('twoCell', z.read('xl/drawings/drawing1.xml').decode())

    def test_nothing_waits(self):
        s, a = self.call('projects/counts'); self.assertEqual(s, 404); self.assertIn('No project waits', json.loads(a)['error'])


if __name__ == '__main__': unittest.main()
