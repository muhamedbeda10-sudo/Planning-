#!/usr/bin/env python3
"""A release waits while the planner builds a plan (D223): a redeploy ends the app, and a build that runs then is lost (a
week's nesting takes 20 minutes and more).

    python3 scripts/wait_idle.py            env PLANNER_URL = the planner's address with its prefix, e.g. https://host/planning

Asks <PLANNER_URL>/api/busy until nothing runs (exit 0). It ends with exit 1, and the caller must not redeploy, when
- something still runs after LIMIT_MIN minutes,
- the address is not set, or does not answer /api/busy (the login page in front of it answers instead, the planner is down).
A release that has to go out all the same (the planner is down): run the workflow by hand with "Do not wait".
The address is never printed: the log of a public repository is public."""
import http.client, json, os, sys, time, urllib.request

LIMIT_MIN = 90          # the longest wait: a whole week nested on the server, and one more behind it
EVERY_S = 30
TRIES = 5               # answers in a row that cannot be read before it gives up


def ask(url):
    """/api/busy -> its dict; ValueError / OSError / HTTPException when the planner itself does not answer"""
    with urllib.request.urlopen(url, timeout=15) as r:
        a = json.loads(r.read(100_000))
    if not isinstance(a, dict) or not isinstance(a.get('busy'), bool):
        raise ValueError('not an answer of the planner')
    return a


def wait(ask, limit_s=LIMIT_MIN * 60, every_s=EVERY_S, sleep=time.sleep, clock=time.monotonic, say=print):
    """-> None when nothing runs, else the reason not to redeploy"""
    end = clock() + limit_s; bad = 0
    while True:
        try:
            a = ask(); bad = 0
        except (ValueError, OSError, http.client.HTTPException) as e:      # an HTTP error, no connection, not JSON, a wrong address (its text would show it)
            a = None; bad += 1
            say(f'no answer that can be read ({type(e).__name__}), {bad} of {TRIES}')
            if bad >= TRIES:
                return 'the planner does not answer /api/busy from here: it is down, or its login page answers instead'
        if a and not a['busy']:
            say('nothing runs'); return None
        if clock() >= end:
            return f'something still runs after {round(limit_s / 60)} minutes'
        if a: say('it waits, running now: ' + ', '.join(k for k, v in a.items() if v and k != 'busy'))
        sleep(every_s)


def main():
    url = os.environ.get('PLANNER_URL', '').strip().rstrip('/')
    why = wait(lambda: ask(url + '/api/busy')) if url else 'the secret PLANNER_URL is not set (docs/deploy.md)'
    if why:
        print(f'::error::Not redeployed: {why}. The new image is pushed; run this workflow again when the planner is free, or by hand with "Do not wait".')
        return 1
    return 0


if __name__ == '__main__':
    sys.exit(main())
