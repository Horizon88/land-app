"""Build the December 23 western decks from the scan and trusted v2 model directories.

Run with Python 3.11+, Shapely 2.1 and the model's dependencies. The second
argument is executable model code, including its original relative data layout.
"""
import json
import os
import re
import sys
from collections import defaultdict
from pathlib import Path
from tempfile import TemporaryDirectory

import shapely as sh
from pyproj import Transformer
from shapely.geometry import mapping, shape

import snowrecon_polygons as polygons

DOCS = Path(polygons.DOCS)
AREAS = {
    "baker-elkhorns-south-wallowas": "Baker / Elkhorns",
    "wallowa-mtns-north": "Wallowas",
    "mccall-valley-county": "McCall",
    "ruby-east-humboldt": "Ruby Mountains",
}


def read(path):
    return json.loads(path.read_bytes())


def select(scan, name, limit):
    candidates = read(scan / (name + "_candidates.geojson"))["features"]
    passed = sorted((f for f in candidates if f["properties"]["status"] == "pass"),
                    key=lambda f: f["properties"]["rank"])
    required = set()
    for area in {f["properties"]["window"] for f in passed}:
        required.update([f["properties"]["rank"] for f in passed
                         if f["properties"]["window"] == area][:3])
    for f in passed:
        if len(required) < limit:
            required.add(f["properties"]["rank"])
    return [f for f in passed if f["properties"]["rank"] in required]


def metrics(t, score, storm, track):
    return dict(score=score, low=t.get("base_m"), high=t.get("top_m"),
                drop=t.get("route_drop_m"), intermediate=t.get("intermediate_pct"),
                return_m=t.get("intermediate_vertical_m"), lift=t.get("tbar_study"),
                storm=storm, track=track)


def matched(model, listings):
    result = {}
    for country, suffix in [("USA", "us"), ("Japan", "hokkaido")]:
        by_point = defaultdict(list)
        for x in read(model / f"rerank_{suffix}.json")["candidates"]:
            by_point[x["lat"], x["lon"]].append(x)
        for pid, row in listings.items():
            if row.get("deck") in ("orid", "ruby") or row["cf"] != country:
                continue
            hits = by_point[row["lat"], row["lon"]]
            exact = [x for x in hits if x.get("shortlist_id") == pid]
            hits = exact or [x for x in hits if not x.get("shortlist_id")]
            if len(hits) == 1 and hits[0]["terrain"].get("base_m") is not None:
                x = hits[0]
                result[pid] = metrics(x["terrain"], x["score"] if x["rank"] else None,
                                      x["storm_days"], x["track"])
    return result


def neighbors(scan, area, plots):
    # Clip boundaries, not polygons, to avoid drawing the buffer edge.
    zone = 32611
    forward = Transformer.from_crs(4326, zone, always_xy=True).transform
    inverse = Transformer.from_crs(zone, 4326, always_xy=True).transform
    lots = read(scan / "cache/parcels" / (area + ".json"))
    edges = sh.transform([shape(x["geometry"]).boundary for x in lots],
                         forward, interleaved=False)
    tree = sh.STRtree(edges)
    for pid, poly in plots:
        window = sh.transform(poly, forward, interleaved=False).buffer(1300)
        lines = sh.union_all(sh.intersection(edges[tree.query(window)], window))
        lines = sh.transform(lines.simplify(0.6), inverse, interleaved=False)
        parts = [g for g in sh.get_parts(lines) if g.geom_type == "LineString"]
        if not parts:
            raise ValueError(f"missing linework for {pid}")
        ft = polygons.feature(mapping(sh.MultiLineString(parts)), {"forest": False})
        path = DOCS / "snowrecon_neighbors" / (pid + ".geojson")
        path.write_text(json.dumps(dict(type="FeatureCollection", features=[ft]), separators=(",", ":")))


def build(scan, model):
    listings = polygons.listings()
    matches = matched(model, listings)
    rows, plots, areas = [], [], defaultdict(list)
    sys.path.insert(0, str(model))
    os.chdir(model)
    import terrain, storms, score

    terrain.C = scan / "cache/dem"
    weather = {}
    with TemporaryDirectory() as tmp:
        storms.C = Path(tmp)
        for name, prefix, limit in [("eastern_oregon_idaho", "ORID", 40),
                                    ("ruby_mountains_nv", "RUBY", 18)]:
            for ft in select(scan, name, limit):
                p = ft["properties"]
                pid = f'{prefix}-{p["rank"]:03}'
                poly = shape(ft["geometry"])
                key = re.sub(r"[^A-Za-z0-9_-]", "_", p["parcel_id"])[:120]
                t = terrain.measure("west", {}, poly, key)
                st = re.search(r"\((\d+:[A-Z]{2}:SNTL)\)", p["snotel_station"])[1]
                if st not in weather:
                    data = read(scan / "cache/snotel" / (st.replace(":", "_") + ".json"))
                    data[0]["data"] = [d for d in data[0]["data"]
                                        if d["stationElement"]["elementCode"] == "SNWD"]
                    (storms.C / st).write_text(json.dumps(data))
                    weather[st] = storms.measure(st)
                z = weather[st]
                # Apply v2 points to scan passes. No unverified federal bonus.
                # The scan's north-to-east pod area proxies for north core.
                core = p["pod_ha"] * p["pod_n_to_e_share"]
                pts = score.points(t, p["road_dist_m"], score.capacity(t, z), 0, core, z["mean_days"])
                values = metrics(t, round(max(0, sum(pts.values())), 2), z["mean_days"], p["track_tag"])
                row = dict(snowrecon_id=pid, deck=prefix.lower(), deck_rank=p["rank"],
                           lat=p["lat"], lon=p["lon"], m2=round(p["area_ha"] * 10000),
                           area=AREAS[p["window"]], scan=p["score_100"],
                           scan_drop=p["run_drop_m"], scan_return=p["pct_15_25"],
                           scan_lift=p["tbar_candidate"], refill=p["snotel_median_refill_interval_days"],
                           **values)
                polygons.validate_scan(pid, poly, row)
                rows.append(row)
                areas[p["window"]].append((pid, poly))
                plots.append(dict(type="Feature", properties=dict(id=pid, label=pid, deck=row["deck"]),
                                  geometry=mapping(poly)))
    for area, group in areas.items():
        neighbors(scan, area, group)
    path = DOCS / "snowrecon_plots.geojson"
    old = [f for f in read(path)["features"] if f["properties"]["deck"] not in ("orid", "ruby")]
    path.write_text(json.dumps(dict(type="FeatureCollection", features=old + plots), separators=(",", ":")))
    (DOCS / "snowrecon_v2.json").write_text(json.dumps(dict(rows=rows, matches=matches),
                                                       indent=2, allow_nan=False) + "\n")


if __name__ == "__main__":
    build(*(Path(arg).resolve() for arg in sys.argv[1:]))
