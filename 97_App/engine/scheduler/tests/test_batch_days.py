# D211 batch per model (Beda 09-12): the scheduler puts the units of a model with a batch size K on days in whole batches
# of K (the last batch = what is left), moving a set only onto a day that has room and never past its latest feasible
# day / due date; without batch sizes the plan is the one of before. Fixture = test_scheduler_rules.case().
import os, sys
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, os.path.dirname(HERE)); sys.path.insert(0, HERE)
import scheduler as S
import test_scheduler_rules as T

BATCH = {'M5': 7, 'M2': 6, 'M1': 4}


def per_day(r, model):
    out = {}
    for d, v in r['sched'].items():
        for u in v:
            if u['model'] == model: out.setdefault(u['assy'], []).append(u['units'])
    return out


def test_no_batch_same_plan():
    a = T.run(); b = T.run(params={'batch_k': {}})
    assert a['sched'] == b['sched'] and 'batch' not in a and 'batch' not in b


def test_whole_batches_on_a_day():
    for m in S.PLAN_METHODS:
        a = T.run(params={'plan_method': m}); r = T.run(params={'plan_method': m, 'batch_k': BATCH})
        assert r['batch']['batch_k'] == BATCH
        for c in T.per_day_units(r['sched']).values(): assert max(c.values()) <= 30, c      # D074 day limit kept
        assert r['kpis']['late_units'] <= a['kpis']['late_units'], m                       # never later than its due
        split = {(x['model'], x['assy']) for x in r['batch']['split']}
        for model, k in BATCH.items():
            for assy, days in per_day(r, model).items():
                if (model, assy) in split: continue
                assert all(n % k == 0 for n in days[:-1]), (m, model, assy, days)          # whole batches, the rest last


def test_by_model_moves_the_split_batch():
    a = T.run(params={'plan_method': 'by_model'}); r = T.run(params={'plan_method': 'by_model', 'batch_k': BATCH})
    assert per_day(a, 'M5')['TN'] == [20, 10] and per_day(r, 'M5')['TN'] == [14, 16]       # 7 + 7 | 7 + 7 + 2
    assert r['batch']['moved_sets'] > 0


def test_capacity_carries_the_batch():
    assert 'batch' not in S.capacity_of({'plan_method': 'by_model'})
    assert S.capacity_of({'plan_method': 'by_model', 'batch_k': {'A': 3}})['batch'] == {'A': 3}
