from pathlib import Path
import json, hashlib, sys
from unittest.mock import patch
import snowrecon_pilot120 as p
from snowrecon_pilot120 import read, save, sh
import snowrecon_mtmeasure111 as mt
import snowrecon_exposure as ex
import numpy as np
from shapely.ops import transform
from pyproj import Transformer

D = Path(__file__).resolve().parent
E = Path("docs/snowrecon_us/ends123")
W = Path("/tmp/usaA-park126")
p.W = W
p.D = D
rows = read(E / "layouts.json")
r = rows[0]
lot = r["parcels"][0]
geo = sh.geometry.shape(r["outline"])
job = p.native.n.row("park", geo)
epsg, g, inv = mt.rt.project(job)
xy = Transformer.from_crs(4326, epsg, always_xy=True).transform
ll = Transformer.from_crs(epsg, 4326, always_xy=True).transform
paths = {
    k: transform(xy, sh.LineString(v["polyline"]))
    for k, v in r["native"]["route"]["paths"].items()
}
line = paths["descent"]


def window(label, record, urls):
    if not W.exists():
        p.stage("start")
    p.setup()
    n = p.native
    save(W / "jobs", {label: n.n.row(label, sh.geometry.shape(record["outline"]))})
    save(W / (label + ".json"), urls)
    with patch.object(n, "chunk", p.chunk), patch.object(
        n.requests, "head", n.size
    ), patch.object(n.n.audit, "fetch_range", p.chunk):
        n.b.window(label)
    return read(W / (label + ".info"))


def acquire():
    src = read(E / "native.json")["grid0"]
    info = window("park", r, src["products"])
    print(info, src["info"]["sha256"])
    assert info["sha256"] == src["info"]["sha256"]


if __name__ == "__main__":
    globals()[sys.argv[1]]()
