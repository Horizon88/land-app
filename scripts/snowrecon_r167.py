"""Hokkaido corridor census. Scratch/paths lists local archive candidates."""

from snowrecon_r160 import *
from snowrecon_r159 import sha
from collections import Counter, defaultdict
import shutil, multiprocessing as mp


def guard():
    assert shutil.disk_usage(T).free >= 5 * 1024**3


def extract(pair):
    code, info = pair
    dst = T / ("lots" + code)
    if dst.exists():
        return
    guard()
    for f in paths:
        if (
            f.name[:5] == code
            and f.is_file()
            and [f.stat().st_size, sha(f.read_bytes())] in pins.get(f.name, [])
        ):
            assert sha(f.read_bytes()) == info["sha256"]
            break
    else:
        return print(code, "unresolved: pinned archive unavailable locally", flush=True)
    raw = np.array([g for g, _ in m.few.b.whole_lots(m.r.v.fringe.stream(f))])
    assert len(raw) == info["whole"], code
    arr = raw[sh.intersects(zone, raw)]
    ids = hashes(arr)
    assert len(ids) == len(set(ids))
    save(dst.name, dict(zip(ids, arr)))
    print(code, len(arr), flush=True)


def archives():
    global paths, pins, zone
    from snowrecon_hok_b71_r4 import circle

    zone = circle()
    sh.prepare(zone)
    paths = list(map(Path, (T / "paths").read_text().splitlines()))
    pins = read(inp.R159)["pins"]
    prior = read(inp.HOK_B71_R4_CENSUS)["towns"]
    rows = read(inp.HOK_B71_CENSUS)["towns"]
    todo = [
        (k, v)
        for k, v in rows.items()
        if v.get("whole") and prior[k]["whole"] > prior[k]["outside"]
    ]
    print(len(todo), flush=True)
    with mp.get_context("fork").Pool(3) as pool:
        pool.map(extract, sorted(todo, key=lambda x: x[1]["whole"]), chunksize=1)


if __name__ == "__main__":
    import sys

    globals()[sys.argv[1]]()
