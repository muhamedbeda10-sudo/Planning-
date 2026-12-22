"""The planner's lock (audit H1): with PLANNING_SHARED_KEY set, only a call that carries it (header X-Planning-Key) is
answered. Kept while the planner's own sign-in in front of planner.bedaaps.tech (Authelia, ADR 0110) is not verified;
with no key the planner answers every call, as it did alone on Beda's machine. Production Control no longer calls the
planner nor answers it (ADR 0110): the key is a lock only."""
import hmac, os


def key():
    return (os.environ.get('PLANNING_SHARED_KEY') or '').strip()


def locked():
    return bool(key())


def key_ok(given):
    """a call carries the same key (constant-time compare); no key set = nobody matches"""
    k = key()
    return bool(k) and bool(given) and hmac.compare_digest(str(given).strip().encode('utf-8'), k.encode('utf-8'))
