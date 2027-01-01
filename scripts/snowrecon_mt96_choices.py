"""Preserve singletons, compare the lower lot and connected same-record subsets."""

from snowrecon_mt96 import (
    D,
    W,
    site,
    links,
    key,
    ids,
    base,
    stage,
    lots,
    save,
    read,
    f,
    sh,
    transform,
    edge,
    b,
    patch,
    native,
)
from snowrecon_batch104 import check
import sys


def snow():
    us = f.gate.us
    fit = site["fit"]
    with patch.object(
        us.sl, "fetch", lambda name, url: (us.sl.CACHE / name).read_text()
    ):
        stations = us.inventory()
        rows = []
        for x in fit["stations"]:
            i = x["id"]
            distance = us.sl.distance((fit["lat"], fit["lon"]), stations[i][2])
            rows.append(dict(**us.storm(i), km=distance))
        save(
            D / "storms.json",
            dict(
                first=us.sl.END - us.sl.SEASONS + 1,
                last=us.sl.END,
                gain_cm=us.CFG["snwd_gain_cm"],
                stations=sorted(rows, key=lambda x: x["km"]),
            ),
        )


def alternatives():
    import snowrecon_batch104 as batch

    batch.W = W
    folder = stage("options")
    group = lots()
    control = read(D / "control.json")["lots"]
    assert all(x["same_full_tuple"] and not x["tuple_match"] for x in control.values())
    graph = {
        i: {j for j, v in d.items() if j in group and v["reason"] == "same group"}
        for i, d in links.items()
    }
    shapes = {}
    out = {}
    jobs = {}
    for subset in f.gate.same_owner(graph, dict.fromkeys(graph, 1), list(graph)):
        k = "+".join(subset)
        p = sh.union_all([group[i] for i in subset])
        ll = transform(edge.ll, p)
        shapes[k] = sh.geometry.mapping(ll)
        fit = b.prev.fit(p)
        lines = f.n.roads(ll, ll.centroid.x)
        road = (
            transform(f.n.w.projector(ll.centroid.x)[0], ll).distance(lines)
            if lines is not None
            else None
        )
        x = out[k] = dict(lots=subset, road_m=road, fit=fit, land="unresolved")
        if len(subset) > 3:
            x["reason"] = "outside preferred three-lot comparison"
            continue
        if k == key:
            x.update(
                screen=site["screen"],
                reason=site["reason"],
                measurement=site["measurement"],
            )
            continue
        t = x["screen"] = check(p, fit["floor_m"])
        x["reason"] = (
            "floor " + fit["status"]
            if fit["status"] != "qualified"
            else (
                "no road within 1000 m"
                if road is None or road > 1000
                else (
                    "below calibrated return"
                    if not t["starts"]
                    else (
                        "no qualifying upper terrain" if not t.get("best") else "queued"
                    )
                )
            )
        )
        if ids[-1] in subset and fit["status"] == "qualified":
            code = x["grid"] = edge.bid("MT", subset)
            jobs[code] = f.n.row(code, ll)
        print(k, x["reason"], road, fit["floor_m"], flush=True)
    save(folder / "shapes", shapes)
    save(folder / "layouts", out)
    save(folder / "jobs", jobs)
    base.field.travel()
    trips = read(folder / "travel")
    for k, x in out.items():
        x["travel_km"] = trips[k]
    save(folder / "layouts", out)
    save(D / "options.json", out)


def measure():
    import snowrecon_batch104 as batch

    batch.W = W
    folder = stage("options")
    native.run()
    rows = read(folder / "layouts")
    rows.update(read(folder / "measured"))
    save(D / "options.json", rows)


if __name__ == "__main__":
    for op in sys.argv[1:]:
        globals()[op]()
