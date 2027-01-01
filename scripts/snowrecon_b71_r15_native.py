"""Replay complete native lists offline and keep one measurement per union."""

from snowrecon_b71_r15_cases import *
from snowrecon_b71_r12_results import points
from snowrecon_b71_r7_scope import fingerprint

D15 = CACHE / "hok-b71-r15"
D15.mkdir(exist_ok=True)


@lru_cache(None)
def locate15(key):
    p = current(key)
    return p if p.exists() else D15 / p.name


def configure15():
    init()
    parent.locate = locate15
    setup()
    n.tiles.D = n.road.D = D15
    n.tiles.locate = lambda k: D15 / path(k).name
    n.native.locate = n.road.locate = v.h.location = locate15


def test15(k, q):
    h = q["shape"]
    g = geom15(k, q)
    assert v.m.few.c.digest(g) == h
    d = native(dict(q, k=k), g)
    if d.get("reason") == "gain" and d["margin"] <= 5:
        review = d["review"]
        if review.get("otherMisses"):
            d["discretion"] = "another gate failed"
        else:
            d["verdict"] = "unresolved (gain profile)"
    if d.get("reason") == "native relief ceiling" and d["margin"] <= 5:
        d["strictReturnShortByAtLeast"] = 150 - d["actual"]
    if d["verdict"] == "road pending":
        print("ROAD", k, q["group"], h, flush=True)
    return d


def run_town(k, post=False):
    configure15()
    queue = read(W / ("cases" + k))["queue"]
    count = Counter()
    ready = set()
    for q in queue:
        h = q["shape"]
        if h in ready or not all(locate15(t).exists() for t in q["keys"]):
            continue
        ready.add(h)
        dest = W / ("test" + h)
        if not dest.exists():
            if not any(locate15(t).stat().st_size for t in q["keys"]):
                d = dict(id=h, verdict=n.native.VOID, reason="no DEM1A tiles")
            else:
                d = test15(k, q)
            write(dest.with_suffix(".part"), d)
            dest.with_suffix(".part").replace(dest)
        count[read(dest)["verdict"]] += 1
        if len(ready) % 250 == 0:
            print(k, len(ready), count, flush=True)
    print(k, "done", count, flush=True)
    write(W / (("post" if post else "pre") + k), sorted(ready))


def post_town(k):
    run_town(k, True)


if __name__ == "__main__":
    import snowrecon_b71_r12_permit as permit

    post = "post" in sys.argv
    with patch.object(permit, "T", W):
        follow(
            post_town if post else run_town,
            "post" if post else "pre",
            lambda k: (W / ("cases" + k)).exists(),
            3,
        )
