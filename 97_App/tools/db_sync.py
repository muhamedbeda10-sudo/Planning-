"""Library database from the command line.

  python tools/db_sync.py [--db PATH] [--root DIR] init                       create / migrate the database
  python tools/db_sync.py [--db PATH] [--root DIR] status                     sync state of every table
  python tools/db_sync.py [--db PATH] [--root DIR] sync                       sync_all (exit 2 on conflicts / errors)
  python tools/db_sync.py [--db PATH] [--root DIR] export <table|all> --out <dir>   CSV copies into <dir> only

--db / --root override ATC_DB_PATH / ATC_LIBRARY_ROOT (defaults: 97_App/data/atc.db, config.json library_root).
'sync' can write the library CSVs (export of app edits); 'export' never does."""
import argparse, json, os, sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


def main(argv=None):
    ap = argparse.ArgumentParser(description='ATC library database')
    ap.add_argument('--db'); ap.add_argument('--root')
    sub = ap.add_subparsers(dest='cmd', required=True)
    sub.add_parser('init'); sub.add_parser('status'); sub.add_parser('sync')
    ex = sub.add_parser('export'); ex.add_argument('table'); ex.add_argument('--out', required=True)
    a = ap.parse_args(argv)
    if a.db:
        os.environ['ATC_DB_PATH'] = os.path.abspath(a.db)
    if a.root:
        os.environ['ATC_LIBRARY_ROOT'] = os.path.abspath(a.root)
    from core import db

    conn = db.open_db()
    try:
        if a.cmd == 'init':
            print('database:', db.db_path())
            print('schema_migrations:', [r[0] for r in conn.execute('SELECT name FROM schema_migrations ORDER BY version')])
            return 0
        if a.cmd == 'status':
            print(f'database: {db.db_path()}\nlibrary:  {db.library_root()}')
            print(f'{"table":13} {"state":12} {"rows":>6} {"db_chg":>6}  last_import           last_export           csv')
            for s in db.status(conn):
                print(f'{s["table"]:13} {s["state"]:12} {s["rows"]:>6} {s["db_changes"]:>6}  '
                      f'{s["last_import_ts"] or "-":21} {s["last_export_ts"] or "-":21} {s["csv_path"]}')
            return 0
        if a.cmd == 'sync':
            r = db.sync_all(conn)
            print(json.dumps(r, indent=1, ensure_ascii=False))
            return 2 if r['conflicts'] or r['errors'] else 0
        if a.cmd == 'export':
            names = list(db.tables(conn)) if a.table == 'all' else [a.table]
            for n in names:
                t = db.tables(conn)[n]
                out = os.path.join(os.path.abspath(a.out), os.path.basename(t['csv_path']))
                if os.path.normcase(out) == os.path.normcase(os.path.abspath(db.csv_abspath(t))):
                    raise SystemExit('--out is the library folder itself; choose another folder')
                print(n, '->', db.export_csv(conn, n, out_path=out))
            return 0
    finally:
        conn.close()


if __name__ == '__main__':
    sys.exit(main())
