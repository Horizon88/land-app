"""Add a road-side alternative only when the native longest stop missed reach."""

from native127 import *


def extend():
    views = read(W / "variants")
    jobs = read(W / "shapes")
    kept = read(W / "new-kept")
    for i, tag in enumerate(list(jobs)[:8]):
        v = views[tag]
        if (
            not tag.endswith("|base")
            or read(W / f"grid{i}.result")["terrain"]["road_m"] <= 1000
        ):
            continue
        options = [
            k
            for k, x in views.items()
            if x["parent"] == v["parent"]
            and len(x["lots"]) == len(v["lots"]) + 1
            and x.get("road_m", 1e9) < v["road_m"]
            and x["fit"]["status"] == "qualified"
        ]
        if not options:
            continue
        key = min(options, key=lambda k: views[k]["road_m"])
        x = views[key]
        assert read(D / "verification.json")[key]
        p = sh.union_all([sh.from_wkb(kept[j]["retained"]) for j in x["lots"]])
        assert p.geom_type == "Polygon"
        jobs[key] = sh.geometry.mapping(transform(edge.ll, p))
        x["roles"][x["lots"][-1]] = ["road reach test"]
        x["reason"] = "shortlisted after native road miss"
        # The extra 319 lot crosses into the adjoining southern tile.
        urls = read(W / f"grid{i}.json")
        if v["rank"] == 319:
            urls += read(W / "grid6.json")
        save(W / f"grid{list(jobs).index(key)}.json", urls)
    assert len(jobs) <= 12
    save(W / "shapes", jobs)
    save(W / "variants", views)
    mt.b.W = W
    mt.b.travel()
    print(list(jobs), flush=True)
    acquire()
    measure()


if __name__ == "__main__":
    extend()
