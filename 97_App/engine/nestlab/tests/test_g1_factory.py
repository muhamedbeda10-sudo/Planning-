"""G1 on real drawings. The drawings are private and are not in the repository: this file names none of them.

Point NESTLAB_FIXTURES at a folder of DWG / DXF files to run it; without that variable every test here is skipped.
    NESTLAB_DWG2DXF        the DWG converter (needed for DWG files)
    NESTLAB_SNAPSHOT       a JSON file of entity counts and bounding boxes per file (kept outside the repository)
    NESTLAB_SNAPSHOT_WRITE=1   write that file instead of comparing with it"""
import json
import os
import sys
import tempfile
import unittest
from collections import Counter

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(os.path.dirname(HERE)))
sys.path.insert(0, HERE)

from nestlab.geometry import drawing_diff, read_drawing, write_dxf     # noqa: E402
import rawdxf                                                          # noqa: E402

FIXTURES = os.environ.get('NESTLAB_FIXTURES', '')
SNAPSHOT = os.environ.get('NESTLAB_SNAPSHOT', '')
TOL = 1e-9


def _files():
    found = []
    for root, _, names in os.walk(FIXTURES):
        found += [os.path.join(root, n) for n in names if n.lower().endswith(('.dwg', '.dxf'))]
    return sorted(found)


def _record(d) -> dict:
    return {'sha256': d.sha256, 'unit': d.unit, 'unit_stated': d.unit_stated, 'source_counts': d.source_counts,
            'parsed_counts': d.counts(), 'unsupported': dict(sorted(Counter(u.dxftype for u in d.unsupported).items())),
            'bbox_mm': [round(v, 6) for v in d.bbox()] if d.bbox() else None}


@unittest.skipUnless(FIXTURES and os.path.isdir(FIXTURES), 'NESTLAB_FIXTURES is not set: no private drawings to read')
class FactoryDrawings(unittest.TestCase):
    def test_every_drawing(self):
        files = _files()
        self.assertTrue(files, 'no DWG or DXF under NESTLAB_FIXTURES')
        second_reader = _has_ezdwg()
        records = {}
        with tempfile.TemporaryDirectory() as tmp:
            for path in files:
                rel = os.path.relpath(path, FIXTURES)
                with self.subTest(file=rel):
                    d = read_drawing(path)
                    # 1. entity counts per type equal an independent reader (so paper space did not leak in either)
                    if d.source_format == 'DXF':
                        self.assertEqual(d.source_counts, rawdxf.model_space_counts(path))
                    else:
                        self.assertFalse([w for w in d.warnings if 'DWG conversion' in w and (second_reader or 'not cross-checked' not in w)])
                        if second_reader: self.assertIn('coordinates equal', d.reader)
                    # 2. every model-space entity is either held or listed
                    if 'INSERT' not in d.source_counts:
                        self.assertEqual(len(d.entities) + len(d.unsupported), sum(d.source_counts.values()))
                    # 3. writing the entities back and reading them again changes nothing
                    copy = os.path.join(tmp, 'copy.dxf')
                    write_dxf(d, copy)
                    self.assertEqual(drawing_diff(d, read_drawing(copy), TOL), [])
                    records[rel] = _record(d)
        if not SNAPSHOT: return
        if os.environ.get('NESTLAB_SNAPSHOT_WRITE') == '1':
            with open(SNAPSHOT, 'w') as f: json.dump(records, f, indent=1, sort_keys=True)
            return
        with open(SNAPSHOT) as f: expected = json.load(f)
        self.assertEqual(sorted(records), sorted(expected))
        for rel in records:
            with self.subTest(snapshot=rel): self.assertEqual(records[rel], expected[rel])


def _has_ezdwg() -> bool:
    try:
        import ezdwg  # noqa: F401
        return True
    except ImportError:
        return False


if __name__ == '__main__':
    unittest.main()
