"""Shrink viable pieces without joining disconnected remnants. Bound every road ring."""

from snowrecon_b71_r15_keys import *
from itertools import combinations


def eligible15(k, q):
    if "piece" not in q:
        return q["group"]
    p = sh.get_parts(union(k, q["group"]))[q["piece"]]
    return [i for i in q["group"] if sh.intersection(p, pieces(k)[i], grid_size=1e-6).area > 0]


def shrink15(k):
    configure15()
    seen = {}
    rows = {}
    for q in read(W / ("cases" + k))["queue"]:
        h = q["shape"]
        file = W / ("test" + h)
        if h not in seen:
            seen[h] = file.exists() and read(file)["verdict"] == "road pending"
        if not seen[h]:
            continue
        t = eligible15(k, q)
        assert t
        root = rows.setdefault(h, dict(q, retained=t, smaller=[]))
        if len(t) < len(root["retained"]):
            root.update(q, retained=t)
    extra = {}
    for h, q in list(rows.items()):
        t = q["retained"]
        for size in range(1, len(t)):
            for sub in combinations(t, size):
                for j, p in enumerate(sh.get_parts(union(k, sub))):
                    if p.area < 6000 + 100 * math.pi or math.dist(p.bounds[:2], p.bounds[2:]) < 300:
                        continue
                    g = v.geo(p)
                    a = v.m.few.c.digest(g)
                    if a == h:
                        continue
                    q["smaller"].append(a)
                    if a in rows or a in extra:
                        continue
                    row = dict(group=list(sub), piece=j, keys=v.tilekeys(g), shape=a)
                    row["retained"] = eligible15(k, row)
                    extra[a] = row
                    dest = W / ("test" + a)
                    if not dest.exists() and all(locate15(u).exists() for u in row["keys"]):
                        write(dest, test15(k, row))
    write(W / ("shrink" + k), dict(roots=rows, extras=extra))
    print(k, len(rows), len(extra), flush=True)


def candidates():
    rows = {}
    for k in base15()["pins"]:
        shrink = read(W / ("shrink" + k))
        for h, q in {**shrink["extras"], **shrink["roots"]}.items():
            dest = W / ("test" + h)
            if dest.exists() and read(dest)["verdict"] == "road pending":
                rows[h] = dict(q, k=k)
    for h, q in read(W / "yuzawa")["rows"].items():
        if read(W / ("test" + h))["verdict"] == "road pending":
            rows[h] = dict(q, k="05207", shape=h, yuzawa=True, retained=q["group"])
    return rows


def roads15(fetch=False):
    configure15()
    rows = candidates()
    bases = {h: points(read(W / ("test" + h))) for h in rows}
    while True:
        required = Counter()
        pool = lru_cache(None)(n.road.nearest)
        out = {}
        for h, pts in bases.items():
            d = read(W / ("test" + h))
            rr = [dict(pool(tuple(p)), index=i) for i, p in pts]
            good = [r for r in rr if r["exact"] and r["m"] <= 1000]
            best = min(good or rr, key=lambda r: r.get("m", math.inf))
            exact = best["exact"] and all(r["lower"] >= best["m"] for r in rr)
            vote = d["votes"][best["index"]]
            short = max(150 - vote["median"], 135 - vote["p25"], 0)
            if good:
                result = "survey pass"
            elif exact:
                result = "fail" if short else "road review"
            else:
                result = "unresolved (road)"
                required.update(
                    set(
                        r["needed"] for r in rr if "needed" in r and r["lower"] < best.get("m", math.inf)
                    )
                )
            out[h] = dict(verdict=result, roads=rr, best=best["index"], shortfall=short)
            if exact or good:
                out[h].update(distance=best["m"], excess=max(0, best["m"] - 1000))
        print(Counter(x["verdict"] for x in out.values()), len(required), flush=True)
        used = read(W / "used16") if (W / "used16").exists() else []
        extra = [
            u
            for u in sorted(required, key=lambda u: (-required[u], u))
            if u not in used and not current(u).with_suffix(".error").exists()
        ]
        if not fetch or not extra or len(used) >= 100:
            break
        request15(extra[: 100 - len(used)], "16")
    write(W / "roads15", out)


if __name__ == "__main__":
    import snowrecon_b71_r12_permit as permit

    if "shrink" in sys.argv:
        stage = "post" if "post" in sys.argv else "pre"
        with patch.object(permit, "T", W):
            follow(shrink15, "shrink", lambda k: (W / (stage + k)).exists(), 2)
    else:
        roads15("fetch" in sys.argv)
