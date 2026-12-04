"""Container health check (Dockerfile HEALTHCHECK, Coolify: `python /app/healthcheck.py`).
Exit 0 when the planner answers its open ping on this container's port, 1 otherwise."""
import os, sys, urllib.request

port = os.environ.get('ATC_PORT') or '8765'
for path in ('/planning/api/ping', '/api/ping'):
    try:
        with urllib.request.urlopen(f'http://127.0.0.1:{port}{path}', timeout=4) as r:
            if r.status == 200:
                sys.exit(0)
    except Exception:
        pass
sys.exit(1)
