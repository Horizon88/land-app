"""Prioritize complete public road geometry in the corridor and then proven rings."""

from snowrecon_b71_r16_bounds import *
from itertools import product

D16 = CACHE / "hok-b71-r16"
D16.mkdir(exist_ok=True)


@lru_cache(None)
def locate16(u):
    p = locate15(u)
    return p if p.exists() else D16 / p.name


def setup16():
    configure15()
    parent.locate = locate16
    n.tiles.D = n.road.D = D16
    n.tiles.locate = lambda k: D16 / path(k).name
    n.native.locate = n.road.locate = v.h.location = locate16


def request(keys, z):
    f = L / ("used" + z)
    used = read(f) if f.exists() else []
    keys = [u for u in dict.fromkeys(keys) if u not in used and not locate16(u).exists()]
    assert len(used) + len(keys) <= {"16": 200, "17": 1500}[z]
    for i in range(0, len(keys), 100):
        batch = keys[i : i + 100]
        subprocess.run(["df", "-h", "."], check=True)
        disk()
        assert all(
            u.startswith(z + "/")
            and not any(p.with_suffix(".error").exists() for p in [current(u), locate15(u), locate16(u)])
            for u in batch
        )
        used += batch
        write(f, used)
        n.tiles.acquire(batch)
        print("used", z, len(used), flush=True)


def zone_keys(m):
    west, south, east, north = v.geo(m.envelope.buffer(1020)).bounds
    a, b = map(int, core.tile_xy(north, west, 16))
    c, d = map(int, core.tile_xy(south, east, 16))
    return [
        u
        for x, y in product(range(a, c + 1), range(b, d + 1))
        for u in [f"16/{x}/{y}"]
        if v.local(n.road.bounds(u)).distance(m) <= 1003
    ]


def rings():
    rows = prior15()["incompleteRoads"]
    pre = prior15()["roads"]
    history = []
    while True:
        need = Counter()
        last = Counter()
        result = {}
        nearest = lru_cache(None)(n.road.nearest)
        for h, x in rows.items():
            rr = [dict(nearest(tuple(a["base"])), index=a["index"]) for a in pre[h]["roads"]]
            lower = min(a["lower"] for a in rr)
            best = min((a["m"] for a in rr if a["exact"]), default=math.inf)
            assert lower >= x["lower"] - 1e-7 and lower > 1000
            exact = lower >= best
            pending = {a["needed"] for a in rr if "needed" in a and a["lower"] < best}
            if not exact:
                need.update(pending)
                if len(pending) == 1:
                    last.update(pending)
            result[h] = dict(
                before=x["lower"],
                lower=lower,
                roads=rr,
                travel=x["travel"],
                group=x["group"],
                k=x["k"],
                verdict="road review" if exact else "unresolved (road)",
                distance=best if exact else None,
                penalty=best - 1000 if exact else None,
            )
        if history:
            history[-1]["proven"] = sum(v["distance"] != None for v in result.values()) - sum(
                t["proven"] for t in history[:-1]
            )
        f = L / "used16"
        used = read(f) if f.exists() else []
        todo = set(need) - set(used)
        if not todo or len(used) >= 200:
            break
        key = min(todo, key=lambda u: (-last[u], -need[u], u))
        history.append(dict(key=key, demand=need[key], soleNext=last[key]))
        request([key], "16")
    write(L / "rings", dict(rows=result, history=history))
    print(Counter(x["verdict"] for x in result.values()), flush=True)


if __name__ == "__main__":
    setup16()
    keys = read(L / "groups")["roadKeys"]
    print("corridor", len(keys), sum(not locate16(u).exists() for u in keys), flush=True)
    request(keys, "16")
    rings()
