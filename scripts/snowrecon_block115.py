"""Enumerate every edge-connected layout retaining the O19 return. Rank on native capacity."""

from snowrecon_o19_115 import (
    D,
    W,
    P,
    read,
    save,
    stage,
    clean,
    patch,
    old,
    r,
    queue,
    base,
    sh,
    transform,
    edge,
    xy,
    b,
    m,
    routes,
    ids,
    names,
    A,
    itertools,
    sys,
    retry,
)
import snowrecon_o19_summit114 as summit
from snowrecon_publish_o19_114 import classify
from snowrecon_ravalli113 import connected
import numpy as np


def mapping():
    extra = read(A / "snowrecon_us_mt_o19_alt/ring.json")["lots"]
    others = set(extra) - set(ids)
    for key, v in read(A / "snowrecon_us_rank_mt63/chain.json")["links"].items():
        ab = set(key.split("+"))
        if v["shared_m"] > 0 and ab.intersection(ids):
            others.update(ab - set(ids))
    return {
        names.get(k, "N" + str(i)): k for i, k in enumerate(ids + sorted(others), 1)
    }


def prepare():
    folder = D / "basin"
    folder.mkdir(exist_ok=True)
    ring = read(D / "ring.json")
    stage("extra")
    extra = {}
    for label, k in mapping().items():
        if k in ids:
            continue
        if ring[label]["block"] == "O19-A" and max(ring[label]["edges"].values()) > 0:
            extra[label] = retry(queue.lookup, k)[1]
    clean("extra")
    retained = read(P / "basin/retained.json")
    if extra:
        sub = D / "extra"
        sub.mkdir(exist_ok=True)
        save(sub / "upper-polygons.json", extra)
        with patch.multiple(queue, D=D, stage=stage, clean=clean):
            queue.layers("extra")
        retained.update(read(sub / "retained.json"))
    save(folder / "retained.json", retained)


def shapes():
    with patch.object(queue, "D", D):
        return queue.shapes("basin")


def acquire():
    with patch.multiple(old, D=D, W=W, stage=stage):
        old.acquire()


def scan():
    ps = shapes()
    edges = {
        k: {
            j: p.boundary.intersection(q.boundary).length
            for j, q in ps.items()
            if j != k
        }
        for k, p in ps.items()
    }
    save(D / "edges.json", edges)
    info = read(D / "basin/native.json")[0]["info"]
    x, y, X, Y = info["bounds"]
    z, t = routes.loop.smaller(
        np.load(W / "basin/grid0.npy", mmap_mode="r"), m.rt.Affine(1, 0, x, 0, -1, Y)
    )
    slope = m.sweep.base_angle(z)
    samples = {}
    for k, p in ps.items():
        mask = m.sweep.geometry_mask(
            [transform(xy, transform(edge.ll, p))], z.shape, t, invert=True
        )
        samples[k] = z[mask], slope[mask]
    prior = {
        tuple(sorted(row["lots"])): i for i, row in read(P / "comparison.json").items()
    }
    results = []
    for size in range(1, 6):
        for group in itertools.combinations(sorted(ps), size):
            if "15" not in group or not connected(group, edges):
                continue
            p = sh.union_all([ps[k] for k in group])
            fit = b.prev.fit(p)
            data = dict(
                lots=group,
                fit=fit,
                prior=prior.get(group),
                block="O19-A",
                status="eligible",
            )
            results.append(data)
            if fit["status"] != "qualified":
                data["status"] = fit["status"]
                continue
            top = max(float(samples[k][0].max()) for k in group)
            low = min(float(samples[k][0].min()) for k in group)
            vert = max(0, top - max(fit["floor_m"], low))
            lo, hi = m.rt.us.CFG["ski_degrees"]
            ac = (
                sum(
                    int(
                        (
                            (samples[k][0] >= fit["floor_m"])
                            & (samples[k][1] >= lo)
                            & (samples[k][1] <= hi)
                        ).sum()
                    )
                    for k in group
                )
                * 9
                / m.rt.us.ACRE
            )
            data.update(
                vertical_m=vert,
                screen_days=m.rt.us.capacity(ac, vert)["private_tracked"][
                    "days_without_refill"
                ],
                start_margin_m=read(P / "stop-1.json")["best"]["start_m"]
                - fit["floor_m"],
            )
    ranked = sorted(
        [x for x in results if not x["prior"] and x["status"] == "eligible"],
        key=lambda x: (-x["screen_days"], len(x["lots"])),
    )
    fits = {1: next(x for x in results if x["prior"] == "1")}
    for i, v in enumerate(ranked[:11], 2):
        fits[i] = v
    for i, v in fits.items():
        v["replay"] = i
    for v in ranked[11:]:
        v["status"] = "screen only · 12 replay limit"
    save(D / "candidates.json", results)
    save(D / "basin/fits.json", fits)
    print(
        "sets",
        len(results),
        [(v["lots"], round(v["screen_days"], 3)) for v in ranked[:15]],
    )


def replay():
    grid = read(D / "basin/native.json")[0]
    with patch.object(queue, "D", D), patch.multiple(
        m, D=D, W=W, stage=stage
    ), patch.object(routes, "D", D), patch.multiple(summit, D=D, W=W, shapes=shapes):
        for n in read(D / "basin/fits.json"):
            i = int(n)
            m.measure("basin", [i])
            v = read(D / f"stop-{i}.json")
            assert (
                v["best"] == v["longest"]
                and v["best"]["drop_m"] >= read(P / "stop-1.json")["best"]["drop_m"]
            )
            if not (D / f"route-{i}.json").exists():
                routes.verify("basin", i)
            route = read(D / f"route-{i}.json")
            if not (D / f"high-{i}.json").exists():
                save(D / f"high-{i}.json", summit.measure(i))
            high = read(D / f"high-{i}.json")
            print(i, classify(grid, v, route, high))
            if i == 1:
                assert v["terrain"] == read(P / "stop-1.json")["terrain"]
                assert route["exposure"] == read(P / "route-1.json")["exposure"]


if __name__ == "__main__":
    for op in sys.argv[1:]:
        globals()[op]()
