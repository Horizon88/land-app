"""Shared native replay and strict cumulative tile budgets."""

from snowrecon_b71_r13_scope import *
import snowrecon_b71_r12_north as north
import snowrecon_b71_r12_native as oldnative
import snowrecon_b71_r12_results as results

D = CACHE / "hok-b71-r13"
D.mkdir(exist_ok=True)


@lru_cache(None)
def path(key):
    p = oldnative.tilepath(key)
    return p if p.exists() else D / p.name


def init():
    configure()
    parent.locate = path
    setup()
    n.tiles.D = n.road.D = D
    results.DEST = D
    results.acquire = acquire13
    parent.site = geom


def acquire13(keys):
    for prefix, cap in [("17", 1200), ("16", 100)]:
        f = T / ("keys" + prefix)
        used = read(f) if f.exists() else []
        extra = [
            k
            for k in dict.fromkeys(keys)
            if k.startswith(prefix + "/") and not path(k).exists() and k not in used
        ]
        batch = extra[: cap - len(used)]
        if batch:
            subprocess.run(["df", "-h", "."], check=True)
            disk()
            write(f, used + batch)
            print(prefix, len(batch), flush=True)
            n.tiles.acquire(batch)


def select():
    for h, r in ledger()["results"].items():
        if r["k"] == K and (r.get("minimal") == h and r["verdict"] == "pass" or r.get("discretion")):
            yield dict(shape=h, k=K, group=r["group"], keys=v.tilekeys(geom(r)), source="north")


def test(q):
    h = q["shape"]
    f = T / ("trial" + h)
    if not f.exists():
        write(f, measure(q))
    d = read(f)
    r = ledger()["results"][h]
    print(h[:8], d["verdict"], flush=True)
    assert d["verdict"] == "road pending"
    i = next(i for i, line in enumerate(d["lines"]) if line == r["lift"])
    t = d["votes"][i]
    assert t["median"] == r["median"] and t["p25"] == r["p25"]
    rd = dict(n.road.nearest(t["base"]["point"]), index=i)
    assert rd["exact"] and rd["m"] == r["road"]
    return h, [rd]


def build(q, rd):
    d = result(q)
    i = rd["index"]
    return dict(
        id=q["shape"],
        point=rd["base"],
        trial=d["votes"][i],
        lift=d["lines"][i],
        road=rd,
        keys=q["keys"],
        members=[mapping(parts(K)[j]) for j in q["group"]],
    )


if __name__ == "__main__":
    init()
    qs = list(select())
    assert len(qs) == 12
    roads = dict(map(test, qs))
    write(T / "rd13", roads)
    if (T / "local06322").exists():
        with patch.object(north, "record", build), patch.object(north, "site", geom):
            north.routes(K, qs, roads)
