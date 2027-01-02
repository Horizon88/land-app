"""Resume just the remaining 421 sets, in frozen #739 order."""

import shutil
from snowrecon_b71_r19_queue import *
from snowrecon_b71_r20_disk import check, J
import snowrecon_b71_r19_queue as q19
import snowrecon_b71_r19_roads as assess

D20 = CACHE / "hok-b71-r20"
D20.mkdir(exist_ok=True)


@lru_cache(None)
def product19():
    return read("docs/snowrecon_b71_r19.json")


def pending(label="pending keys"):
    return {i: t for i, t in product19()["outcomes"]["pending keys"].items() if t["verdict"] == label}


@lru_cache(None)
def locate20(u):
    f = locate19(u)
    return f if f.exists() else D20 / f.name


def setup20():
    setup19()
    n.tiles.D = n.road.D = D20
    n.tiles.locate = lambda k: D20 / path(k).name
    parent.locate = n.native.locate = n.road.locate = v.h.location = locate20
    roads.B = q18.B = J
    q18.locate18 = locate20


def guard():
    if shutil.disk_usage(J).free < 6 * 2**30:
        raise RuntimeError("pause below 6 GiB")


def fetch(keys, z):
    todo = [u for u in dict.fromkeys(keys) if not locate20(u).exists() and u not in used(z)]
    for i in range(0, len(todo), 60):
        batch = todo[i : i + 60]
        if not check("keys" + z, len(batch)):
            return
        assert os.getenv("SNOWRECON_R20_FETCH") == "1"
        assert all(
            u.startswith(z + "/")
            and not any(
                fn(u).with_suffix(".error").exists()
                for fn in (current, locate15, locate16, locate17, locate18, locate19, locate20)
            )
            for u in batch
        )
        write(J / ("used" + z), used(z) + batch)
        with patch.object(n.tiles, "guard", guard):
            n.tiles.acquire(batch)
        print(z, len(used(z)), flush=True)


def run():
    setup20()
    order = [u for u, _, _ in product19()["queue"]["ranked"]]
    fetch(order, "17")
    with patch.object(q19, "selected", pending):
        jobs = list(cases("pending keys"))
    ready = [q for q in jobs if all(locate20(u).exists() for u in q["keys"])]
    write(J / "jobs", ready)
    print(len(jobs), len(ready), flush=True)
    with mp.get_context("fork").Pool(4) as pool:
        counts = Counter()
        for i, s in enumerate(pool.imap_unordered(q18.one, ready, chunksize=2)):
            counts[s] += 1
            if i % 50 == 0:
                print(i, counts, flush=True)
        print(counts, flush=True)
    with patch.multiple(assess, C=J, setup19=setup20, locate19=locate20, collect=fetch):
        assess.resolve()


if __name__ == "__main__":
    run()
