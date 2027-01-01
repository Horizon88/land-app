"""Resolve disconnected footprints one connected piece at a time. No bridging gaps."""

from snowrecon_b71_r15_geometry import *
from snowrecon_b71_r12_permit import follow


@lru_cache(None)
def fourteen():
    return read(P14 + ".json")


def union(k, t):
    return sh.union_all([pieces(k)[i] for i in t], grid_size=1e-6)


def geom15(k, q):
    m = union(k, q["group"])
    return v.geo(sh.get_parts(m)[q["piece"]] if "piece" in q else m)


def setup_town(k):
    g = ledger15(k)
    stops = g["stops"]
    out = []
    screened = []
    cache = {}

    def enqueue(m, i, t, j=None):
        digest = sha(m.wkb)
        if digest not in cache:
            a = v.geo(m)
            cache[digest] = (v.m.few.c.digest(a), v.tilekeys(a))
        h, keys = cache[digest]
        q = dict(group=t, shape=h, keys=keys, row=i)
        if j is not None:
            q["piece"] = j
        out.append(q)

    for i, (t, why, val) in enumerate(stops):
        if why == "unresolved chord":
            enqueue(union(k, t), i, t)
        elif why == "unresolved disconnected parts":
            parts = sh.get_parts(union(k, t))
            assert len(parts) == val, (k, t, len(parts), val)
            for j, m in enumerate(parts):
                if m.area < 6000 + 100 * math.pi:
                    screened.append([i, j, "area", m.area])
                    continue
                b = m.bounds
                bound = math.hypot(b[2] - b[0] - 20, b[3] - b[1] - 20)
                if bound < 300:
                    screened.append([i, j, "box", bound])
                    continue
                inset = m.buffer(-10)
                span = max(
                    (
                        math.dist(r.bounds[:2], r.bounds[2:])
                        for r in sh.get_parts(inset)
                        if not r.is_empty
                    ),
                    default=0.0,
                )
                if span < 300:
                    screened.append([i, j, "span", span])
                    continue
                enqueue(m, i, t, j)
    updates = prev()["correction"]["updates"][k]
    for i, q in enumerate(g["cases"], len(stops)):
        d = updates.get(q["shape"], q)
        if d["verdict"] in ("unresolved (native coverage)", "unresolved (road)"):
            out.append(dict(row=i, group=q["group"], shape=q["shape"], keys=q["keys"]))
    # Retain each group's row even when a single connected piece is shared.
    target = W / ("cases" + k)
    write(target.with_suffix(".part"), dict(queue=out, bounds=screened))
    target.with_suffix(".part").replace(target)
    print(k, len(screened), len(out), len(cache), flush=True)


if __name__ == "__main__":
    import snowrecon_b71_r12_permit as permit

    write(W / "towns", list(base15()["pins"]))
    with patch.object(permit, "T", W):
        follow(setup_town, "cases", lambda k: (W / ("parts" + k)).exists(), 3)
