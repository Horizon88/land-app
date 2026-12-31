"""Join the frozen public evidence to native results, without cadastral references."""

from snowrecon_r149_a4 import *
import zipfile


def build():
    belt.guard()
    d = read(T / "audit")
    a4 = read(T / "a4")
    d["a4"] = a4
    pins = source.pins()
    assert "330円" in (source.D / "fees").read_text()
    for name in ("A09", "A29"):
        with zipfile.ZipFile(source.D / (name + ".zip")) as z:
            assert not any("01409" in n for n in z.namelist())
    for k, path in [("A09", "A09.zip"), ("A29", "A29.zip")]:
        pins[path]["finding"] = "not available for 01409"
    evidence = {f.name[7:]: read(f) for f in sorted(T.glob("source-*"))}
    if not evidence:
        evidence = read(inp.R149)["sources"]
    for i in range(1, 7):
        f = T / f"body-aka{i}"
        if f.exists():
            assert "データセットは見つかりませんでした" in f.read_text()
            evidence[f"aka{i}"]["finding"] = "No matching dataset"
    assert all(
        x["status"] == 403
        for k, x in evidence.items()
        if k in ("council", "municipal", "town", "townroads", "village")
    )
    g = sh.union_all(
        [sh.geometry.shape(d["parcels"][k]["geometry"]) for k in d["lots"]]
    )
    assert r.gid(g) == d["id"]
    p = project(g)
    resorts = {n: project(h) for n, h in old.resorts()}
    d["skiPoints"] = [
        list(geo(nearest_points(p, resorts[n])[1]).coords[0])
        for m, n, _ in d["resort"]["areas"]
    ]
    a = sh.union_all(
        [v for x in d["choices"].values() for v in paths(x).values()]
    ).buffer(500)
    d["hazardShapes"] = {
        k: sh.geometry.mapping(geo(v.intersection(a)))
        for k, v in layers(region()).items()
        if k in ("A30a5", "A3325")
    }
    d.update(
        sources=evidence,
        pins=pins,
        gate="fail",
        status="road review",
        confirmedDistance=d["choices"]["c"]["distance"],
        documentedForest=None,
        prior={"小樽": "wait", "伊達": "hold"},
        registry="pending",
        method="Direct distance to confirmed public road. Mapped approaches are survey transects. No access rights established.",
        archive=archive("01409")[1]["sha256"],
    )
    dump(inp.R149, inp.stamped(inp.R149, d))


if __name__ == "__main__":
    init()
    build()
