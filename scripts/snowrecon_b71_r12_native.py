"""Use the lane 10 defaults, with a separate capped tile inventory."""

import subprocess
import snowrecon_b71_r10_native as parent
from snowrecon_b71_r10_native import *
import snowrecon_inputs as inp

DEST = CACHE / "hok-b71-r12"
DEST.mkdir(exist_ok=True)
original = parent.locate


@lru_cache(None)
def tilepath(k):
    p = original(k)
    return p if p.exists() else DEST / p.name


def configure():
    parent.locate = tilepath
    setup()
    n.tiles.D = n.road.D = DEST
    assert read(T / "snow")["pins"] == read(CENSUS)["snow"]


def acquire(keys):
    subprocess.run(["df", "-h", "."], check=True)
    disk()
    for prefix, cap in [("17/", 1500), ("16/", 100)]:
        f = T / ("keys" + prefix[:2])
        previous = read(f) if f.is_file() else []
        extra = [
            k
            for k in dict.fromkeys(keys)
            if k.startswith(prefix) and not tilepath(k).exists() and k not in previous
        ]
        batch = extra[: cap - len(previous)]
        if batch:
            write(f, previous + batch)
            print("acquiring", len(batch), flush=True)
            n.tiles.acquire(batch)


def process(q):
    h = q["shape"]
    out = T / ("trial" + h)
    if not out.exists():
        if not any(tilepath(t).stat().st_size for t in q["keys"]):
            d = dict(id=h, verdict=n.native.VOID, reason="no DEM1A tiles")
        else:
            d = measure(q)
        if d.get("reason") == "gain" and d["margin"] <= 5:
            d["verdict"] = "discretion candidate, pending"
        write(out.with_suffix(f".{mp.current_process().pid}.part"), d)
        out.with_suffix(f".{mp.current_process().pid}.part").replace(out)
    x = read(out)
    return x["verdict"], x.get("reason")


def sweep(queue):
    valid = [q for q in queue if all(tilepath(t).exists() for t in q["keys"])]
    print("ready", len(valid), len(queue), flush=True)
    results = collections.Counter()
    with mp.get_context("fork").Pool(2) as pool:
        for i, x in enumerate(pool.imap_unordered(process, valid, chunksize=3)):
            results[x] += 1
            if i % 100 == 0:
                disk()
                print(i, results, flush=True)
    print(results, flush=True)


if __name__ == "__main__":
    configure()
    queue = read(T / sys.argv[1])
    if isinstance(queue, dict):
        queue = queue["queue"]
    acquire([t for q in queue for t in q["keys"]])
    sweep(queue)
