"""Inspect mapped centreline proximity only. No classification or access inference."""

from snowrecon_b71_r26_scope import *
import mapbox_vector_tile, math, pyproj
from shapely.geometry import shape, Point
from shapely.ops import transform


def freeze():
    rows = json.loads((D / "public").read_bytes())
    assert len(rows) <= 15 and all("status" in x or "error" in x for x in rows)
    for r in rows:
        if "sha256" in r:
            assert digest(D / r["key"]) == r["sha256"]
    layer = mapbox_vector_tile.decode(
        (D / "vector").read_bytes(), default_options={"y_coord_down": True}
    )["RdCL"]
    unit = math.pi * 6378137
    utm = pyproj.Transformer.from_crs(3857, 32654, always_xy=True)
    ll = pyproj.Transformer.from_crs(4326, 32654, always_xy=True)

    def project(x, y):
        return utm.transform(
            unit * ((14524 + x / layer["extent"]) / 8192 - 1),
            unit * (1 - (6358 + y / layer["extent"]) / 8192),
        )

    lines = [transform(project, shape(t["geometry"])) for t in layer["features"]]
    out = {}
    for h, x in doc(25)["newSites"].items():
        near = [
            min(Point(ll.transform(*p)).distance(g) for g in lines)
            for p in (x["road"]["base"], x["gate"]["line"][0])
        ]
        out[h] = dict(
            gapM=x["gate"]["connectors"][0],
            nearestRdCLInTileM=near,
            track="unknown",
            year="unknown",
            photos=["mixed", "ort"],
            reason="Canopy and shadow obscure the gap. No continuous track discernible. No tracing.",
        )
    z = dict(
        verdict="魚沼 pair: survey pass, pre-report items open (frozen 2027-01-02); re-check only on new evidence",
        gaps=out,
        maintenance="unknown",
        rights="unknown",
        affiliation="unknown",
        development="unknown",
        peak="not required (not reported)",
        history={
            "22": [
                x
                for x in doc(22)["sources"]
                if x["key"] in ["council", "ledger", "archiveU", "department", "wayU", "works"]
            ],
            "23": "offline only",
            "24": doc(24)["sources"]
            + list(doc(24)["roadTile"].values())
            + list(doc(24)["worldCover"].values()),
            "25": doc(25)["sources"],
            "26": rows,
        },
    )
    print(out)
    (D / "freeze").write_text(json.dumps(z, ensure_ascii=False))


if __name__ == "__main__":
    freeze()
