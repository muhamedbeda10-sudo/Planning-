"""Capability A2: what the copilot can ask for. Every tool is a method of the lab, with a schema that is checked here again whatever
the provider promises. An error is an answer it can read, never an exception. There is no tool that approves, that changes a rule,
that decides about an open part or that reaches the plan."""
from __future__ import annotations
import json
from collections.abc import Callable
from dataclasses import dataclass

from ..demand import TableError
from ..place import EngineError
from .lab import GOALS, KINDS, Config, Lab, LabError, no_paths

MOST = 40_000                            # characters of one result
LATEST = 25                              # experiments in one list


@dataclass(frozen=True)
class Tool:
    name: str
    description: str
    schema: dict                         # JSON Schema; every property is required, one that may be left open takes null
    call: Callable[[Lab, dict], object]


def _object(**p) -> dict: return {'type': 'object', 'properties': p, 'required': list(p), 'additionalProperties': False}


def _maybe(s: dict) -> dict: return {'anyOf': [s, {'type': 'null'}]}


TEXT, WHOLE = {'type': 'string'}, {'type': 'integer'}
LIST = {'type': 'array', 'items': TEXT}
ID, IDS = {**TEXT, 'description': 'id of an experiment'}, {**LIST, 'description': 'ids of experiments'}
CONFIG = _object(
    model=TEXT, units={**WHOLE, 'description': 'complete units'}, strategy={**TEXT, 'description': 'name of an approved strategy'}, profile={**_maybe(TEXT), 'description': 'name of an approved rule profile; null = the only one there is'},
    engine={**_maybe(TEXT), 'description': 'null = all approved engines, the best result is taken'}, assemblies={**_maybe(LIST), 'description': 'null = the whole model'}, stocks={**_maybe(LIST), 'description': "such as '4mm MS'; null = all"},
    sheet={**_maybe(TEXT), 'description': "an approved size such as '2440x1220'; null = the first one of each stock"}, kit={**_maybe(WHOLE), 'description': 'units laid together and repeated; null = the engine searches the best'},
    later={'type': 'array', 'items': _object(model=TEXT, units=WHOLE, day={**WHOLE, 'description': '1 = the next day'}), 'description': 'work of later days that may fill free room; empty = none'},
    seconds={'type': 'number', 'description': 'search time for one layout; 10 is usual'}, seed=WHOLE)


def _config(d: dict) -> Config:
    lists = {k: tuple(d[k]) if d[k] is not None else None for k in ('assemblies', 'stocks')}
    return Config(**{**d, **lists, 'later': tuple((x['model'], x['units'], x['day']) for x in d['later'])})


def _validate(lab: Lab, d: dict) -> dict:
    wrong = lab.check(_config(d))
    return {'ok': not wrong, 'problems': wrong}


def _latest(lab: Lab, model: str | None) -> dict:
    es = lab.experiments(model)
    return {'experiments': es[:LATEST], 'older_ones_not_shown': max(len(es) - LATEST, 0)}


TOOLS = (
    Tool('list_models', 'The models of the part table.', _object(), lambda lab, d: lab.models()),
    Tool('get_model_parts', 'The parts of a model with their stock, count for a unit and size, and which of them wait for a decision of a person. Nothing is laid while a part waits.', _object(model=TEXT), lambda lab, d: lab.parts(d['model'])),
    Tool('get_available_materials', 'The approved sheet sizes of every stock.', _object(), lambda lab, d: lab.materials()),
    Tool('get_engineering_rules', 'The approved rule profiles, strategies, engines, limits and the preferences the factory approved. They can be chosen, not changed.', _object(), lambda lab, d: lab.rules()),
    Tool('get_production_demand', 'The units the plan asks for, by assembly. model null = all models.', _object(model=_maybe(TEXT)), lambda lab, d: lab.demand(d['model'])),
    Tool('get_operator_patterns', 'The cutting programs the operator made for a model: sheet, runs, pieces, utilisation.', _object(model=TEXT), lambda lab, d: lab.operator(d['model'])),
    Tool('validate_configuration', 'Checks a configuration and says what is wrong with it. Nothing is stored.', CONFIG, _validate),
    Tool('configure_experiment', 'Checks a configuration and stores it as an experiment. The same configuration gives the same id. Nothing is laid yet.', CONFIG, lambda lab, d: lab.configure(_config(d), by='copilot')),
    Tool('run_nesting', 'Lays an experiment and waits up to wait_seconds (at most 120). If it is still running, ask get_nesting_results later.', _object(id=ID, wait_seconds={'type': 'number'}), lambda lab, d: lab.run(d['id'], max(0.0, min(float(d['wait_seconds']), 120.0)))),
    Tool('get_nesting_results', 'State, progress and numbers of an experiment, in all and for each stock. cut_length is in metres.', _object(id=ID), lambda lab, d: lab.results(d['id'])),
    Tool('list_experiments', f'The {LATEST} newest experiments. model null = all.', _object(model=_maybe(TEXT)), lambda lab, d: _latest(lab, d['model'])),
    Tool('compare_experiments', 'Totals side by side, the difference of each to the first one, and the best of each number. With operator, also the programs of the operator.', _object(ids=IDS, operator={'type': 'boolean'}), lambda lab, d: lab.compare(d['ids'], d['operator'])),
    Tool('analyze_material_utilization', 'Where the waste of an experiment is: by stock, with the worst filled programs.', _object(id=ID), lambda lab, d: lab.utilisation(d['id'])),
    Tool('check_unit_completeness', 'How many units are complete, which parts keep the others back, and what was not laid at all.', _object(id=ID), lambda lab, d: lab.completeness(d['id'])),
    Tool('get_validation_report', 'What the validator says of an experiment: violations, margins used, engines.', _object(id=ID), lambda lab, d: lab.validation(d['id'])),
    Tool('recommend_solution', 'Ranks experiments by goals, the most important goal first, and names what each one loses.', _object(ids=IDS, goals={'type': 'array', 'items': {'type': 'string', 'enum': list(GOALS)}}), lambda lab, d: lab.recommend(d['ids'], d['goals'])),
    Tool('propose_to_a_person', 'Writes down something only a person may decide: a preference to remember, a change of a rule, a release, a correction of data. It changes nothing by itself.', _object(kind={'type': 'string', 'enum': list(KINDS)}, text=TEXT), lambda lab, d: lab.propose(d['kind'], d['text'])),
)


def use(lab: Lab, name: str, given: object, tools: tuple[Tool, ...] = TOOLS) -> tuple[str, bool]:
    """The answer of a tool as text, and whether it is an error."""
    tool = next((t for t in tools if t.name == name), None)
    if tool is None: return _error(f'there is no tool {name!r}'), True
    if wrong := _wrong(given, tool.schema): return _error(f'{name}: {wrong}'), True
    try: out = json.dumps(_clean(tool.call(lab, given)), ensure_ascii=False)
    except (LabError, TableError, EngineError) as e: return _error(_clean(str(e))), True
    except Exception as e: return _error(f'{name} does not work now: {type(e).__name__}. A person has to look at the data or the program'), True       # with no path or content of a file
    if len(out) > MOST: return _error(f'the answer has {len(out)} characters, more than {MOST}: ask for less, such as one model'), True
    return out, False


def _clean(v):
    if isinstance(v, dict): return {k: _clean(x) for k, x in v.items()}
    return [_clean(x) for x in v] if isinstance(v, (list, tuple)) else no_paths(v) if isinstance(v, str) else v


def _error(why: str) -> str: return json.dumps({'error': why}, ensure_ascii=False)


def _wrong(v, s: dict, at: str = 'input') -> str | None:
    """What does not fit the schema, for the few words of JSON Schema used above."""
    if 'anyOf' in s:
        found = [_wrong(v, x, at) for x in s['anyOf']]
        return None if None in found else found[0]
    kind = s['type']
    fits = {'object': isinstance(v, dict), 'array': isinstance(v, list), 'string': isinstance(v, str), 'boolean': isinstance(v, bool), 'null': v is None,
            'integer': isinstance(v, int) and not isinstance(v, bool), 'number': isinstance(v, (int, float)) and not isinstance(v, bool) and v == v and abs(v) != float('inf')}[kind]
    if not fits: return f'{at} must be of type {kind}'
    if 'enum' in s and v not in s['enum']: return f'{at} must be one of {s["enum"]}'
    if kind == 'array': return next((w for k, x in enumerate(v) if (w := _wrong(x, s['items'], f'{at}[{k}]'))), None)
    if kind == 'object':
        if missing := [k for k in s['required'] if k not in v]: return f'{at} has no {missing}'
        if more := [k for k in v if k not in s['properties']]: return f'{at} has unknown {more}'
        return next((w for k, x in v.items() if (w := _wrong(x, s['properties'][k], f'{at}.{k}'))), None)
    return None
