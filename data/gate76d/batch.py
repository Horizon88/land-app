"""Use #571 queues and lock IDs, with isolated scratch and a fresh run meter."""

import windows74 as win
from baseline import *
from concurrent.futures import ThreadPoolExecutor
import sys


def setup(index):
    w = Path(".west/d76") / str(index)
    w.mkdir(exist_ok=True)
    (w / "bytes").touch()
    if not (w / "bytes").stat().st_size:
        (w / "bytes").write_text("0")
    win.WORK = win.edges.W = w
    return w


def schedule():
    order = [
        "Wasatch",
        "Summit",
        "Cache",
        "Morgan",
        "Davis",
        "Weber",
        "Salt Lake",
        "Utah",
        "Rich",
        "Daggett",
        "Duchesne",
        "Uintah",
    ]
    pending = {}
    for s in ["UT", "NV"]:
        old = read(OLD / (s + "-windows.json.gz"))
        pending[s] = [
            v
            for v in read(OLD / (s + "-queue.json.gz"))
            if old[win.dest(s, v).stem]["status"] != "screened"
        ]
    ut = sorted(
        pending["UT"],
        key=lambda q: (q["area"] not in order, not q["priority"], q["order"]),
    )
    assert len(ut) + len(pending["NV"]) == 3390
    return (
        [("UT", q) for q in ut[:280]]
        + [("NV", q) for q in pending["NV"]]
        + [("UT", q) for q in ut[280:]]
    )


def tasks_for(index):
    if index >= 11:
        previous = {}
        for i in range(index):
            p = D / f"{i}-windows.json.gz"
            if p.exists():
                previous.update(read(p))
        if index == 11:
            previous = {
                k: v
                for i in [4, 6]
                for k, v in read(D / f"{i}-windows.json.gz").items()
            }
        return [
            (s, q)
            for s, q in schedule()
            if previous.get(win.dest(s, q).stem, {}).get("status") == "pending_retry"
        ]
    if index == 10:
        failed = read(D / "0-windows.json.gz")
        nv = [
            (s, q)
            for s, q in schedule()[:350]
            if failed[win.dest(s, q).stem]["status"] != "screened"
        ]
        old = read(OLD / "AK-windows.json.gz")
        return nv + [
            ("AK", q)
            for q in read(OLD / "AK-queue.json.gz")
            if old[win.dest("AK", q).stem]["status"] != "screened"
        ]
    return schedule()[350 * index : 350 * (index + 1)]


def fetch(index):
    w = setup(index)
    tasks = schedule()[index * 350 : (index + 1) * 350]

    def run(item):
        win.fetch(item)
        print(win.dest(*item).stem, win.budget(), flush=True)

    with ThreadPoolExecutor(5) as pool:
        list(pool.map(run, tasks))


if __name__ == "__main__":
    fetch(int(sys.argv[1]))
