"""Offline rule 10 review for HON-SW-3946e2f5.

Use the belt sweep's Chubu, Uonuma and building caches and the order module's
pinned ski areas. Store runs.geojson, lifts.geojson, layers1.txt and GSI tiles
([z16-]layer-x-y.ext, default zoom 14) under honshu-belt-sweep/sugawa-history.
The imagery interpretation is manual and applies only to the pinned mosaics.
"""

import json
import math

import shapely as sh
from shapely.geometry import shape

import snowrecon_inputs as inputs
import snowrecon_honshu_order as order

OUT = "docs/snowrecon_sugawa_resort_history.json"
PINS = "scripts/snowrecon_sugawa_resort_history_sources.json"
ORIGINAL = {222855, 222858, 222859, 222867}
NEIGHBOURS = {206404, 222846, 222848, 222856, 223712}
AXIOM = "3c8ed6f366d609eb587d525045e34c1edae86a36"
WARNING = "beside former 越後アクシオム; land history unknown"
EXCLUSION = "not a lead: resort or club land"
UNMAPPED = "former_resort_footprint_unmapped"
# NW and SE tile corners of the 3 by 2 z14 GSI mosaic.
WINDOW = sh.box(138.97705078125, 37.26530995561874, 139.04296875, 37.30027528134431)
SOURCES = {
    "reviewed": "2026-12-31",
    "geofabrik": {
        "url": "https://download.geofabrik.de/asia/japan/chubu-261226.osm.pbf",
        "timestamp": "2026-12-26T21:21:21Z",
        "credit": "© OpenStreetMap contributors, ODbL via Geofabrik",
        "scope": "Aerialway, piste and winter_sports ways including lifecycle tags; "
        "belt building and residential layers from the same extract.",
    },
    "parcels": {
        "edition": "2026",
        "archive": "15225-1106-2026.zip",
        "source": "法務省 登記所備付地図データ 魚沼市",
    },
    "openskimap": {
        "ski_areas": order.URL,
        "ski_areas_cached": "2026-12-30",
        "runs": order.URL.replace("ski_areas", "runs"),
        "runs_modified": "2026-12-31T05:50:07Z",
        "lifts": order.URL.replace("ski_areas", "lifts"),
        "lifts_modified": "2026-12-31T05:50:03Z",
        "scope": "OpenSkiMap, including OSM and Skimap.org. Spatial search plus Axiom ID globally.",
    },
    "gsi": {
        "catalogue": "https://maps.gsi.go.jp/layers_txt/layers1.txt",
        "tiles": "https://maps.gsi.go.jp/xyz/{layer}/{z}/{x}/{y}.{ext}",
        "credit": "国土地理院 地理院地図 年代別の写真",
        "dates": "Layer periods and fiscal years, not individual shutter dates.",
        "z14": "x 14517–14519, y 6360–6361",
        "z16": "x 58072–58075, y 25441–25443 (2013 and 2021)",
        "gazo1": "1974–1978: open slopes east of the valley; mosaic seams.",
        "gazo2": "1979–1983: HTTP 404 for all six z14 tiles.",
        "gazo3": "1984–1986: HTTP 404 for all six z14 tiles.",
        "gazo4": "1987–1990: HTTP 404 for all six z14 tiles.",
        "airphoto": "2004 onward: a clearing at the point, with visible mosaic seams.",
        "nendophoto2013": "2013: open ground at the point and a switchback track uphill to the east.",
        "nendophoto2014": "2014: partial valley coverage misses the point.",
        "nendophoto2019": "2019: partial mountain coverage misses the point.",
        "nendophoto2021": "2021: clearing and switchbacks still visible, more vegetation; partial coverage.",
    },
}
DISTANCES = "Minimum whole-lot distance in EPSG:32654; point is not a boundary."
FINDING = (
    "Possible run scars cannot be separated reliably from other clearings and tracks. "
    "No mapped connection to Axiom or defensible perimeter. Check for lift remnants on site "
    "and ask 魚沼市 for former resort plans and land records. Registry review pending."
)


def require(condition):
    if not condition:
        raise ValueError("Sugawa resort history requires review")


def verdict(lot, footprint):
    if footprint is None:
        return "unmapped"
    return "inside" if lot.intersection(footprint).area > 0 else "outside"


def screen(data, ids):
    """Use excluded as the first ascending sort key, before any terrain rank."""
    lots = {row["index"]: row for row in data["lots"]}
    rows = [lots[i] for i in ids]
    require(rows and all(r["verdict"] in ("inside", "outside", "unmapped") for r in rows))
    for r in rows:
        if r["verdict"] == "inside":
            reason = f"Lot {r['index']} overlaps the former Axiom footprint."
        elif r["operating_area_m"] == 0:
            reason = f"Lot {r['index']} intersects a mapped operating ski area."
        else:
            continue
        return dict(excluded=True, verdict=EXCLUSION, reason=reason, warning=None)
    unknown = any(r["verdict"] == "unmapped" for r in rows)
    return dict(
        excluded=False,
        verdict=UNMAPPED if unknown else "outside",
        reason=FINDING if unknown else "Outside mapped footprint; registry review pending.",
        warning=WARNING if unknown else None,
    )


def check_ways(path):
    import osmium

    prefixes = ("", "abandoned:", "disused:", "demolished:", "removed:", "razed:", "was:")
    keys = {p + k for p in prefixes for k in (
        "aerialway", "piste:type", "piste:difficulty", "piste:grooming", "landuse"
    )}
    stream = (
        osmium.FileProcessor(path).with_locations()
        .with_filter(osmium.filter.EntityFilter(osmium.osm.WAY))
        .with_filter(osmium.filter.KeyFilter(*sorted(keys)))
    )
    factory = osmium.geom.WKBFactory()
    for w in stream:
        if not any(t.k in keys and (not t.k.endswith("landuse") or t.v == "winter_sports")
                   for t in w.tags):
            continue
        g = sh.from_wkb(factory.create_linestring(w))
        if w.is_closed() and len(g.coords) >= 4:
            g = sh.make_valid(sh.Polygon(g))
        if g.intersects(WINDOW):
            raise ValueError(f"Review OSM way {w.id} before relying on the unmapped verdict")


def check_features(path):
    # The two pinned world extracts put one feature per line, with separate commas.
    count = 0
    with path.open("rb") as f:
        require(next(f).strip() == b'{"type": "FeatureCollection", "features":[')
        for line in f:
            if line.strip() == b"]}":
                return count
            if line.strip() == b",":
                continue
            require(AXIOM.encode() not in line)
            require(not shape(json.loads(line)["geometry"]).intersects(WINDOW))
            count += 1
    raise ValueError("Truncated OpenSkiMap extract")


def build():
    import snowrecon_honshu_belt_sweep as belt

    folder = belt.W / "sugawa-history"
    paths = {p.name: p for p in (
        belt.W / "chubu.pbf", belt.W / "15225-1106-2026.zip", belt.W / "buildings.json",
        belt.P / "15225.lots", order.CACHE,
    )}
    pins = json.loads((inputs.ROOT / PINS).read_bytes())
    for key, digest in pins.items():
        require(belt.s.sha(paths.get(key, folder / key)) == digest)
    check_ways(paths["chubu.pbf"])
    counts = {k: check_features(folder / (k + ".geojson")) for k in ("runs", "lifts")}
    features = order.extract(order.CACHE, True)
    axiom, = [f for f in features if f["properties"]["id"] == AXIOM]
    point = shape(axiom["geometry"])
    require(axiom["properties"]["status"] == "abandoned" and point.geom_type == "Point")
    require(WINDOW.contains(point))
    belt.setup()
    town = belt.Town("15225")
    neighbours = set().union(*(town.adj(i) for i in ORIGINAL)) - ORIGINAL
    require(neighbours == NEIGHBOURS)
    areas, props = order.area_index(features)
    near = areas.query(sh.box(*sh.total_bounds(town.gs)).buffer(1))
    metres = belt.s.core.to_metres
    operating = sh.STRtree(metres(areas.geometries[near], 32654))
    lots = []
    footprint = None
    for i in sorted(ORIGINAL | neighbours):
        lot = town.gs[i]
        require(WINDOW.covers(lot))
        m = metres(lot, 32654)
        j = operating.nearest(m)
        lots.append(dict(
            index=i, original=i in ORIGINAL, verdict=verdict(lot, footprint),
            point_distance_m=m.distance(metres(point, 32654)),
            operating_area_m=m.distance(operating.geometries[j]),
            operating_area_id=props[near[j]]["id"],
            resort_or_club_ownership="unknown", **belt.a.built(lot),
        ))
    return dict(
        site="HON-SW-3946e2f5", sources=SOURCES, lots=lots,
        point=axiom["geometry"], openskimap_id=AXIOM, status="abandoned",
        footprint=footprint, finding=FINDING, search_bounds=list(WINDOW.bounds),
        distances=DISTANCES,
        scanned=counts, osm_way_hits=0, openskimap_run_or_lift_hits=0,
    )


def check(data):
    require(set(data) - {"_inputs"} == {
        "site", "sources", "lots", "point", "openskimap_id", "status", "footprint",
        "finding", "search_bounds", "distances", "scanned", "osm_way_hits",
        "openskimap_run_or_lift_hits",
    })
    require(data["site"] == "HON-SW-3946e2f5" and data["status"] == "abandoned")
    require(data["point"] == {
        "type": "Point", "coordinates": [139.00004906014408, 37.28999257632917]
    })
    require(data["search_bounds"] == list(WINDOW.bounds))
    require(data["osm_way_hits"] == data["openskimap_run_or_lift_hits"] == 0)
    require(data["distances"] == DISTANCES)
    require(data["sources"] == SOURCES and data["finding"] == FINDING)
    require(data["footprint"] is None and data["openskimap_id"] == AXIOM)
    require(data["scanned"] == {"runs": 234278, "lifts": 33533})
    require([r["index"] for r in data["lots"]] == sorted(ORIGINAL | NEIGHBOURS))
    for row in data["lots"]:
        require(row["operating_area_id"] == "dad423758a960bf437b02a307a0695c74903cdbb")
        require(row["buildings"] == row["residential_m2"] == 0 and row["subdivision"] == "unknown")
        require(set(row) == {
            "index", "original", "verdict", "point_distance_m", "operating_area_m",
            "operating_area_id", "resort_or_club_ownership", "assessed_value",
            "buildings", "residential_m2", "subdivision",
        })
        require(row["original"] is (row["index"] in ORIGINAL))
        require(row["verdict"] == "unmapped")
        require(row["assessed_value"] == row["resort_or_club_ownership"] == "unknown")
        require(0 < row["point_distance_m"] < math.inf and 0 <= row["operating_area_m"] < math.inf)


if __name__ == "__main__":
    result = build()
    check(result)
    (inputs.ROOT / OUT).write_text(
        json.dumps(inputs.stamped(OUT, result), ensure_ascii=False, sort_keys=True,
                   indent=2, allow_nan=False) + "\n"
    )
