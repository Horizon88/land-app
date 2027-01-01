"""Prove all Aomori starts first, then discharge other road holds by marginal demand."""

from snowrecon_b71_r16_roads import *

R = T / "lane17"
R.mkdir(exist_ok=True)
D17 = CACHE / "hok-b71-r17"
D17.mkdir(exist_ok=True)
A = "02321"
BASE = "16/58302/24646"


@lru_cache(None)
def prior():
    return read(P16 + ".json")


@lru_cache(None)
def locate17(u):
    p = locate16(u)
    return p if p.exists() else D17 / p.name


def setup17():
    setup16()
    parent.locate = locate17
    n.tiles.D = n.road.D = D17
    n.tiles.locate = lambda k: D17 / path(k).name
    n.native.locate = n.road.locate = v.h.location = locate17


def fetch17(keys, z):
    file = R / ("used" + z)
    used = read(file) if file.exists() else []
    for i in range(0, len(keys), 100):
        batch = [
            u for u in dict.fromkeys(keys[i : i + 100]) if u not in used and not locate17(u).exists()
        ]
        if not batch:
            continue
        subprocess.run(["df", "-h", "."], check=True)
        disk()
        assert all(
            u.startswith(z + "/")
            and not any(
                fn(u).with_suffix(".error").exists() for fn in [current, locate15, locate16, locate17]
            )
            for u in batch
        )
        used += batch
        assert len(used) <= dict(zip(["16", "17"], [150, 1200]))[z]
        write(file, used)
        n.tiles.acquire(batch)
        print(z, len(used), flush=True)


def prove(rows, allbases):
    log = []
    while True:
        demand = Counter()
        last = Counter()
        result = {}
        proof = lru_cache(None)(n.road.nearest)
        for h, x in rows.items():
            rr = [
                dict(proof(tuple(t["base"])), index=t.get("index", i)) for i, t in enumerate(x["roads"])
            ]
            best = min((t["m"] for t in rr if t["exact"]), default=math.inf)
            lower = min(t["lower"] for t in rr)
            keys = {t["needed"] for t in rr if "needed" in t and (allbases or t["lower"] < best)}
            if keys:
                demand.update(keys)
                if len(keys) == 1:
                    last.update(keys)
            result[h] = dict(roads=rr, lower=lower, distance=best if best <= lower else None)
        used = read(R / "used16")
        keys = sorted(set(demand) - set(used), key=lambda u: (-last[u], -demand[u], u))[
            : 150 - len(used)
        ]
        if not keys:
            break
        chosen = keys if allbases else keys[:1]
        log.extend([[u, last[u], demand[u]] for u in chosen])
        fetch17(chosen, "16")
    print(
        len(result),
        Counter(t["distance"] != None for t in result.values()),
        min(t["lower"] for t in result.values()),
        flush=True,
    )
    return dict(rows=result, log=log)


if __name__ == "__main__":
    setup17()
    p = prior()
    ao = {h: x for h, x in p["pending"].items() if x["k"] == A}
    assert len(ao) == 154 and all(45832 in x["group"] for x in ao.values())
    fetch17([BASE], "16")
    write(R / "ao", prove(ao, True))
    extra = {h: x for h, x in p["pending"].items() if h not in ao}
    for x in list(extra.values()):
        for t in x["smaller"]:
            if t.get("roads"):
                extra[t["shape"]] = t
    write(R / "other", prove(extra, False))
    write(R / "six", prove({h: x for h, x in p["rings"]["rows"].items() if not x["distance"]}, False))
