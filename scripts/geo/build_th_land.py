"""Build the offline Thai pin check from Natural Earth's public-domain 1:10m land.

Run with the local path to ne_10m_land.geojson from
https://naturalearthdata.com/downloads/10m-physical-vectors/10m-land/
(or the natural-earth-vector GeoJSON mirror). Only the builder needs Shapely.
"""
import json
import sys
from pathlib import Path

from shapely.geometry import box, shape
from shapely.ops import unary_union


def build(source):
    clip = box(97, 5, 106, 15)
    features = json.loads(Path(source).read_text())["features"]
    parts = [shape(f["geometry"]).intersection(clip) for f in features]
    # Allow ~650 m for generalized coastline and beach pins. Fill inland holes.
    land = unary_union(parts).buffer(.006).simplify(.0005)
    rings = [[[round(x, 5), round(y, 5)] for x, y in poly.exterior.coords]
             for poly in land.geoms]
    Path(__file__).with_name("th_land.json").write_text(
        "[\n" + ",\n".join(json.dumps(r, separators=(",", ":")) for r in rings) + "\n]\n")


if __name__ == "__main__":
    build(sys.argv[1])
