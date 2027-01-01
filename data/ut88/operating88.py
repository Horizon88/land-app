"""Flag operating map overlaps, never infer clearance from absence."""

from measure88 import *


def operating():
    configure()
    geo = screen85.allgeo()
    root = Path.home() / ".cache/snowrecon"
    files = {
        "areas": next((root / "openskimap").glob("78b31b*.geojson")),
        **{k: root / "honshu-retry" / (k + ".geojson") for k in ("runs", "lifts")},
    }
    out = {k: {} for k in geo}
    bounds = sh.box(-114, 37, -109, 43)
    tree = sh.STRtree(list(geo.values()))
    keys = list(geo)
    for kind, file in files.items():
        matches = defaultdict(list)
        for line in file.open("rb"):
            if not line.startswith(b'{"geometry"'):
                continue
            a = json.loads(line.rstrip(b",\n\r"))
            if a["properties"].get("status") != "operating":
                continue
            g = sh.force_2d(sh.geometry.shape(a["geometry"]))
            if not g.intersects(bounds):
                continue
            p = transform(project(4326, 32612), sh.make_valid(g))
            for j in tree.query(p, predicate="intersects"):
                matches[keys[j]].append(p.intersection(geo[keys[j]]))
        for k in keys:
            q = sh.union_all(matches[k])
            out[k][kind] = dict(
                count=len(matches[k]), area_m2=q.area, length_m=q.length
            )
            if matches[k]:
                print(k, kind, out[k][kind], flush=True)
    write(W / "operating", out)


def crosscheck():
    evidence = read(W / "operating")
    keys = {k for k in evidence if k.startswith("UT|Cache|")}
    keys.update(i for k in pending() for i in base["options"][k]["parts"])
    refs = [
        k
        for k in sorted(keys)
        if k in evidence
        and evidence[k]["runs"]["length_m"] > 0
        and evidence[k]["areas"]["area_m2"] > 0
    ]
    ids = [k.split("|")[-1] for k in sorted(keys)]
    hits = county(
        where="tax_id IN ("
        + ",".join(map(repr, ids + [i.replace("-", "") for i in ids]))
        + ")",
        returnGeometry="false",
    )
    pairs = {
        i: identity(f["properties"])
        for i in ids
        for f in hits
        if f["properties"]["tax_id"].replace("-", "") == i.replace("-", "")
    }
    assert len(pairs) == len(ids)
    out = {}
    for k in sorted(keys):
        p = pairs[k.split("|")[-1]]
        out[k] = [j for j in refs if j != k and all(p) and p == pairs[j.split("|")[-1]]]
    write(W / "cross", out)
    print({k: v for k, v in out.items() if v})


if __name__ == "__main__":
    operating()
    with patch.object(edges.requests, "request", guarded):
        crosscheck()
