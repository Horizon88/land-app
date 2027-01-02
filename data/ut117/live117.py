"""Serial public lookups, no request parameters or response bodies in logs."""

from control116 import *
import control116 as old
import time, threading, datetime as dt, email.utils
from urllib.parse import urlsplit

D = Path("data/ut117")


def save117(k, v):
    write(D / (k + ".json"), v)


def get117(k):
    return read(D / (k + ".json"))


lock = threading.Lock()


def delay(value, now):
    try:
        return max(0, int(value))
    except (TypeError, ValueError):
        try:
            return max(0, email.utils.parsedate_to_datetime(value).timestamp() - now)
        except Exception:
            return 60


class Limited(BaseException):
    pass


def paced(method, url, **kw):
    host = urlsplit(url).hostname
    if "amazonaws.com" in host:
        return guard(method, url, **kw)
    state = "arcgis.com" in host
    with lock:
        path = W / "pace"
        events = read(path) if path.exists() else []
        if sum(v["status"] == 429 for v in events) >= 2:
            raise Limited()
        wait = 2 if state else 0.75
        if events:
            time.sleep(max(0, events[-1]["at"] + wait - time.time()))
        at = time.time()
        v = dict(
            at=at,
            utc=dt.datetime.fromtimestamp(at, dt.timezone.utc).isoformat(),
            host=host,
            min_interval_s=wait,
            status="error",
        )
        try:
            r = guard(method, url, **kw)
            v["status"] = r.status_code
            if "json" in r.headers.get("Content-Type", "") or "arcgis" in url.lower():
                try:
                    v["status"] = r.json().get("error", {}).get("code", r.status_code)
                except Exception:
                    pass
            if v["status"] == 429:
                pause = delay(r.headers.get("Retry-After"), time.time())
                v["backoff_s"] = pause
                edges.charge(len(r.content))
                if any(e["status"] == 429 for e in events):
                    raise Limited()
                time.sleep(max(60, pause))
                raise Slow()
            return r
        finally:
            events.append(v)
            write(path, events)


class Slow(Exception):
    pass


def request(*args, **kw):
    try:
        return paced(*args, **kw)
    except Slow:
        with (W / "df").open("a") as f:
            print(
                subprocess.check_output(["df", "-k", "."])
                .splitlines()[-1]
                .split()[3]
                .decode(),
                file=f,
            )
        return paced(*args, **kw)


def audit():
    def output(k, v):
        if k == "references" and not any(r["outcome"] == "match" for r in v):
            assert Counter((r["county"], r["keyed"]) for r in v) == Counter(
                (r["county"], r["keyed"]) for r in load116(k)
            )
        save117(k, v)

    with patch.object(edges.requests, "request", request), patch.object(
        old, "put", output
    ):
        try:
            old.audit()
        except Limited:
            save117(
                "references",
                [
                    dict(
                        v,
                        date=str(date.today()),
                        reason="unresolved after repeated 429",
                    )
                    for v in load116("references")
                ],
            )
        finally:
            save117("pace", read(W / "pace"))


if __name__ == "__main__":
    audit()
