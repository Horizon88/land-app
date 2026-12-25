"""Build the December 23 western decks from the scan and trusted v2 model directories.

Run with Python 3.11+, Shapely 2.1 and the model's dependencies. The second
argument is executable model code, including its original relative data layout.
Usage: snowrecon_west.py SCAN MODEL [GEOMETRY_CACHE] [--metrics-only]. The trusted scan scripts
supply public service URLs. Only polygon rings are cached from GIS responses.
Run after snowrecon_polygons.py to retain the verified legacy map bundle.
"""
import json
import os
import re
import runpy
import shutil
import sys
from collections import defaultdict
from contextlib import ExitStack
from pathlib import Path
from tempfile import TemporaryDirectory

import shapely as sh
from shapely.geometry import mapping, shape

if __package__:
    from .snowrecon_inputs import stamped
    from . import snowrecon_polygons as polygons
    from .check_snowrecon_privacy import check_inventory, check_public
else:
    from snowrecon_inputs import stamped
    import snowrecon_polygons as polygons
    from check_snowrecon_privacy import check_inventory, check_public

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
    if limit is None:
        return passed
    required = set()
    for area in {f["properties"]["window"] for f in passed}:
        required.update([f["properties"]["rank"] for f in passed
                         if f["properties"]["window"] == area][:3])
    for f in passed:
        if len(required) < limit:
            required.add(f["properties"]["rank"])
    return [f for f in passed if f["properties"]["rank"] in required]


def capacity_fields(cap):
    # Only the V2 model supplies a conversion to days. Do not infer it from acres.
    fields = {"capacity": cap.get("ac_per_day")}
    if "days_without_refill" in cap:
        fields["capacity_days"] = cap["days_without_refill"]
    return fields


def station_capacity(x, score, storms, weather):
    station = x.get("station")
    if not station:
        return {}
    if station not in weather:
        try:
            weather[station] = storms.measure(station)
        except (FileNotFoundError, KeyError):
            weather[station] = None
    z = weather[station]
    if not z or not z.get("observed_pairs") or z["mean_days"] != x["storm_days"]:
        return {}
    return score.capacity(x["terrain"], z)


def metrics(t, score, storm, track, cap):
    return dict(score=score, low=t.get("base_m"), high=t.get("top_m"),
                drop=t.get("route_drop_m"), intermediate=t.get("intermediate_pct"),
                return_m=t.get("intermediate_vertical_m"), lift=t.get("tbar_study"),
                storm=storm, **capacity_fields(cap), track=track)


def matched(model, listings, score, storms):
    result, weather = {}, {}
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
                                      x["storm_days"], x["track"], station_capacity(x, score, storms, weather))
    return result


def small_lots(sources, area, pid, poly, cache):
    # The three large-lot caches omit parcels below 40 acres. Request no
    # attribute fields and retain only coordinates within each search window.
    if area == "wallowa-mtns-north":
        return []
    key, where = {
        "McCall": ("valley", "County='Valley' AND (ASR_ACRES<40 OR ASR_ACRES IS NULL)"),
        "Ruby Mountains": ("elko", "County='Elko' AND (Acres<40 OR Acres IS NULL)"),
        "Baker / Elkhorns": ("baker", "(ACRES<40 OR ACRES IS NULL) AND (MapAcres<40 OR MapAcres IS NULL)"),
    }[AREAS[area]]
    x, y, east, north = poly.bounds
    bbox = (x-.018, y-.012, east+.018, north+.012)
    envelope = ",".join(str(round(v, 6)) for v in bbox)
    path = cache / f"{pid}-{envelope}.json" if cache else None
    if path and path.exists():
        rings = read(path)
    else:
        import requests

        params = dict(where=where, geometry=envelope, geometryType="esriGeometryEnvelope",
                      inSR=4326, outSR=4326, spatialRel="esriSpatialRelIntersects",
                      returnGeometry="true", f="json")
        response = requests.get(sources[key]["url"] + "/query", params=params, timeout=45)
        response.raise_for_status()
        data = response.json()
        if data.get("exceededTransferLimit") or "features" not in data:
            raise ValueError(f"incomplete parcel query for {pid}")
        rings = [ring for ft in data["features"] if ft.get("geometry")
                 for ring in ft["geometry"]["rings"]]
        if path:
            path.write_text(json.dumps(rings))
    return [sh.LineString(ring) for ring in rings]


def neighbors(scan, area, plots, sources, cache, stage):
    from pyproj import Transformer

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
        nearby = list(edges[tree.query(window)])
        extra = small_lots(sources, area, pid, poly, cache)
        if extra:
            nearby.extend(sh.transform(extra, forward, interleaved=False))
        lines = sh.union_all(sh.intersection(nearby, window))
        lines = sh.transform(lines.simplify(0.6), inverse, interleaved=False)
        parts = [g for g in sh.get_parts(lines) if g.geom_type == "LineString"]
        if not parts:
            raise ValueError(f"missing linework for {pid}")
        ft = polygons.feature(mapping(sh.MultiLineString(parts)), {"forest": False})
        path = stage / "snowrecon_neighbors" / (pid + ".geojson")
        path.write_text(json.dumps(dict(type="FeatureCollection", features=[ft]), separators=(",", ":")))


def legacy_plots(path, plots):
    # Notes and pins are keyed by public ID alone. Never let a rank change
    # retire a published ID or assign it to a different parcel.
    targets = {ft["properties"]["id"]: shape(ft["geometry"]) for ft in plots}
    legacy = []
    for ft in read(path)["features"]:
        pid = ft["properties"]["id"]
        if ft["properties"]["deck"] in ("orid", "ruby"):
            if pid not in targets or not targets[pid].equals(shape(ft["geometry"])):
                raise ValueError(f"western plot identity changed for {pid}")
        elif pid in targets:
            raise ValueError(f"duplicate plot ID {pid}")
        else:
            legacy.append(ft)
    return legacy


def publish(stage, rows):
    folder = stage / "snowrecon_neighbors"
    expected = {row["snowrecon_id"] + ".geojson" for row in rows}
    if {f.name for f in folder.iterdir() if f.is_file()} != expected:
        raise ValueError("incomplete staged western neighbors")
    dest = DOCS / folder.name
    dest.mkdir(exist_ok=True)
    stale = [f for f in dest.iterdir() if re.fullmatch(r"(ORID|RUBY)-[0-9]+[.]geojson", f.name)
             and f.name not in expected]
    outputs = [dest / name for name in sorted(expected)]
    outputs.extend([DOCS / "snowrecon_plots.geojson", DOCS / "snowrecon_v2.json"])
    backup = stage / "backup"
    backup.mkdir()
    # Undo successful replacements and prunes in reverse order on any error.
    with ExitStack() as rollback:
        for target in outputs:
            prior = backup / target.name if target.exists() else None
            if prior:
                shutil.copy2(target, prior)
            (stage / target.relative_to(DOCS)).replace(target)
            if prior:
                rollback.callback(prior.replace, target)
            else:
                rollback.callback(target.unlink)
        for target in stale:
            prior = backup / target.name
            target.replace(prior)
            rollback.callback(prior.replace, target)
        rollback.pop_all()


def federal_term(score, pid, evidence):
    if not evidence or evidence["track"] != "private-base+usfs-sup":
        return 0
    # December V2 implements adjacency in land(), not as a scalar in cfg.
    # The screened edge is a recreation proxy for the western estimates only.
    key = {"USFS": "fs_rec_edge_m", "BLM": "blm_rec_edge_m"}[evidence["agency"]]
    overlay = {key: evidence["fee_m"]}
    for field in ("roadless_m", "wilderness_m"):
        distance = evidence[field]
        if distance is not None and distance <= 50:
            # Presence alone suppresses the bonus. No overlap area is inferred.
            return 0
    return score.land(pid, overlay, False)[1]


def public_fields(evidence):
    if not evidence:
        return dict(track=None, public_land=None)
    return dict(track=evidence["track"], public_land={
        k: v for k, v in evidence.items() if k != "track"})


def public_records():
    source = DOCS.parent / "data/snowrecon_publicland.json"
    if not source.exists():
        return {}
    data = read(source)
    check_public(data)
    return data["plots"]


def build(scan, model, cache=None, *, metrics_only=False):
    path = DOCS / "snowrecon_plots.geojson"
    if not path.exists() or not (DOCS / "snowrecon_parcels.geojson").exists():
        raise SystemExit("Build the verified legacy bundle with snowrecon_polygons.py first")
    if cache:
        cache.mkdir(parents=True, exist_ok=True)
    records = public_records()
    sources = None if metrics_only else runpy.run_path(str(scan / "scripts/common.py"))["SOURCES"]
    metrics_path = DOCS / "snowrecon_v2.json"
    rows, plots, areas = [], [], defaultdict(list)
    sys.path.insert(0, str(model))
    os.chdir(model)
    import terrain, storms, score

    storms.C = model / "cache"
    matches = matched(model, polygons.listings(), score, storms)
    terrain.C = scan / "cache/dem"
    weather = {}
    with TemporaryDirectory() as tmp:
        storms.C = Path(tmp)
        for name, prefix, limit in [("eastern_oregon_idaho", "ORID", 40),
                                    ("ruby_mountains_nv", "RUBY", None)]:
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
                # Apply the model's terrain gates, including the regional
                # floor where one is defined (Idaho, but not Oregon or Nevada).
                floor = score.cfg["floor_m"].get(p["state"])
                eligible = (t.get("coverage", 0) >= 0.9
                            and (floor is None or t["base_m"] >= floor)
                            and t.get("route_drop_m", 0) >= score.cfg["drop_m"]
                            and t.get("connected_ac", 0) >= score.cfg["connected_ac"])
                evidence = records.get(pid)
                estimate = None
                cap = score.capacity(t, z)
                if eligible:
                    pts = score.points(t, p["road_dist_m"], cap,
                                       federal_term(score, pid, evidence), core, z["mean_days"])
                    estimate = round(max(0, sum(pts.values())), 2)
                values = metrics(t, estimate, z["mean_days"], None, cap)
                values.update(public_fields(evidence))
                row = dict(snowrecon_id=pid, deck=prefix.lower(), deck_rank=p["rank"],
                           lat=p["lat"], lon=p["lon"], m2=round(p["area_ha"] * 10000),
                           area=AREAS[p["window"]], scan=p["score_100"],
                           scan_drop=p["run_drop_m"], scan_return=p["pct_15_25"],
                           scan_lift=p["tbar_candidate"], refill=p["snotel_median_refill_interval_days"],
                           **values)
                rounded = shape(polygons.clean_geom(mapping(poly)))
                if rounded.is_valid:
                    poly = rounded
                polygons.validate_scan(pid, poly, row)
                rows.append(row)
                areas[p["window"]].append((pid, poly))
                plots.append(dict(type="Feature", properties=dict(id=pid, label=pid, deck=row["deck"]),
                                  geometry=mapping(poly)))
    check_inventory(rows)
    old = legacy_plots(path, plots)
    bundle = dict(rows=rows, matches=matches)
    if records:
        bundle = stamped("docs/snowrecon_v2.json", bundle, DOCS.parent)
    if metrics_only:
        previous = read(metrics_path)

        def without_capacity(row):
            return {k: v for k, v in row.items() if k not in ("capacity", "capacity_days")}
        if ([without_capacity(r) for r in previous["rows"]] != [without_capacity(r) for r in rows]
                or {k: without_capacity(v) for k, v in previous["matches"].items()} !=
                   {k: without_capacity(v) for k, v in matches.items()}):
            raise ValueError("capacity refresh would change existing metrics")
        bundle["matches"] = {pid: matches[pid] for pid in previous["matches"]}
        with TemporaryDirectory(dir=DOCS) as tmp:
            target = Path(tmp) / metrics_path.name
            target.write_text(json.dumps(bundle, indent=2, allow_nan=False) + "\n")
            target.replace(metrics_path)
        return
    # Finish all model, geometry and network work before replacing any file.
    with TemporaryDirectory(dir=DOCS) as tmp:
        stage = Path(tmp)
        folder = stage / "snowrecon_neighbors"
        folder.mkdir()
        for area, group in areas.items():
            neighbors(scan, area, group, sources, cache, stage)
        (stage / path.name).write_text(json.dumps(dict(type="FeatureCollection", features=old + plots),
                                                 separators=(",", ":"), allow_nan=False))
        metrics_path = stage / "snowrecon_v2.json"
        metrics_path.write_text(json.dumps(bundle, indent=2, allow_nan=False) + "\n")
        publish(stage, rows)


if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("scan", type=Path)
    parser.add_argument("model", type=Path)
    parser.add_argument("cache", type=Path, nargs="?")
    parser.add_argument("--metrics-only", action="store_true")
    args = parser.parse_args()
    build(args.scan.resolve(), args.model.resolve(), args.cache and args.cache.resolve(),
          metrics_only=args.metrics_only)
