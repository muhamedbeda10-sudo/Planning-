# D190 manual session (manual_session.py): start = the automatic plan + the editor's lines and days, stored units and rates;
# check = a layout on the stored session, compared with the methods. The rates pass is replaced by the test case.
#        python tests/test_manual_session.py   (exit 0 = pass)
import copy, json, os, shutil, sys, tempfile
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, os.path.dirname(HERE)); sys.path.insert(0, HERE)
import simulate, manual_session as MS
from test_scheduler_rules import case, D0


def session():
    W = tempfile.mkdtemp()
    json.dump(dict(start_date=str(D0), lead_days=4), open(os.path.join(W, 'sched_params.json'), 'w'))
    O, rate = case()
    simulate.rates_pass = lambda W, P: (O, {}, D0, rate, lambda m, s: '-', {})
    MS.start(W)
    return W, json.load(open(os.path.join(W, MS.SESSION), encoding='utf-8'))


def test_start_check_compare():
    W, J = session()
    try:
        assert set(J['methods']) == set(MS.AUTO_METHODS) and J['best'] in J['methods']
        tot = {a: sum(l['units'][a] for l in J['lines']) for a in ('CF', 'TC', 'TN', 'CB')}
        O, _ = case()
        assert tot == {a: sum(o['open'].get(a, 0) for o in O) for a in tot}, tot
        assert J['days'][0]['date'] == str(D0) and all(d['limit']['CF'] == 30 for d in J['days'])
        assert len(J['days']) >= max(len(m['per_day']) for m in J['methods'].values()) + MS.EXTRA_DAYS
        for m, v in J['methods'].items():
            r = MS.check(W, v['layout'])
            assert r['ok'], (m, r['issues'])
            assert r['summary']['complete_sets_week'] == v['summary']['complete_sets_week'], m
            assert r['summary']['issued'] == v['summary']['issued'], m
            row = {x['measure']: x for x in r['compare']['rows']}
            assert row['complete_sets_week']['methods'][m] == r['summary']['complete_sets_week']
        best = J['methods'][J['best']]['summary']
        assert all(best['complete_sets_week'] >= v['summary']['complete_sets_week'] for v in J['methods'].values())
        bad = copy.deepcopy(J['methods']['by_model']['layout']); d0 = sorted(bad)[0]
        bad[d0] = bad[d0][1:]
        r = MS.check(W, bad)
        assert not r['ok'] and r['errors'] and any(i['rule'] == 'missing' for i in r['issues'])
        print('manual session start + check + compare: PASS')
    finally:
        shutil.rmtree(W, ignore_errors=True)


if __name__ == '__main__':
    test_start_check_compare()
