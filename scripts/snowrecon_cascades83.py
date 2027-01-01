"""Merge the two archived 10 m queues before selecting the next 40 per state."""

import gzip
import json
from collections import Counter

import snowrecon_windows76 as v
from affine import Affine
from snowrecon_id83 import D, W
from snowrecon_windows76 import cal, gate, read, save, sh, transform

v.W = W / "cascades"


def rank():
    v.W.mkdir(exist_ok=True)
    skip = {r["id"] for d in (v.a.DOC, v.DOC) for r in read(d / "cards.json")["rows"]}
    pool = []
    for d in (v.a.OUT, v.OUT):
        with gzip.open(d / "paths.jsonl.gz") as f:
            for l in f:
                r = json.loads(l)
                if r.get("prior") or r["id"] in skip or r["state"] != "cascades":
                    continue
                pool.append(r)
    counts = Counter()
    top = []
    areas = v.a.counties()
    for r in sorted(pool, key=lambda x: (-x["rank_m"], -x["upper_m"], x["id"])):
        x, y = map(int, r["id"].split(".")[0].split("_"))
        t = Affine(10, 0, x * 12000 - 3000, 0, -10, (y + 1) * 12000 + 3000)
        line = sh.LineString(
            gate.rt.coords(t, cal.np.asarray(r.pop("line")), (1800, 1800))
        ).simplify(0)
        code = next(k for k, g in areas.items() if g.covers(sh.Point(line.coords[-1])))
        if counts[code[:2]] >= 40:
            continue
        counts[code[:2]] += 1
        r.update(county=code, ordinal=len(top) + 1)
        top.append(
            {
                "type": "Feature",
                "properties": r,
                "geometry": sh.geometry.mapping(transform(cal.edge.ll, line)),
            }
        )
        if len(top) == 80:
            break
    assert len({x["properties"]["id"] for x in top}) == 80
    save(v.W / "top", top)
    print(counts)


def rings():
    w = v.W / "land"
    v.nw.W = w
    ids = [
        r["properties"]["id"]
        for r in read(v.W / "top")
        if read(w / r["properties"]["id"])["land"] == "parcel review"
    ]
    assert len(ids) == 2
    v.ring(ids[0], ids[1:])


def publish():
    from snowrecon_id83 import m, patch, travel

    w = v.W / "land"
    rows = read(v.W / "top")
    features = {r["properties"]["id"]: sh.geometry.shape(r["geometry"]) for r in rows}
    with patch.object(m, "W", W):
        distances = m.operating(features)
    result = []
    for r in rows:
        p = r["properties"]
        k = p["id"]
        d = read(w / k)
        result.append(dict(**p, **d, operating=distances[k]))
    save(D / "corridors.json", result)
    uid = next(x["id"] for x in result if x["land"] == "parcel review")
    ring = read(w / ("ring-" + uid))
    raw = {k: sh.geometry.shape(g) for k, g in read(w / ("shape-" + uid)).items()}
    fee, _ = v.c.fees("OR")
    # Retain the large public intersections too, including tiny residual slivers.
    parts = {}
    for line in ring["corridors"]:
        for k, g in read(w / ("geo-" + line)).items():
            p = transform(v.c.project, sh.geometry.shape(g))
            parts[k] = {
                "area_m2": p.area,
                "outside_pad_m2": p.difference(v.c.local(fee, p)).area,
            }
    with patch.object(m, "W", W):
        gaps = m.operating(raw)
    trips = travel(raw)
    for k, d in ring["lots"].items():
        d.update(map=gaps[k], getting_there_km=trips[k])
    ring.pop("layouts")
    save(D / "klamath.json", dict(ring, intersections=parts))


if __name__ == "__main__":
    rank()
    v.land()
    rings()
    publish()
