# D2 of the efficiency plan (30-12): the library is held against itself, so a gap nobody saw stops here and not in a plan.
#   a model marked COMPLETE has no open gap in tx_gaps.csv
#   a laser part that is cut (parts_source.CUT) of a model marked COMPLETE has a length and a width
# What stood there on 30-12 is named below, so the test is green from its first day and fails on a new one. A repaired
# one is taken off the list with its repair. A model that is not COMPLETE is flagged in every plan already (release item 7).
#   python -m pytest engine/plan_build/tests/test_library_check.py
import os, sys
from collections import Counter
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, os.path.join(os.path.dirname(HERE), 'plan'))
import pandas as pd
import pytest
import parts_source

LIB = os.path.normpath(os.path.join(HERE, '..', '..', '..', '..', '10_TX_Library'))
# temporary parts maps of 14-12, the real ones are still to come: (model, assembly) -> its rows in the gaps list
KNOWN_GAPS = Counter({('14002E13M13', 'MB Mono Box'): 1, ('14002E13M13', 'AB Arrester Bracket'): 1, ('14002E13M13', 'CF Core Frame'): 1,
                      ('14006E17M17', 'AB Arrester Bracket'): 1})
KNOWN_NO_SIZE = {'12012E14M14-TN-026'}               # an earthing lug strip, its area read from the ERP sheet quantity


def _library():
    """(models, gaps, cut parts), every cell as the text of its file"""
    return [pd.read_csv(os.path.join(LIB, f), dtype=str, keep_default_na=False, encoding='utf-8-sig')
            for f in ('tx_models.csv', 'tx_gaps.csv', 'tx_cut_parts.csv')]


def _complete(models):
    return set(models.model_id[models.status.str.strip().str.upper().str.startswith('COMPLETE')].str.strip())


def complete_with_gaps(models, gaps):
    """the rows of the gaps list on a model marked COMPLETE: Counter of (model, assembly)"""
    done = _complete(models)
    return Counter((m, a) for m, a in zip(gaps['BOM (model)'].str.strip(), gaps.assembly.str.strip()) if m in done)


def complete_without_size(models, parts):
    """the laser parts in the cut set of the models marked COMPLETE whose length or width is no number over 0"""
    cut = parts.machine.str.startswith(parts_source.LASER) & parts.in_cut_set.str.strip().isin(parts_source.CUT)
    sized = (pd.to_numeric(parts.L_mm, errors='coerce') > 0) & (pd.to_numeric(parts.W_mm, errors='coerce') > 0)
    return set(parts.part_id[cut & ~sized & parts.model_id.str.strip().isin(_complete(models))])


def test_a_model_marked_complete_has_no_open_gap():
    models, gaps, _ = _library()
    new = sorted(complete_with_gaps(models, gaps) - KNOWN_GAPS)
    assert not new, f'marked COMPLETE in tx_models.csv with an open gap in tx_gaps.csv: {new}'


def test_a_laser_part_of_a_complete_model_has_its_size():
    models, _, parts = _library()
    new = sorted(complete_without_size(models, parts) - KNOWN_NO_SIZE)
    assert not new, f'laser parts with no length or width in tx_cut_parts.csv, on a model marked COMPLETE: {new}'


def test_the_known_ones_are_really_found():
    """each name of the two lists is found by its check: without the name, the test above it fails"""
    models, gaps, parts = _library()
    assert not KNOWN_GAPS - complete_with_gaps(models, gaps), 'repaired? take it off KNOWN_GAPS'
    assert KNOWN_NO_SIZE <= complete_without_size(models, parts), 'repaired? take it off KNOWN_NO_SIZE'


def test_one_more_gap_on_a_known_model_is_new():
    models = pd.DataFrame(dict(model_id=['A', 'B'], status=['COMPLETE', 'PARTIAL - 1 item(s) estimated/to confirm']))
    gaps = pd.DataFrame({'BOM (model)': ['A', 'A', 'B', 'ALL'], 'assembly': ['CF Core Frame'] * 4})
    assert complete_with_gaps(models, gaps) - Counter({('A', 'CF Core Frame'): 1}) == {('A', 'CF Core Frame'): 1}


@pytest.mark.parametrize('L, W, found', [('100', '50', False), ('', '50', True), ('100', '', True), ('0', '50', True), ('?', '50', True)])
def test_what_counts_as_no_size(L, W, found):
    models = pd.DataFrame(dict(model_id=['A', 'B'], status=['COMPLETE', 'PARTIAL - 1 item(s) estimated/to confirm']))
    row = dict(machine='Bodor laser', in_cut_set='Yes', L_mm=L, W_mm=W)
    parts = pd.DataFrame([dict(row, part_id='A-1', model_id='A'), dict(row, part_id='B-1', model_id='B'),
                          dict(row, part_id='A-2', model_id='A', in_cut_set='No'), dict(row, part_id='A-3', model_id='A', machine='Hegstar / saw')])
    assert complete_without_size(models, parts) == ({'A-1'} if found else set())
