"""Replay changed connected sets offline with each lane's frozen tile inventory."""

from snowrecon_b71_r12_remainder import *


def evaluate(k, lane, locate, queue):
    gs, f, indices, rows, prior, trimmed, changed = inventory(k)

    @lru_cache(None)
    def part(i):
        return trimmed[i] if i in trimmed else v.local(gs[indices[i]])

    counts = collections.Counter()
    result = []
    for q in queue:
        t = q["group"]
        h = q["shape"]
        missing = sum(not locate(key).is_file() for key in q["keys"])
        if missing:
            result.append(dict(verdict="unresolved (native coverage)", missing=missing))
            continue
        g = v.geo(sh.union_all([part(i) for i in t], grid_size=1e-6))
        dest = T / ("allow" + str(lane) + h)
        if not dest.exists():
            with patch.object(parent, "site", lambda _: g):
                d = measure(dict(q, k=k))
            write(dest, d)
        d = read(dest)
        r = {a: d[a] for a in ("reason", "verdict", "margin", "actual", "limit", "unit") if a in d}
        if d.get("reason") == "gain" and d["margin"] <= 5:
            r["verdict"] = "discretion candidate, pending"
        if d["verdict"] == "road pending":
            roads = [dict(n.road.nearest(p), index=i) for i, p in points(d)]
            road = min(roads, key=lambda x: x.get("m", math.inf))
            r.update(roads=roads, trial=d["votes"][road["index"]], verdict="unresolved (road)")
            if road["exact"] and road["m"] <= 1000:
                r["verdict"] = "survey pass"
            elif all(x["lower"] > 1000 for x in roads):
                r["verdict"] = "road review"
            print(k, t, h, r["verdict"], flush=True)
        result.append(r)
        counts[r["verdict"]] += 1
    print(k, len(queue), counts, flush=True)
    return result


def native12(k):
    configure()
    queue = read(T / ("regrow" + k))["cases"]
    write(T / ("d12" + k), evaluate(k, 12, tilepath, queue) if queue else [])


if __name__ == "__main__":
    follow(native12, "d12", lambda k: (T / ("regrow" + k)).exists(), 2)
