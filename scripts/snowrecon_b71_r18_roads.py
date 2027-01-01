"""Road proofs stop at the first unseen tile that can improve a candidate."""

import os
from snowrecon_b71_r18_site import *
from snowrecon_b71_r16_native import native16
from snowrecon_b71_r14_queue import info

D18 = CACHE / "hok-b71-r18"
D18.mkdir(exist_ok=True)


@lru_cache(None)
def locate18(u):
    p = locate17(u)
    return p if p.exists() else D18 / p.name


def setup18():
    setup17()
    parent.locate = locate18
    n.tiles.D = n.road.D = D18
    n.tiles.locate = lambda k: D18 / path(k).name
    n.native.locate = n.road.locate = v.h.location = locate18


def used(z):
    f = B / ("used" + z)
    return read(f) if f.exists() else []


def acquire(keys, z):
    for i in range(0, len(keys), 60):
        batch = [
            u for u in dict.fromkeys(keys[i : i + 60]) if not locate18(u).exists() and u not in used(z)
        ]
        if not batch:
            continue
        if os.getenv("SNOWRECON_R18_FETCH") != "1":
            raise RuntimeError("Frozen replay missing a cached key")
        subprocess.run(["df", "-h", "."], check=True)
        disk()
        assert all(
            u.startswith(z + "/")
            and not any(
                fn(u).with_suffix(".error").exists()
                for fn in [current, locate15, locate16, locate17, locate18]
            )
            for u in batch
        )
        new = used(z) + batch
        assert len(new) <= {"16": 60, "17": 800}[z]
        write(B / ("used" + z), new)
        n.tiles.acquire(batch)
        print(len(new), flush=True)


@lru_cache(None)
def ring(pt):
    crs = core.local_crs(sh.Point(pt))
    p = core.to_metres(sh.Point(pt), crs)
    x, y = map(int, core.tile_xy(pt[1], pt[0], 16))
    rows = []
    for i, j in product(range(x - 13, x + 14), range(y - 13, y + 14)):
        key = f"16/{i}/{j}"
        low = max(0, p.distance(core.to_metres(n.road.bounds(key), crs)) - 2)
        if max(abs(x - i), abs(y - j)) == 13:
            assert low > 5000
        rows.append((low, key))
    return p, crs, sorted(rows)


def prove18(rows):
    log = []
    while True:
        nearest = lru_cache(None)(n.road.nearest)
        demand = Counter()
        last = Counter()
        out = {}
        for h, row in rows.items():
            rr = [dict(nearest(tuple(t["base"])), index=t["index"]) for t in row]
            assert all(t["exact"] or t.get("needed") for t in rr)
            best = min(rr, key=lambda t: (t["lower"], not t["exact"], t["index"]))
            m = best["m"] if best["exact"] else None
            out[h] = dict(
                roads=rr,
                best=best["index"],
                distance=m,
                lower=best["lower"],
                penalty=max(0, m - 1000) if m is not None else None,
            )
            if m is None:
                bound = min([t["m"] for t in rr if t["exact"]] + [math.inf])
                need = {t["needed"] for t in rr if not t["exact"] and t["lower"] < bound}
                demand.update(need)
                if len(need) == 1:
                    last.update(need)
        available = set(demand) - set(used("16"))
        if not available or len(used("16")) >= 60:
            break
        u = min(available, key=lambda u: (-last[u], -demand[u], u))
        log.append([u, last[u], demand[u]])
        acquire([u], "16")
    print(Counter(t["distance"] for t in out.values()), flush=True)
    return dict(rows=out, log=log)


def small():
    setup18()
    z = before()
    acquire(["16/58258/25169", "16/58259/25170"], "16")
    with patch.object(n.road, "ring", ring):
        north = prove18({h: a["roads"] for h, a in z["measured"].items() if "roads" in a})
        write(B / "north", north)
        old = prove18(
            {
                h: [dict(z["proofs"][u], index=i) for i, u in t["proof"]]
                for h, t in z["six"].items()
                if t["distance"] is None
            }
        )
        write(B / "older", old)
        assert all(r["distance"] for r in north["rows"].values())


if __name__ == "__main__":
    small()
