"""Rerun the Montana operating-land, title, sale, travel and approach checks."""

from snowrecon_reach109 import (
    D,
    W,
    stage,
    read,
    save,
    sh,
    shapes,
    patch,
    r,
    options,
    f,
    base,
)
import snowrecon_close104 as close
import snowrecon_mt96_access as approach
import sys


def screen():
    folder = stage("mt96")
    save(
        folder / "ring",
        dict(
            records={
                k: dict(geometry=v) for k, v in read(D / "upper-polygons.json").items()
            }
        ),
    )
    with patch.multiple(close, D=D, W=W, stage=stage):
        close.screen()
    assert set(read(D / "land.json")) == set(shapes())


def refresh():
    polys = shapes()
    with patch.multiple(approach, D=D, stage=stage, lots=shapes, ids=sorted(polys)):
        approach.land()
        approach.road()
    geo = read(D / "upper-polygons.json")
    folder = stage("travel")
    q = {i: sh.geometry.shape(v) for i, v in geo.items()}
    sales = r.sale(q)
    for row in sales:
        row["within250_m"] = {i: len(v) for i, v in row["within250_m"].items()}
    save(D / "listings.json", sales)
    save(
        folder / "shapes",
        {
            k: sh.geometry.mapping(sh.union_all([q[i] for i in x["lots"]]))
            for k, x in options.items()
        },
    )
    base.field.travel()
    trips = read(folder / "travel")
    assert all(trips[k] == x["travel_km"] for k, x in options.items())
    save(D / "travel.json", trips)


def southern():
    from snowrecon_reach109 import transform, edge

    q = sh.Point(read(D / "short.json")["cat"]["polyline"][0])
    folder = stage("south")
    # Winter graph normally searches the parcel perimeter. Use the actual base.
    from types import SimpleNamespace

    build = approach.w.build_graph

    def at_point(rows, point, matched):
        return build(rows, SimpleNamespace(boundary=point), matched)

    with patch.object(approach.w, "build_graph", at_point), patch.multiple(
        approach,
        D=folder,
        stage=lambda _: folder,
        parcels=lambda: transform(edge.xy, q),
    ):
        approach.road()
    save(D / "south.json", read(folder / "roads.json"))


if __name__ == "__main__":
    for a in sys.argv[1:]:
        globals()[a]()
