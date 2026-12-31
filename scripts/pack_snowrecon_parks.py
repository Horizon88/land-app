"""Pack MLIT KSJ A10-10 (2010), edited for display only.

https://nlftp.mlit.go.jp/ksj/gml/data/A10/A10-10/A10-10_GML.zip
Run with the downloaded ZIP as the sole argument from the repo root.
"""
import gzip
import hashlib
import json
from pathlib import Path
import sys

import fiona
import shapely as sh


def pack(path):
    sources = json.loads(Path("data/snowrecon_landuse.json").read_bytes())["sources"]
    if hashlib.sha256(path.read_bytes()).hexdigest() != sources["parks.zip"]["sha256"]:
        raise ValueError("Unexpected MLIT archive")
    features = []
    with fiona.open("zip://" + str(path.resolve())) as parks:
        for park in parks:
            kind = park.properties["A10_003"]
            if kind not in ("1", "2"):  # National and quasi-national only.
                continue
            geometry = sh.geometry.shape(park.geometry).buffer(0).simplify(.00008)
            if geometry.is_empty:
                continue
            features.append(dict(type="Feature", properties=dict(kind=kind), bbox=geometry.bounds,
                                 geometry=json.loads(sh.to_geojson(sh.set_precision(geometry, .000001)))))
    data = json.dumps(dict(type="FeatureCollection", features=features), separators=(",", ":"))
    Path("docs/parcel_context/parks-jp.geojson.gz").write_bytes(gzip.compress(data.encode(), mtime=0))


if __name__ == "__main__":
    pack(Path(sys.argv[1]))
