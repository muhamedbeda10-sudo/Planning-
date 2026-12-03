"""D078: download the Nestbolt engine for THIS machine (Windows x64 / macOS Apple silicon / Linux x64) into
97_App/engine/nestbolt. The binaries are not kept in GitHub; Setup runs this once. Pinned to the version of rule NR25
(nestbolt_version, default v0.2.0). Checks the download against its published .sha256 when the release has one.
Usage: python tools/get_nestbolt.py [--force]"""
import hashlib, io, json, os, platform, shutil, stat, sys, tarfile, urllib.request, zipfile

HERE = os.path.dirname(os.path.abspath(__file__))
DEST = os.path.normpath(os.path.join(HERE, '..', 'engine', 'nestbolt'))
REPO = 'skulitom/Nestbolt'


def version():
    try:
        import csv
        with open(os.path.join(HERE, '..', '..', '10_TX_Library', 'nesting', 'tx_nest_rules.csv'), encoding='utf-8-sig') as f:
            for r in csv.DictReader(f):
                if r.get('parameter') == 'nestbolt_version' and r.get('value', '').strip():
                    v = r['value'].strip().split()[-1]
                    return v if v.startswith('v') else 'v' + v
    except OSError:
        pass
    return 'v0.2.0'


def want():
    s, m = sys.platform, platform.machine().lower()
    if s.startswith('win'): return ('windows', 'win'), ('x86_64', 'x64', 'amd64'), 'nestbolt.exe'
    if s == 'darwin': return ('macos', 'darwin', 'apple', 'mac'), ('aarch64', 'arm64', 'apple', 'silicon', 'mac'), 'nestbolt'
    return ('linux',), ('x86_64', 'x64', 'amd64'), 'nestbolt'


API_JSON = 'application/vnd.github+json'      # the releases API answers 415 to an octet-stream Accept (laptop test 03-12)


def get(url, accept='application/octet-stream'):
    req = urllib.request.Request(url, headers={'User-Agent': 'atc-planner-setup', 'Accept': accept})
    with urllib.request.urlopen(req, timeout=120) as r:
        return r.read()


def main():
    osk, archk, exe = want()
    out = os.path.join(DEST, exe)
    if os.path.isfile(out) and '--force' not in sys.argv:
        print('Nestbolt already here:', out); return 0
    tag = version()
    rel = json.loads(get(f'https://api.github.com/repos/{REPO}/releases/tags/{tag}', API_JSON))
    assets = rel.get('assets') or []
    pick = [a for a in assets if any(k in a['name'].lower() for k in osk) and any(k in a['name'].lower() for k in archk)
            and a['name'].lower().endswith(('.zip', '.tar.gz', '.tgz', '.tar.xz'))]
    if not pick:
        print('No Nestbolt download for this machine in', tag, '-', [a['name'] for a in assets])
        print(f'Download it by hand from https://github.com/{REPO}/releases/tag/{tag} and put "{exe}" in {DEST}')
        return 1
    a = pick[0]; print('Downloading', a['name'], '...')
    data = get(a['browser_download_url'])
    sums = [x for x in assets if x['name'].lower() in (a['name'].lower() + '.sha256', a['name'].lower() + '.sha256sum')]
    if sums:
        want_sha = get(sums[0]['browser_download_url']).decode().split()[0].lower()
        if hashlib.sha256(data).hexdigest() != want_sha:
            print('Checksum does not match: download refused'); return 1
        print('checksum OK')
    os.makedirs(DEST, exist_ok=True)
    names = {exe, exe.replace('nestbolt', 'nestbolt-mcp')}
    if a['name'].lower().endswith('.zip'):
        z = zipfile.ZipFile(io.BytesIO(data))
        for n in z.namelist():
            if os.path.basename(n) in names:
                with z.open(n) as s, open(os.path.join(DEST, os.path.basename(n)), 'wb') as d: shutil.copyfileobj(s, d)
    else:
        t = tarfile.open(fileobj=io.BytesIO(data))
        for m in t.getmembers():
            if os.path.basename(m.name) in names and m.isfile():
                with t.extractfile(m) as s, open(os.path.join(DEST, os.path.basename(m.name)), 'wb') as d: shutil.copyfileobj(s, d)
    if not os.path.isfile(out):
        print('The archive has no', exe); return 1
    if os.name != 'nt':
        for n in names:
            p = os.path.join(DEST, n)
            if os.path.exists(p): os.chmod(p, os.stat(p).st_mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)
        if sys.platform == 'darwin':       # downloaded by a script: no quarantine flag, but clear it if present
            os.system(f'xattr -d com.apple.quarantine "{out}" 2>/dev/null')
    print('Nestbolt', tag, '->', out); return 0


if __name__ == '__main__':
    try:
        sys.exit(main())
    except Exception as e:            # network / HTTP / archive error: say it and fail, so Setup stops here
        print('Nestbolt download failed:', e, file=sys.stderr)
        print(f'Download it by hand from https://github.com/{REPO}/releases and put it in {DEST}', file=sys.stderr)
        sys.exit(1)
