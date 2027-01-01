"""Replay free Uonuma checks with the pinned Chubu PBF and OpenSkiMap file.

Pass the two local files in that order. The dated notices are transcribed
observations, not live service claims. Their URLs and snapshot hashes are
in the output. No registry or network access.
"""

import hashlib
import json
import sys
from pathlib import Path

import osmium
import shapely as sh
from shapely.geometry import shape
from shapely.ops import transform
from pyproj import Transformer, Geod

project = Transformer.from_crs(4326, 32654, always_xy=True).transform
geod = Geod(ellps="WGS84")


def local(g):
    return transform(project, sh.force_2d(shape(g)))


def digest(p):
    h = hashlib.sha256()
    with p.open("rb") as f:
        for b in iter(lambda: f.read(1048576), b""):
            h.update(b)
    return h.hexdigest()


def ski_check(row, ski):
    # Keep point records separate from the question of legal boundaries.
    areas = []
    for f in json.loads(ski.read_bytes())["features"]:
        if f.get("geometry") and shape(f["geometry"]).distance(shape(row["geometry"])) < 0.5:
            p = f["properties"]
            areas.append((local(f["geometry"]), p.get("status"), p.get("name")))
    former = []
    for f in json.loads(Path("docs/snowrecon_b71_r6.json").read_bytes())["cards"]:
        former.append((local(sh.Point(f["point"])), f["name"]))
        for item in [f] + f["lifts"] + f["runs"]:
            if item.get("geometry"):
                former.append((local(item["geometry"]), f["name"]))
    result = {}
    for t in row["land"]["lots"].values():
        if not t["member"]:
            continue
        lot = local(t["geometry"])
        assert not any(lot.intersects(g) for g, _, _ in areas)
        result[t["number"]] = {
            "operating": min((lot.distance(g), n, g.geom_type) for g, s, n in areas if s == "operating"),
            "inactive": min(
                (lot.distance(g), n, g.geom_type) for g, s, n in areas if s in ("abandoned", "disused")
            ),
            "formerSurvey": min((lot.distance(g), n, g.geom_type) for g, n in former),
        }
    return result


def road_check(row, pbf):
    pt = sh.Point(row["road"]["point"])
    candidates = []
    window = shape(row["geometry"]).envelope.buffer(0.1).bounds
    west, south, east, north = window
    for w in (
        osmium.FileProcessor(pbf)
        .with_locations()
        .with_filter(osmium.filter.EntityFilter(osmium.osm.WAY))
        .with_filter(
            osmium.filter.KeyFilter(
                "highway",
                "aerialway",
                "piste:type",
                "abandoned:piste:type",
                "disused:piste:type",
                "landuse",
                "leisure",
            )
        )
    ):
        if len(w.nodes) < 2 or not (west < w.nodes[0].lon < east and south < w.nodes[0].lat < north):
            continue
        g = sh.LineString([(q.lon, q.lat) for q in w.nodes])
        if w.tags.get("highway") and g.distance(pt) < 0.001:
            candidates.append(
                (local(pt).distance(local(g)), w.id, w.tags.get("ref"), w.tags.get("winter_service"))
            )
        if (
            w.tags.get("landuse") in ("winter_sports", "residential")
            or w.tags.get("leisure") == "ski_resort"
            or any("piste:" in t.k or "aerialway" in t.k for t in w.tags)
        ):
            if w.is_closed() and len(w.nodes) > 3:
                g = sh.make_valid(sh.Polygon(g))
            assert local(g).distance(local(row["geometry"])) > 500, w.id
    best = min(candidates)
    assert best[2] == "70;345" and best[0] < 10
    return best


def main(pbf, ski):
    row = json.loads(Path("docs/snowrecon_b71_r10.json").read_bytes())["rows"][0]
    census = json.loads(Path("docs/snowrecon_b71_r10_census.json").read_bytes())
    assert digest(pbf) == census["osm"]["chubu"]["sha256"]
    assert digest(ski) == "78b31b493ef19e989b8abe636200c9fbbb5afc99c92db530e4ac6ea3fd28c7f9"
    # Niigata Chūetsu restriction map, Route 70, 1 January 2027.
    restrictions = [
        [
            532,
            "須川～向松川",
            139.02573432426755,
            37.31492073485055,
            1100,
            "18 Dec 2026 to late April 2027",
        ],
        [533, "細野", 139.03831622731832, 37.33644480959058, 900, "24 Nov 2026 to early May 2027"],
    ]
    for r in restrictions:
        r.append(geod.inv(*row["road"]["point"], r[2], r[3])[2])
    out = dict(
        id=row["id"],
        roadPoint=row["road"]["point"],
        ski=ski_check(row, ski),
        road=road_check(row, pbf),
        closures=restrictions,
        sources=SOURCES,
    )
    Path("docs/snowrecon_b71_r10_free.json").write_text(
        json.dumps(out, ensure_ascii=False, indent=2) + "\n"
    )


SOURCES = [
    [
        "Suhara partial opening · 30 Dec 2026",
        "https://www.suhara-ski.com/2026/12/9283.html",
        "cdb5b802dc4cf3108f5bb26545fe11a0a67d7fa6e0be8dc74ce162a00d63fe72",
    ],
    [
        "Suhara 2026–27 trail map",
        "https://www.suhara-ski.com/gelande.html",
        "22773b8b97e9de04642b5991df6e98a775e855ae8af15812a6d0d7d6ca2c317a",
    ],
    [
        "Niigata prefectural restrictions · Chūetsu, pins 532 and 533",
        "https://www.niigata-kotukisei.jp/regulation?area=2",
        "e69b22b0bbd36bff64372d7c0560439e47287ee3d37b77110c77985cc97dd4d3",
    ],
    [
        "Uonuma regional road notices",
        "https://www.pref.niigata.lg.jp/site/uonuma-seibi/dourojouhou.html",
        "9856967b0781a48681aadea5b0f36d36449d2e802af2d1a12614a14357aca01e",
    ],
    [
        "Uonuma municipal plowing standards",
        "https://www.city.uonuma.lg.jp/page/108364.html",
        "90a89e35ee51f2c49a14ff3439bafbfb6a741d55792c17053741929838991e7b",
    ],
    [
        "Niigata winter plan · FY2025",
        "https://www.pref.niigata.lg.jp/uploaded/attachment/470157.pdf",
        "25c3618becc4056b264311e2959b6cfb2cccce05d616730a706dbb47e4e66dac",
    ],
]

if __name__ == "__main__":
    main(*map(Path, sys.argv[1:]))
