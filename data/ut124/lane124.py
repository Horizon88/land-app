from lane123 import f, read, util, Path, patch, requests, replay
from contextlib import contextmanager
from urllib.parse import urlsplit
from rank121 import sixth
from guard122 import role
from group120 import screen
import json

spec = util.spec_from_file_location("meter124", "data/ut120/run120.py")
meter = util.module_from_spec(spec)
spec.loader.exec_module(meter)
m = meter.m
m.D = Path("data/ut124")
m.W = Path(".west/ut124-scratch")
m.marker = ".lane-UsaD124"
iron = read("data/ut123/iron.json")
ids = list(read("data/ut123/iron-flags.json"))
old = read("docs/snowrecon_us/weber-capacity/UT-IRON-D-0316-0319-0000.json")
send = meter.send


def logged(session, method, url, **kw):
    session.trust_env = False
    kw.setdefault("headers", {})[
        "User-Agent"
    ] = "SnowRecon/21.24 public parcel and ski boundary research"
    r = send(session, method, url, **kw)
    logged.retry = r.headers.get("Retry-After")
    return r


def paced(session, method, url, **kw):
    import fcntl

    with (m.W / "meter.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        return locked(session, method, url, **kw)


def locked(session, method, url, **kw):
    host = urlsplit(url).hostname
    book = m.load("disk")
    if any(
        x["host"] == host and x["status"] in (401, 403, 499, 429, 503)
        for x in book["requests"]
    ):
        raise ValueError("host stopped")
    logged.retry = None
    try:
        return meter.request(session, method, url, **kw)
    finally:
        d = m.load("disk")
        if len(d["requests"]) > len(book["requests"]):
            d["requests"][-1]["retry_after"] = logged.retry
            m.save("disk", d)


@contextmanager
def live():
    with patch.object(meter, "send", logged), patch.object(
        requests.Session, "request", paced
    ), patch.object(f.edges, "get", f.fetch), patch.object(
        f.b, "fetch", f.fetch
    ), patch.object(
        replay.gates.sl, "fetch", replay.local
    ):
        yield


if __name__ == "__main__":
    assert not (m.D / "disk.json").exists()
    m.save("disk", dict(requests=[], bytes=0, cleanup=[]))
    m.cleanup("start")
