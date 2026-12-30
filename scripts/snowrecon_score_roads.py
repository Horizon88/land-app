"""Measure access to published plot areas without moving historical vehicle routes.

Run from the root with the Hokkaido and Tohoku OSM extracts. Only distances,
road classes and public map references are exported. Context plots retain
the context screen's track eligibility. Route-only plots keep its road filter.
"""
import hashlib
import json
import math
import subprocess
import sys
from pathlib import Path

import numpy as np
import shapely as sh
from shapely.geometry import LineString

from snowrecon_context import ROADS, road_geom, road_ok
from snowrecon_routes import plots, road_record

DOCS = Path("docs")


def regional(lots, path):
    """Find the nearest road and track separately, in bounded batches."""
    import osmium

    ids = list(lots)
    # Same local metric projection and search extent as road_points.
    tree = sh.STRtree([lots[k].envelope.buffer(.2) for k in ids])
    best = {k: {} for k in ids}

    def measure(batch):
        if not batch:
            return
        lines, kinds, ways = map(np.asarray, zip(*batch))
        road_idx, lot_idx = tree.query(lines)
        for j in np.unique(lot_idx):
            pid = ids[j]
            lot = lots[pid]
            c = lot.centroid
            scale = [111320 * math.cos(math.radians(c.y)), 110540]

            def local(xy):
                return (xy - [c.x, c.y]) * scale

            ix = road_idx[lot_idx == j]
            distances = sh.distance(sh.transform(lot, local), sh.transform(lines[ix], local))
            for track in (False, True):
                matches = np.flatnonzero((kinds[ix] == "track") == track)
                if not len(matches):
                    continue
                n = matches[distances[matches].argmin()]
                d = float(distances[n])
                if d < best[pid].get(track, (12000,))[0]:
                    best[pid][track] = (d, str(kinds[ix[n]]), int(ways[ix[n]]))
        batch.clear()

    batch = []
    stream = (osmium.FileProcessor(path).with_locations()
              .with_filter(osmium.filter.EntityFilter(osmium.osm.WAY))
              .with_filter(osmium.filter.TagFilter(*[("highway", k) for k in ROADS | {"track"}])))
    for way in stream:
        if road_ok(way.tags) and len(way.nodes) >= 2:
            batch.append((LineString([(n.lon, n.lat) for n in way.nodes]), way.tags["highway"], way.id))
            if len(batch) >= 4096:
                measure(batch)
    measure(batch)
    return best


def access(lot, context, route, network):
    # Full-resolution OSM supersedes the simplified context drawing.
    choices = [v for track, v in network.items() if not track or context]
    if choices:
        distance, kind, way = min(choices, key=lambda x: (x[0], x[1] == "track"))
        return dict(m=round(distance), kind=kind, basis="osm_line", way=way)

    line = road_geom(context)
    kind = context.get("osm_road_class")
    candidates = []
    if line is not None and kind:
        record = road_record(lot, context.get("road_pt"), kind, "context", line)
        candidates.append(dict(m=record["distance_m"], kind=kind, basis="context_line"))
    if route.get("point") and (line is None or route.get("basis") != "context"):
        record = road_record(lot, route["point"], route["road_class"], route["basis"])
        candidates.append(dict(m=record["distance_m"], kind=route["road_class"], basis="point"))
    if not candidates and context.get("osm_road_m") is not None:
        return dict(m=context["osm_road_m"], kind=kind, basis="legacy")
    return min(candidates, key=lambda x: (x["m"], x["kind"] == "track"), default=None)


def build(paths):
    ctx = Path("data/snowrecon_context.json")
    context = json.loads(ctx.read_bytes() if ctx.exists() else
                         subprocess.check_output(["git", "show", f"HEAD:{ctx}"]))
    routes = json.loads((DOCS / "snowrecon_routes.json").read_bytes())
    lots = {k: g for k, g in plots().items() if k in routes or k in context}
    network, inputs = {}, {}
    for path in paths:
        with path.open("rb") as f:
            digest = hashlib.sha256()
            for block in iter(lambda: f.read(1024 * 1024), b""):
                digest.update(block)
        inputs[path.name] = digest.hexdigest()
        for pid, values in regional(lots, path).items():
            best = network.setdefault(pid, {})
            for track, hit in values.items():
                if track not in best or hit < best[track]:
                    best[track] = hit
    result = {}
    for pid, lot in lots.items():
        road = access(lot, context.get(pid, {}), routes.get(pid, {}).get("road") or {}, network[pid])
        if road:
            result[pid] = road
    return dict(inputs=inputs, roads=result)


if __name__ == "__main__":
    if len(sys.argv) < 2:
        raise SystemExit("Supply complete regional OSM extracts")
    data = build([Path(x) for x in sys.argv[1:]])
    (DOCS / "snowrecon_score_roads.json").write_text(json.dumps(data, sort_keys=True, indent=2) + "\n")
