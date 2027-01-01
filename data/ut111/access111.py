"""Linear referencing from the saved stop to the TIGER point in EPSG:32612."""

from source111 import *
import pyogrio, math
from shapely.ops import substring


def public(line):
    path = (
        "/vsizip/"
        + str(Path(".west/close66/UT.zip").resolve())
        + "/PADUS4_0_StateUT.gdb"
    )
    box = transform(s.project(32612, 5070), line).buffer(25).bounds
    _, _, geom, attrs = pyogrio.raw.read(
        path, layer="PADUS4_0Fee_State_UT", columns=["Mang_Name"], bbox=box
    )
    return sh.union_all(
        [
            transform(s.project(5070, 32612), sh.make_valid(sh.from_wkb(g)))
            for g, t in zip(geom, attrs[0])
            if t == "USFS"
        ]
    )


from rules111 import reach, classify


def walk(k):
    c, ids = k.split("|")[1:]
    ids = ids.split("+")
    t = targets(k)
    stop = read("data/ut110/stops.json")[k]["supported"]
    line = sh.LineString(stop["connector"])
    q = edges.query(
        c,
        where="1=1",
        outFields="PARCEL_ID,OWN_TYPE",
        geometryType="esriGeometryEnvelope",
        geometry=",".join(map(str, line.buffer(3).bounds)),
        inSR=32612,
        outSR=32612,
        geometryPrecision=4,
        returnGeometry="true",
    )
    assert not q.get("exceededTransferLimit")
    lots = []
    for f in q["features"]:
        a = f["attributes"]
        g = sh.make_valid(s.geometry(f["geometry"]))
        if g.intersection(line).length > 0:
            lots.append((a["PARCEL_ID"], a["OWN_TYPE"], g))
    forest = public(line)
    cuts = {0.0, line.length}
    for g in [x[2] for x in lots] + [forest]:
        if g.is_empty:
            continue
        for xy in sh.get_coordinates(g.boundary.intersection(line)):
            cuts.add(line.project(sh.Point(xy)))
    out = []
    lookups = {}
    for l, h in zip(sorted(cuts), sorted(cuts)[1:]):
        point = line.interpolate((l + h) / 2)
        inside = [(i, o) for i, o, g in lots if g.covers(point)]
        r = dict(
            start_m=l,
            end_m=h,
            length_m=h - l,
            status="unknown",
            source="SGID",
            lot="unmapped" if not inside else "overlap",
        )
        if len(inside) == 1:
            i, o = inside[0]
            r.update(lot=i or "no parcel key", land=o or "unknown")
            if i and o == "Private":
                if i not in lookups:
                    lookups[i] = identity(c, i)
                r.update(
                    status=classify(t, lookups[i]), source="SGID + " + c + " assessment"
                )
                if r["status"] == "same_block":
                    r["block"] = "B1"
        if forest.covers(point) and not any(o == "Private" for _, o in inside):
            r.update(status="public", source="PAD-US 4.0 USFS fee")
        out.append(r)
    assert math.isclose(sum(x["length_m"] for x in out), stop["road_m"], abs_tol=1e-7)
    return dict(
        parts=out,
        road_m=stop["road_m"],
        outside_m=stop["outside_m"],
        same_block_reach=reach(out, ids),
        legal="unknown",
        winter="unknown",
    )


if __name__ == "__main__":
    with patch.object(edges.requests, "request", guard102):
        for k in (SUMMIT, CACHE):
            v = walk(k)
            print(
                k,
                [(p["status"], p["length_m"], p.get("land")) for p in v["parts"]],
                flush=True,
            )
            write(D / (k.split("|")[1] + ".json"), v)
