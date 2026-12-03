"""Write the library DATABASE (D070: the database is the only store; library CSVs are generated, read-only exports).

Every write needs --actor (who: 'TX plan thread', 'Beda (app)', 'lib.py') and --note (why, with the decision id,
e.g. 'D071 W49 models'). Every row change goes to audit_log; the table's CSV is regenerated after the write.

  python tools/db_write.py backup --topic <topic>                 copy atc.db to 98_Backup/<date>_<topic>/97_App/data/
  python tools/db_write.py tables                                 table ids, CSV they generate, key columns
  python tools/db_write.py upsert <table> --key col=val [...] --set col=val [...] --actor A --note N
  python tools/db_write.py insert <table> --set col=val [...] --actor A --note N      (append; e.g. gaps, decisions)
  python tools/db_write.py delete <table> --key col=val [...] --actor A --note N
  python tools/db_write.py batch  <table> --file rows.json --actor A --note N
        rows.json = [{"key": {...}, "set": {...}}  -> upsert,  {"insert": {...}} -> append,  {"delete": {...}}]
  python tools/db_write.py replace <table> --file generated.csv --actor A --note N
        whole table from a generator's output file (same header): audited row diffs, then the library CSV is rewritten
  python tools/db_write.py publish                                export every table changed in the DB (= app startup)

Python: from core import db; c = db.open_db(); db.upsert_row(c, 'models', {'model_id': 'X'}, {...}, actor, note)
        db.insert_row / db.delete_row / db.replace_table(c, table, path, actor, note) / db.backup_db(topic, c)
Run with E:\\CL\\.venv\\Scripts\\python from E:\\CL\\97_App (or any folder: the path is resolved from this file)."""
import argparse, json, os, sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


def kv(items):
    out = {}
    for x in items or []:
        if '=' not in x:
            raise SystemExit(f'expected col=value, got {x!r}')
        k, v = x.split('=', 1); out[k] = v
    return out


def main(argv=None):
    ap = argparse.ArgumentParser(description='write the ATC library database (D070)')
    ap.add_argument('--db')
    sub = ap.add_subparsers(dest='cmd', required=True)
    b = sub.add_parser('backup'); b.add_argument('--topic', required=True)
    sub.add_parser('tables'); sub.add_parser('publish')
    for name in ('upsert', 'insert', 'delete', 'batch', 'replace'):
        s = sub.add_parser(name); s.add_argument('table')
        s.add_argument('--actor', required=True); s.add_argument('--note', required=True)
        if name in ('upsert', 'delete'): s.add_argument('--key', nargs='+', required=True)
        if name in ('upsert', 'insert'): s.add_argument('--set', nargs='+', required=name == 'insert', default=[])
        if name in ('batch', 'replace'): s.add_argument('--file', required=True)
    a = ap.parse_args(argv)
    if a.db:
        os.environ['ATC_DB_PATH'] = os.path.abspath(a.db)
    from core import db
    c = db.open_db()
    try:
        if a.cmd == 'backup':
            print('backup ->', db.backup_db(a.topic, c)); return 0
        if a.cmd == 'tables':
            for n, t in db.tables(c).items():
                print(f'{n:13} {t["csv_path"]:45} key {"+".join(t["key_cols"])}{"" if t["key_unique"] else " (not unique: use insert)"}')
            return 0
        if a.cmd == 'publish':
            r = db.sync_all(c)
            print(json.dumps({k: [x if isinstance(x, str) else x.get('table') for x in v] for k, v in r.items()}, ensure_ascii=False))
            return 2 if r['conflicts'] or r['errors'] else 0
        if a.cmd == 'upsert':
            r = db.upsert_row(c, a.table, kv(a.key), kv(a.set), a.actor, a.note)
        elif a.cmd == 'insert':
            r = db.insert_row(c, a.table, kv(a.set), a.actor, a.note)
        elif a.cmd == 'delete':
            r = db.delete_row(c, a.table, kv(a.key), a.actor, a.note)
        elif a.cmd == 'replace':
            r = db.replace_table(c, a.table, a.file, a.actor, a.note)
        else:
            rows = json.load(open(a.file, encoding='utf-8-sig'))
            r = dict(upserted=0, inserted=0, deleted=0, unchanged=0)
            for x in rows:        # one export at the end
                if 'insert' in x:
                    db.insert_row(c, a.table, x['insert'], a.actor, a.note, export=False); r['inserted'] += 1
                elif 'delete' in x:
                    db.delete_row(c, a.table, x['delete'], a.actor, a.note, export=False); r['deleted'] += 1
                else:
                    q = db.upsert_row(c, a.table, x['key'], x.get('set') or {}, a.actor, a.note, export=False)
                    r['upserted' if q['changed'] else 'unchanged'] += 1
            r['csv'] = db.export_csv(c, a.table, force=False)
        print(json.dumps(r, ensure_ascii=False, default=str))
        return 0 if not r.get('export_error') else 3
    finally:
        c.close()


if __name__ == '__main__':
    sys.exit(main())
