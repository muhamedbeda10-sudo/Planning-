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
    if not os.path.exists(c.get('python') or ''):   # D078: Mac / Linux venv (.venv/bin/python), else the Python running the app
        import sys
        alt = os.path.join(c['library_root'], '.venv', 'bin', 'python')
        c['python'] = alt if os.name != 'nt' and os.path.exists(alt) else sys.executable
    if c.get('engine_dir'):     # D071 self-contained: the build, scheduler and What-if use 97_App/engine (not 99_Scripts)
        os.environ['ATC_ENGINE'] = c['engine_dir']
        os.environ['NESTBOLT'] = nestbolt_path(c['engine_dir'])
    return c


def nestbolt_path(engine_dir):
    """D078: the Nestbolt binary of this machine (Setup downloads it): nestbolt.exe on Windows, nestbolt on macOS / Linux."""
    return os.path.join(engine_dir, 'nestbolt', 'nestbolt.exe' if os.name == 'nt' else 'nestbolt')


def background(cmd):
    """(command, Popen arguments) of an engine process that works in the background (a build, a simulation, the DXF of a
    nesting): no window on Windows, and a lower CPU priority, so the planner's own screens stay quick while it runs (#377;
    `nice` ranks processes inside the planner's container only: its share against the app is the container's CPU setting). The nesting's budget is work, not time (Nestbolt --repeatable): no result
    changes. `nice` in front of the command, not preexec_fn (not safe in the server's threads)."""
    import shutil, subprocess
    if os.name == 'nt':
        return list(cmd), dict(creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0) | getattr(subprocess, 'BELOW_NORMAL_PRIORITY_CLASS', 0))
    nice = shutil.which('nice')
    return ([nice, '-n', '10'] if nice else []) + list(cmd), {}


def end_tree(p):
    """end a background process at once, with everything it started (its solver workers, LibreOffice): it was started as a
    group of its own (Popen start_new_session). Nothing when it has ended by itself."""
    import signal, subprocess
    if p is None or p.poll() is not None: return
    if os.name == 'nt': subprocess.run(['taskkill', '/T', '/F', '/PID', str(p.pid)], capture_output=True)
    else:
        try: os.killpg(p.pid, signal.SIGKILL)
        except ProcessLookupError: return
        threading.Thread(target=_bury, args=(p,), daemon=True).start()


def _bury(p):
    """on the server the app is process 1: what an ended process had started falls to it, and stays in the process table until it
    is waited for. Only this group's; the process itself is left to its own Popen. Elsewhere there is nothing to wait for"""
    p.wait()
    try:
        while True: os.waitpid(-p.pid, 0)
    except ChildProcessError: pass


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
