"""Build the offline Thai land mask from the 2019 Thai district boundaries.

Adapted from Royal Thai Survey Department and OCHA ROAP via geoBoundaries
gbOpen THA ADM2 (THA-ADM2-78962969), CC BY 3.0 IGO.
https://creativecommons.org/licenses/by/3.0/igo/
https://www.geoboundaries.org/data/snapshots/1c423398df24ddf6e730b116567d2181c9782778d0459c3f3b76ca2f9f12b6bc/gbOpen/THA/ADM2/geoBoundaries-THA-ADM2.geojson

Pass the downloaded GeoJSON path as the only argument. Only the builder needs
Fiona and Shapely. Dissolving the districts preserves small coastal islands
missing from both Natural Earth land layers.
"""
import json
import sys
from pathlib import Path

import fiona
from shapely.geometry import box, shape
from shapely.ops import unary_union


def build(source):
    clip = box(97, 5, 106, 15)
    with fiona.open(source) as districts:
        parts = [(f.properties["shapeName"].casefold().replace("-", " "),
                  shape(f.geometry).simplify(.00025).buffer(0).intersection(clip))
                 for f in districts.filter(bbox=clip.bounds)]
    # Allow ~650 m for shoreline uncertainty, closing gaps between districts.
    land = unary_union([g for _, g in parts]).buffer(.006).simplify(.0005)
    mainland = max(land.geoms, key=lambda poly: poly.area)
    polygons = []
    for poly in land.geoms:
        # Islands may legitimately be far from a mainland district centre.
        names = [] if poly == mainland else sorted({name for name, g in parts if poly.intersects(g)})
        ring = [[round(x, 5), round(y, 5)] for x, y in poly.exterior.coords]
        polygons.append(json.dumps({"districts": names, "ring": ring}, separators=(",", ":")))
    Path(__file__).with_name("th_land.json").write_text(
        "[\n" + ",\n".join(polygons) + "\n]\n")


if __name__ == "__main__":
    build(sys.argv[1])
