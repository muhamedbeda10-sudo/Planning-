"""Read-only check of core/nesting.read_nesting on the plans on disk (none on disk: nothing to check).  Run:  python 97_App/tests/test_nesting.py"""
import glob, os, sys, time
APP = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, APP)
from core.common import load_config
from core.nesting import read_nesting


def test_read_nesting_on_the_plans_on_disk():
    """Every Cutting_Plan on disk reads, the second read comes from the cache, and every image it names is on disk."""
    cfg = load_config()
    root = cfg['library_root']
    plans = sorted(p for p in glob.glob(os.path.join(root, '90_Plans', '**', 'Cutting_Plan*.xlsx'), recursive=True)
                   if os.sep + '_run' not in p and not os.path.basename(p).startswith('~$'))
    bad = 0
    for p in plans:
        rel = os.path.relpath(p, root)
        t = time.time(); r = read_nesting(cfg, rel); t1 = time.time() - t
        t = time.time(); r2 = read_nesting(cfg, rel); t2 = time.time() - t
        assert r2 is r, 'cache miss on second call'
        if not r['available']:
            print(f'-- {rel}\n   not available: {r["reason"]}')
            continue
        T = r['total']
        print(f'OK {rel}  ({t1:.2f} s, cached {t2 * 1000:.1f} ms)\n   source {r["source"]}  engine={r["engine"]}  true_shapes={r["true_shapes"]}')
        print(f'   total: {T["blocks"]} blocks, issue {T["issue_sheets"]} / drawn {T["drawn_sheets"]} / expected {T["expected_sheets"]} sheets, '
              f'{T["pieces"]} pcs, util drawn {T["util_drawn_pct"]}% issued {T["util_issued_pct"]}%, review {T["review"]}, pulls {T["pull_pieces"]} pcs')
        for d in r['days']:
            S = d['summary']
            ni = sum(len(b['images']) for b in d['blocks']); nl = sum(b['layouts'] for b in d['blocks'])
            print(f'     {d["day"]:<11} (nest {d["nest_day"]}): {S["blocks"]:>2} blocks, issue {S["issue_sheets"]:>4}, drawn {S["drawn_sheets"]:>4}, '
                  f'util {S["util_drawn_pct"]}%, images {ni}/{nl}' + ('  [images overwritten]' if d['images_overwritten'] else ''))
            for b in d['blocks']:
                for im in b['images']:
                    if not os.path.isfile(os.path.join(root, im)):
                        bad += 1; print('     missing image', im)
        for w in r['warnings']:
            print('   warning:', w)
    print('missing image files:', bad)
    assert bad == 0, f'{bad} missing image file(s)'


if __name__ == '__main__':
    test_read_nesting_on_the_plans_on_disk()
