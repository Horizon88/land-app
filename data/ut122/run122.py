"""Read the pinned surveys. Isolate the request log and temporary tiles."""

from lane121 import util, Path, read
import requests

spec = util.spec_from_file_location("meter122", "data/ut120/run120.py")
meter = util.module_from_spec(spec)
spec.loader.exec_module(meter)
m = meter.m
m.shared.extend([m.W, Path(".west/ut121-scratch")])
m.W = Path(".west/ut122-scratch")
m.marker = ".lane-UsaD122"
m.D = Path("data/ut122")


def old(name):
    return read("data/ut120/" + name + ".json")


def first():
    assert not (m.D / "disk.json").exists()
    m.save("disk", dict(requests=[], bytes=0, cleanup=[]))
    m.cleanup("start")
    prev = read("data/ut121/results.json")
    assert len(prev) == 15 and all(
        not r["endpoints"]["supported"] for r in prev.values()
    )
    m.save(
        "prior",
        dict(
            layouts=len(read("data/ut121/layouts.json")),
            measured=len(prev),
            longest_m=max(r["endpoints"]["longest_m"] for r in prev.values()),
            qualified=0,
        ),
    )
    rings = old("rings")
    results = old("weber-results")
    for k, r in rings.items():
        a, b = r["ids"]
        for i, contacts in r["contacts"].items():
            for x in contacts:
                x["role"] = (
                    "already tested"
                    if x["lot"] in (a, b)
                    else (
                        "no verified match"
                        if x["relation"] != "same"
                        else "no positive edge" if not x["edge_m"] else "untried"
                    )
                )
                assert x["role"] != "untried"
        r["status"] = "no_untried_neighbour"
        r["before_m"], r["after_m"] = [
            results[k + "-" + i]["endpoints"]["longest_m"] for i in ["1", "2"]
        ]
        r["short_m"] = 150 - r["after_m"]
        r["new_checks"] = 0
    m.save("rings", rings)
    m.cleanup("rings")


def catalog():
    import grid, shapely as sh
    from shapely.ops import transform

    out = {}
    for v in old("uintas"):
        k = v["key"]
        prior = old("uintas-results").get(k)
        if not prior or "endpoints" in prior:
            continue
        p = sh.geometry.shape(v["geometry"])
        bounds = transform(grid.inv, p.buffer(65)).bounds
        a = out[k] = dict(bounds=bounds, **m.stamp())
        try:
            d = requests.get(
                "https://tnmaccess.nationalmap.gov/api/v1/products",
                params=dict(
                    datasets="Digital Elevation Model (DEM) 1 meter",
                    bbox=",".join(map(str, bounds)),
                    max=100,
                    outputFormat="JSON",
                ),
            ).json()
            assert d["total"] == len(d["items"])
            a["items"] = [
                dict(url=x["downloadURL"], valid=x.get("validCellCount"))
                for x in d["items"]
            ]
        except Exception as e:
            a["error"] = type(e).__name__
        a["http"] = m.load("disk")["requests"][-1]["status"]
        print(k, a.get("error"), len(a.get("items", [])), flush=True)
        m.save("catalog", out)


if __name__ == "__main__":
    first()
    with meter.metered():
        catalog()
