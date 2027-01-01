from geometry81 import *


def operating():
    g = sh.from_wkb(read(W / "Cache.geo")[ROOT])
    shapes = {}
    for line in next(
        (Path.home() / ".cache/snowrecon/openskimap").glob("78b31b*.geojson")
    ).open("rb"):
        if not line.startswith(b'{"geometry"'):
            continue
        v = json.loads(line.rstrip(b",\n\r"))
        a = v["properties"]
        if a.get("status") != "operating":
            continue
        p = sh.make_valid(sh.force_2d(sh.geometry.shape(v["geometry"])))
        if not p.intersects(sh.box(-114, 39, -109, 44)):
            continue
        q = transform(project(4326, 32612), p)
        if q.distance(g) <= 100000:
            shapes[a["id"]] = (a.get("name"), p)
    return shapes


if __name__ == "__main__":
    a = operating()
    for k, (name, p) in a.items():
        print(name, p.geom_type, tuple(round(x, 3) for x in p.bounds))
    write(W / "areas", {k: p.wkb_hex for k, (name, p) in a.items()})
