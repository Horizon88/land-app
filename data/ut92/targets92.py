from lots92 import *


def run():
    trees = sh.STRtree(edges.pad()[0])
    rows = {}
    geo = geos()
    for k, g in geo.items():
        q = transform(project(32612, 5070), g)
        rows[k] = q.distance(trees.geometries[trees.nearest(q)])
    labels = [
        "Powder Mountain",
        "Snowbasin",
        "Park City Mountain",
        "Deer Valley",
        "Brian Head",
        "Beaver Mountain",
        "Cherry Peak",
    ]
    reference = defaultdict(list)
    for line in next(
        (Path.home() / ".cache/snowrecon/openskimap").glob("78b31b*.geojson")
    ).open("rb"):
        if not line.startswith(b'{"geometry"'):
            continue
        v = json.loads(line.rstrip(b",\r\n"))
        if v["properties"].get("status") != "operating":
            continue
        for label in labels:
            if label.lower() not in str(v["properties"].get("name")).lower():
                continue
            g = sh.make_valid(sh.force_2d(sh.geometry.shape(v["geometry"])))
            if sh.box(-114, 37, -109, 43).intersects(g):
                reference[label].append(transform(project(4326, 32612), g))
    assert set(reference) == set(labels)
    write(
        W / "targets",
        dict(
            edge_m=rows,
            references={n: len(gs) for n, gs in reference.items()},
            gaps={
                k: {n: min(g.distance(p) for p in gs) for n, gs in reference.items()}
                for k, g in geo.items()
            },
        ),
    )


if __name__ == "__main__":
    run()
