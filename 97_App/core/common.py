"""Shared helpers: config, CSV read/append. The app only READS the library; it writes only inside 97_App/data
and new plan folders it creates in 90_Plans."""
import csv, json, os, threading

APP_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA_DIR = os.path.join(APP_DIR, 'data')
_LOCK = threading.Lock()


def load_config():
    with open(os.path.join(APP_DIR, 'config.json'), encoding='utf-8-sig') as f:   # Notepad may add a BOM
        c = json.load(f)
    for k in ('library_root', 'python', 'runner_dir', 'scheduler_dir', 'tracker_seed', 'engine_dir'):
        if k in c and not os.path.isabs(c[k]):
            c[k] = os.path.normpath(os.path.join(APP_DIR, c[k]))
    c.setdefault('port', 8765)
    if not os.path.exists(c.get('python') or ''):   # no .venv next to the app: the Python that runs the app
        import sys
        c['python'] = sys.executable
    if c.get('engine_dir'):     # D071 self-contained: the build, scheduler and What-if use 97_App/engine (not 99_Scripts)
        os.environ['ATC_ENGINE'] = c['engine_dir']
        os.environ['NESTBOLT'] = os.path.join(c['engine_dir'], 'nestbolt', 'nestbolt.exe')
    return c


def read_csv(path):
    """(columns, rows as dicts). UTF-8, BOM tolerated."""
    if not os.path.exists(path):
        return [], []
    with open(path, encoding='utf-8-sig', errors='replace', newline='') as f:
        r = csv.DictReader(f)
        rows = list(r)
        return list(r.fieldnames or []), rows


def append_row(path, columns, row):
    with _LOCK:
        os.makedirs(os.path.dirname(path), exist_ok=True)
        new = not os.path.exists(path)
        if not new:                         # a column was added since the file was made: rewrite it with the new header
            cols, rows = read_csv(path)
            if cols and cols != list(columns):
                tmp = path + '.tmp'
                with open(tmp, 'w', encoding='utf-8', newline='') as f:
                    w = csv.DictWriter(f, fieldnames=columns, extrasaction='ignore', lineterminator='\n')
                    w.writeheader(); w.writerows(rows)
                os.replace(tmp, path)
        with open(path, 'a', encoding='utf-8', newline='') as f:
            w = csv.DictWriter(f, fieldnames=columns, extrasaction='ignore', lineterminator='\n')
            if new:
                w.writeheader()
            w.writerow(row)


def update_row(path, columns, key, keyval, changes):
    with _LOCK:
        _, rows = read_csv(path)
        for r in rows:
            if r.get(key) == keyval:
                r.update(changes)
        tmp = path + '.tmp'
        with open(tmp, 'w', encoding='utf-8', newline='') as f:
            w = csv.DictWriter(f, fieldnames=columns, extrasaction='ignore', lineterminator='\n')
            w.writeheader()
            w.writerows(rows)
        os.replace(tmp, path)


def inside(root, path):
    root = os.path.normcase(os.path.abspath(root))
    p = os.path.normcase(os.path.abspath(path))
    return p == root or p.startswith(root + os.sep)
