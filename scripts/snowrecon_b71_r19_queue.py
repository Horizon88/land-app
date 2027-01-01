"""Frozen #731 order and bounded lane-local receipts."""

from snowrecon_b71_r18_queue import *
import snowrecon_b71_r18_roads as roads
import snowrecon_b71_r18_queue as q18
import os

C = T / "lane19"
C.mkdir(exist_ok=True)
P19 = "docs/snowrecon_b71_r19"


@lru_cache(None)
def lane18():
    return read("docs/snowrecon_b71_r18.json")


D19 = CACHE / "hok-b71-r19"
D19.mkdir(exist_ok=True)


@lru_cache(None)
def locate19(u):
    p = locate18(u)
    return p if p.exists() else D19 / p.name


def setup19():
    setup18()
    parent.locate = locate19
    n.tiles.D = n.road.D = D19
    n.tiles.locate = lambda k: D19 / path(k).name
    n.native.locate = n.road.locate = v.h.location = locate19
    roads.B = q18.B = C
    q18.locate18 = locate19


def collect(keys, z):
    for i in range(0, len(keys), 60):
        batch = [
            u for u in dict.fromkeys(keys[i : i + 60]) if not locate19(u).exists() and u not in used(z)
        ]
        if not batch:
            continue
        assert os.getenv("SNOWRECON_R19_FETCH") == "1"
        subprocess.run(["df", "-h", "."], check=True)
        disk()
        assert all(
            u.startswith(z + "/")
            and not any(
                fn(u).with_suffix(".error").exists()
                for fn in [current, locate15, locate16, locate17, locate18, locate19]
            )
            for u in batch
        )
        new = used(z) + batch
        assert len(new) <= {"16": 80, "17": 1500}[z]
        write(C / ("used" + z), new)
        n.tiles.acquire(batch)
        print(len(new), flush=True)


def selected(label):
    return {i: t for i, t in lane18()["outcomes"].items() if t["verdict"] == label}


def cases(label):
    need = {h for row in selected(label).values() for h, s in row["parts"].items() if s == label}
    for k in sorted({i.split("/")[0] for i in selected(label)}):
        for q in read(W / ("cases" + k))["queue"]:
            if q["shape"] in need:
                need.remove(q["shape"])
                yield dict(q, k=k)
    assert not need, len(need)


def order():
    return [u for u, _, _ in lane18()["queue"]["ranked"]]


if __name__ == "__main__":
    setup19()
    collect([u for u in order() if not locate19(u).exists()][: int(sys.argv[1])], "17")
