"""Publish unranked Plot Swipe outlines from the retained survey polygons."""

import json
from pyproj import Transformer
from shapely.geometry import mapping, shape
from shapely.ops import transform
from snowrecon_dossiers import OUT, US, install


def links(name):
    slug = "us-" + name
    project = Transformer.from_crs(5070, 4326, always_xy=True).transform
    if name == "front117":
        base = US / "front117"
        sites = [
            (f"rank-{rank}", f"Idaho rank {rank}", str(rank), f"stop-{stop}")
            for rank, stop in [(6, 14), (16, 16)]
        ]
    else:
        assert name == "mt-o19-native"
        base = US / "report-ready/o19"
        sites = [
            ("primary", "MT-O19 primary", "block/basin", "block/stop-2"),
            ("triple", "Preferred triple", "block/basin", "stop-3"),
        ]
    rows = []
    for key, title, folder, stop in sites:
        lots = json.loads((base / (stop + ".json")).read_text())["lots"]
        polygons = json.loads((base / folder / "retained.json").read_text())
        rows.append(
            dict(
                id=key,
                label=title + " · " + " + ".join(lots),
                geometry=dict(
                    type="GeometryCollection",
                    geometries=[
                        mapping(transform(project, shape(polygons[k]))) for k in lots
                    ],
                ),
            )
        )
    (OUT / (slug + ".json")).write_text(json.dumps(rows, separators=(",", ":")) + "\n")
    return " · ".join(
        ["[Back to map viewer](../../index.html#snowrecon)"]
        + [
            f"[{title} · Open on map](../../index.html?plot=D-{slug}-{key}#snowrecon-dossier-{slug})"
            for key, title, *_ in sites
        ]
    )
