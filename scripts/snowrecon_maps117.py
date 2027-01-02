"""Stable report-local map IDs for the two Montana and two Idaho layouts."""

import json
from pyproj import Transformer
from shapely.geometry import mapping, shape
from shapely.ops import transform


# Source paths are relative to snowrecon_us. Never join short local lot codes
# across the separate surveys.
SITES = {
    "front117": {
        "front117/stop-14": ("rank-6", "Idaho rank 6", "front117/6"),
        "front117/stop-16": ("rank-16", "Idaho rank 16", "front117/16"),
    },
    "mt-o19-native": {
        "report-ready/o19/block/stop-2": (
            "primary",
            "MT-O19 primary",
            "report-ready/o19/block/basin",
        ),
        "report-ready/o19/stop-3": (
            "triple",
            "Preferred triple",
            "report-ready/o19/block/basin",
        ),
    },
}


def record(base, name, source):
    key, _, folder = SITES[name][source]
    # Public deck labels use reviewed geography and codes only. Keep the
    # descriptive link text and stable viewer IDs independent of this label.
    title = {
        "rank-6": "Idaho #6",
        "rank-16": "Idaho #16",
        "primary": "MT-O19",
        "triple": "MT-O19",
    }[key]
    lots = json.loads((base / (source + ".json")).read_text())["lots"]
    polygons = json.loads((base / folder / "retained.json").read_text())
    project = Transformer.from_crs(5070, 4326, always_xy=True).transform
    return key, dict(
        id=title + " · " + " + ".join(lots),
        outlines={k: mapping(transform(project, shape(polygons[k]))) for k in lots},
    )


def links(name):
    slug = "us-" + name
    return " · ".join(
        ["[Back to map viewer](../../index.html#snowrecon)"]
        + [
            f"[{title} · Open on map](../../index.html?plot=D-{slug}-{key}#snowrecon-dossier-{slug})"
            for key, title, _ in SITES[name].values()
        ]
    )
