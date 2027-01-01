"""Match the proven gate to public route numbers on the pinned Tohoku network."""

from snowrecon_b71_r17_roads import *
import osmium


def match():
    osm = CACHE / "hok-b71-r10/tohoku.osm.pbf"
    assert hashfile(osm) == census()["osm"]["tohoku"]["sha256"]
    order = read(R / "order")
    h = order["ranked"][0]
    gate = read(W / ("risk" + h) / "routed")[0]["route"]["gate"]
    pt = v.local(sh.Point(gate["target"]))
    local = pickle.loads((T / ("local" + A)).read_bytes())
    ways = {i for i, t, line in local if t.get("highway") and v.local(line).distance(pt) < 65}
    ways.update(x["way"] for x in gate["segments"])
    out = {}
    for w in (
        osmium.FileProcessor(osm)
        .with_filter(osmium.filter.EntityFilter(osmium.osm.WAY))
        .with_filter(osmium.filter.IdFilter(ways))
    ):
        out[w.id] = {
            k: w.tags[k]
            for k in (
                "ref",
                "highway",
                "access",
                "winter_service",
                "snowplowing",
                "seasonal",
                "motor_vehicle",
            )
            if k in w.tags
        }
    for i, t, line in local:
        if i in out:
            out[i]["gap"] = v.local(line).distance(pt)
    write(R / "ways", out)
    print(out)


if __name__ == "__main__":
    match()
