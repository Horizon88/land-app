"""Private SGID parcels along the PAD-US Forest Service edge, independent of any floor mask."""

from blocks120 import *
from corners117 import s, exclusions, fl
import pyogrio, json, re
from collections import defaultdict, Counter
from functools import lru_cache
from snowrecon_utah import WINDOWS
from terrain119 import estimate
from forest117 import coarse
from shapely.ops import transform

COUNTIES = ["Summit", "Duchesne", "Uintah", "Daggett"]


@lru_cache(None)
def forest():
    path = (
        "/vsizip/"
        + str(Path(".west/close66/UT.zip").resolve())
        + "/PADUS4_0_StateUT.gdb"
    )
    _, _, shapes, _ = pyogrio.raw.read(
        path,
        layer="PADUS4_0Fee_State_UT",
        columns=["Mang_Name"],
        where="Mang_Name = 'USFS'",
    )
    return transform(
        s.project(5070, 32612), sh.union_all(sh.make_valid(sh.from_wkb(shapes)))
    )


def area(c):
    p = grid.counties()[c]
    if c == "Summit":
        p = p.intersection(
            sh.union_all(
                [
                    transform(grid.xy, sh.box(*bounds))
                    for label, (county, bounds) in WINDOWS.items()
                    if county == c and label.startswith("Uinta")
                ]
            )
        )
    return p


def lines(c):
    return forest().boundary.intersection(area(c)).simplify(3)


def collect(c):
    group = defaultdict(list)
    seen = set()
    pieces = []
    for batch in edges.batches(lines(c), 1900):
        line = sh.MultiLineString(batch)
        part = dict(extent=line.bounds)
        pieces.append(part)
        try:
            d = edges.query(
                c,
                where="OWN_TYPE = 'Private'",
                geometry=json.dumps(
                    dict(paths=batch, spatialReference=dict(wkid=32612)),
                    separators=(",", ":"),
                ),
                geometryType="esriGeometryPolyline",
                distance=10,
                units="esriSRUnit_Meter",
                spatialRel="esriSpatialRelIntersects",
                inSR=32612,
                outSR=32612,
                geometryPrecision=4,
                returnIdsOnly="true",
            )
            ids = set(d["objectIds"] or [])
            part["features"] = len(ids)
            seen.update(ids)
        except Exception as e:
            part["error"] = type(e).__name__
        m.save(c + "-extents", pieces)
        print(c, len(pieces), len(group), part.get("error"), flush=True)
    for j in range(0, len(seen), 300):
        ids = sorted(seen)[j : j + 300]
        d = edges.query(
            c,
            objectIds=",".join(map(str, ids)),
            outFields="PARCEL_ID,OWN_TYPE",
            outSR=32612,
            geometryPrecision=4,
            returnGeometry="true",
        )
        assert len(d["features"]) == len(ids)
        for idx, f in enumerate(d["features"]):
            a = f["attributes"]
            assert a["OWN_TYPE"] == "Private"
            i = a["PARCEL_ID"]
            if (
                not i
                or not re.fullmatch("[a-zA-Z0-9./ -]+", i)
                or not any(x.isdigit() for x in i)
            ):
                i = "unkeyed:" + str(j + idx)
            if f.get("geometry"):
                group[i].append(sh.make_valid(s.geometry(f["geometry"])))
            else:
                pieces.append(dict(error="missing geometry", lot=i))
    m.save(c + "-extents", pieces)
    print(c, len(group), flush=True)
    m.validate(m.W, m.shared)
    grid.dump(m.W / (c + ".gz"), {k: sh.union_all(v).wkb_hex for k, v in group.items()})


def load(c):
    return {k: sh.from_wkb(v) for k, v in grid.load(m.W / (c + ".gz")).items()}


if __name__ == "__main__":
    import sys

    for c in COUNTIES:
        print(c, lines(c).length, len(list(edges.batches(lines(c), 1900))), flush=True)
        if "fetch" in sys.argv:
            with live():
                collect(c)
