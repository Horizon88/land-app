"""Check each new probe intersection once across the run ledgers."""

from region import *
import lots74 as lots
from measure import n
from pathlib import Path
import shapely as sh


def audit(i):
    w = setup(i)
    intersect.WORK = lots.WORK = w
    prior = set(read(OLD / "lots.json"))
    for j in range(i):
        p = D / f"{j}-lots.json.gz"
        if p.exists():
            prior.update(read(p))
    new = {(s, k): p for (s, k), p in lots.held().items() if f"{s}|{k}" not in prior}
    print(i, len(new), flush=True)
    jobs = []
    rows = {}
    if new:
        lots.areas()
        for s in {s for s, k in new}:
            lots.fee(s)
        if any(s == "UT" for s, k in new):
            lots.ski()
            for name in lots.SERVICES:
                lots.local_layer(name)
        with ThreadPoolExecutor(3) as pool:
            list(pool.map(lots.one, new.items()))
        for (s, k), p in new.items():
            f = lots.stem(s, k)
            v = read(f)
            if v["boundary_ok"]:
                p = sh.from_wkb(f.with_suffix(".wkb").read_bytes())
            key = s + "|" + k
            jobs.append(
                [
                    key,
                    None,
                    None,
                    mapping(sh.make_valid(transform(win.project(win.CRS[s], 4326), p))),
                ]
            )
            v["result"] = v["fit"]["status"]
            if v["result"] == "qualified":
                v["result"] = (
                    "boundary_hold"
                    if not v["boundary_ok"]
                    else (
                        "pending_neighbours"
                        if v.get("neighbour_errors")
                        else "pending_lidar"
                    )
                )
            rows[key] = v
        data = n.access.build(
            Path.home() / ".cache/snowrecon/story/access", [("audit", jobs)]
        )
        for k in rows:
            rows[k]["travel"] = n.travel(data, k)
    win.dump(D / f"{i}-lots.json.gz", rows)


if __name__ == "__main__":
    audit(int(sys.argv[1]))
