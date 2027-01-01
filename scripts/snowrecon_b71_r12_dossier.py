"""Smallest passing sets, Run 150 routes and cached full-catchment exposure."""

import snowrecon_b71_r10_dossier as previous
from snowrecon_b71_r12_results import *
from snowrecon_b71_r12_zone import zones
from itertools import combinations


def minimal(good):
    accepted = []
    for q in sorted(good, key=lambda q: (len(q["group"]), q["shape"])):
        if not any(x["k"] == q["k"] and set(x["group"]) <= set(q["group"]) for x in accepted):
            accepted.append(q)
    return accepted


def shrink(good):
    additional = {}
    for q in minimal(good):
        m = lots(q["k"])
        for size in range(1, len(q["group"])):
            for sub in combinations(q["group"], size):
                g = sh.union_all(m[list(sub)])
                h = v.m.few.c.digest(g)
                if g.geom_type == "Polygon":
                    extra = dict(k=q["k"], group=list(sub), shape=h, keys=v.tilekeys(g), source="shrink")
                    assert all(tilepath(k).is_file() for k in extra["keys"])
                    if h not in additional:
                        process(extra)
                        additional[h] = extra
    return additional


def record(q, rd):
    d = result(q)
    t = d["votes"][rd["index"]]
    return dict(
        id=q["shape"],
        point=rd["base"],
        trial=t,
        lift=d["lines"][rd["index"]],
        road=rd,
        keys=q["keys"],
        members=list(map(mapping, lots(q["k"])[q["group"]])),
    )


def dossier(q, rd):
    h = q["shape"]
    assert q["k"] == "15225"
    dest = T / ("dossier" + h)
    if dest.exists():
        return read(dest)
    configure()
    x = record(q, rd)
    write(T / "short", [x])
    with patch.object(v, "resorts", lambda: previous.nearby(site(q))):
        v.resort([x])
    if not (T / ("route" + h)).exists():
        v.routes5()
        write(T / ("route" + h), read(T / "routed")[0])
    x = read(T / ("route" + h))
    for route in x["route"].values():
        for seg in route.get("segments", []):
            seg["source"] = "Chubu OSM"
    write(T / "routed", [x])
    a4 = previous.hazard
    original = a4.window

    def offline(asset, start, size, live):
        return original(asset, start, size, False)

    def local_only(keys):
        assert all(tilepath(k).exists() for k in keys)

    with patch.object(a4, "window", offline), patch.object(a4, "start5", configure), patch.object(
        a4, "fetch5", local_only
    ), patch.object(a4, "cover", previous.cover):
        a4.execute()
    hazard = read(T / ("haz-" + h))
    previous.neighbourhood(q, x, hazard["cat"])
    x.update(
        rule10=read(T / "rule10")[h],
        hazard=hazard,
        land=read(T / "neighbours"),
        zones=zones(site(q)),
        group=q["group"],
    )
    write(dest, x)
    return x


def run(qs):
    configure()
    rows = {q["shape"]: dict(q, source=q.get("source", "alternate")) for q in qs}
    good = selection(rows)[0]
    for h, q in shrink(good).items():
        rows.setdefault(h, q)
    good = selection(rows)[0]
    roads = prove(good)
    base = read(inp.B71_R10)["rows"][0]
    selected = minimal([q for q in good if verdict(roads[q["shape"]][0]) in ("pass", "road review")])
    picks = [q for q in selected if q["shape"] != base["shape"]]
    print(len(good), len(picks), flush=True)
    pending = []
    for q in picks:
        h = q["shape"]
        rd = roads[h][0]
        print(q["k"], q["group"], rd.get("m"), flush=True)
        assert q["k"] == "15225" and rd["exact"]
        if not (T / ("route" + h)).exists() and not (T / ("dossier" + h)).exists():
            pending.append(record(q, rd))
    if pending:
        write(T / "short", pending)
        v.routes5()
        for x in read(T / "routed"):
            write(T / ("route" + x["id"]), x)
    for q in picks:
        dossier(q, roads[q["shape"]][0])
    return picks


if __name__ == "__main__":
    run(read(T / "altqueue"))
