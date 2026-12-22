"""The lab from the command line. By hand, without any API:

    python -m nestlab.copilot settings.json parts MODEL
    python -m nestlab.copilot settings.json try MODEL 30 --strategy auto --seconds 10 [--set later='[["MODEL", 20, 1]]'] [--png folder]
    python -m nestlab.copilot settings.json run ID [--png folder] [--nice 10]                     # one that is configured already
    python -m nestlab.copilot settings.json list | show ID | compare ID ID | recommend ID ID --goals complete,sheets
    python -m nestlab.copilot settings.json proposals | decide 1 yes --by NAME

With the copilot (`pip install anthropic`, and ANTHROPIC_API_KEY in the environment of the server):

    python -m nestlab.copilot settings.json chat --usd 0.5"""
from __future__ import annotations
import argparse
import json
import os
import sys

from .chat import Budget, Copilot
from .claude import Claude
from .lab import Config, LabError
from .settings import load


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog='nestlab.copilot', description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument('settings')
    sub = p.add_subparsers(dest='what', required=True)
    for name in ('models', 'rules', 'materials', 'proposals'): sub.add_parser(name)
    for name in ('parts', 'operator'): sub.add_parser(name).add_argument('model')
    sub.add_parser('list').add_argument('model', nargs='?')
    for name in ('show', 'utilisation', 'completeness', 'validation'): sub.add_parser(name).add_argument('id')
    t = sub.add_parser('try'); t.add_argument('model'); t.add_argument('units', type=int); t.add_argument('--strategy', default='repeat_fill'); t.add_argument('--seconds', type=float, default=10.0)
    t.add_argument('--set', action='append', default=[], metavar='NAME=JSON', help='any other setting of an experiment'); t.add_argument('--png', metavar='FOLDER')
    u = sub.add_parser('run'); u.add_argument('id'); u.add_argument('--png', metavar='FOLDER'); u.add_argument('--nice', type=int, default=0, help='how much it gives way to other programs (not on Windows)')
    c = sub.add_parser('compare'); c.add_argument('ids', nargs='+'); c.add_argument('--operator', action='store_true')
    r = sub.add_parser('recommend'); r.add_argument('ids', nargs='+'); r.add_argument('--goals', default='complete,sheets,programs,cut_length')
    d = sub.add_parser('decide'); d.add_argument('number', type=int); d.add_argument('answer', choices=('yes', 'no')); d.add_argument('--by', required=True)
    h = sub.add_parser('chat'); h.add_argument('--usd', type=float, default=1.0); h.add_argument('--model', default='claude-opus-5-6')
    a = p.parse_args(argv)
    try:
        lab = load(a.settings)
        if a.what == 'chat': return chat(lab, Copilot(lab, Claude(a.model), Budget(usd=a.usd), os.path.join(lab.folder, 'usage.jsonl') if lab.folder else None))
        if a.what in ('try', 'run'):
            if a.what == 'try':
                more = {k: json.loads(v) for k, _, v in (x.partition('=') for x in a.set)}
                id = lab.configure(Config(a.model, a.units, a.strategy, seconds=a.seconds, **more))['id']
            else:
                id = a.id
                if a.nice and hasattr(os, 'nice'): os.nice(a.nice)
            out = lab.run(id)
            if a.png and out['status'] == 'done':
                try: out['pictures'] = lab.pictures(id, a.png)
                except LabError as x: out['pictures'] = str(x)
        else:
            out = {'models': lab.models, 'rules': lab.rules, 'materials': lab.materials, 'proposals': lab.proposals, 'parts': lambda: lab.parts(a.model), 'operator': lambda: lab.operator(a.model), 'list': lambda: lab.experiments(a.model),
                   'show': lambda: lab.results(a.id), 'utilisation': lambda: lab.utilisation(a.id), 'completeness': lambda: lab.completeness(a.id), 'validation': lambda: lab.validation(a.id), 'compare': lambda: lab.compare(a.ids, a.operator),
                   'recommend': lambda: lab.recommend(a.ids, a.goals.split(',')), 'decide': lambda: lab.decide(a.number, a.answer == 'yes', a.by)}[a.what]()
    except (LabError, OSError, ValueError, TypeError) as e: print(e, file=sys.stderr); return 1
    print(json.dumps(out, ensure_ascii=False, indent=1))
    return 1 if isinstance(out, dict) and out.get('status') == 'failed' else 0


def chat(lab, copilot: Copilot) -> int:
    print('an empty line ends it')
    while (text := input('> ').strip()):
        a = copilot.ask(text)
        if a.text: print(a.text)
        if a.why: print(f'[{a.stop}: {a.why}]' + (' Everything can still be done by hand: see --help.' if a.stop == 'unavailable' else ''))
        if a.unsourced: print(f'[not from the engine: {", ".join(a.unsourced)}]')
        if waiting := [x for x in lab.proposals() if not x['decided_by']]: print(f'[{len(waiting)} proposals wait for a person]')
        print(f'[${copilot.spent:.3f}]')
    return 0


if __name__ == '__main__': raise SystemExit(main())
