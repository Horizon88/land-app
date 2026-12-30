"""Reduce pinned map extracts to non-personal Plot Swipe evidence. No network."""

import hashlib
import json
from pathlib import Path
import subprocess
import numpy as np
import shapely as sh
from shapely.geometry import shape
import snowrecon_honshu_order as order
import snowrecon_story_terrain as dem
from snowrecon_access import centers, GEOD
from snowrecon_inputs import ROOT


def digest(raw):
    return hashlib.sha256(raw).hexdigest()


def inventory():
    return subprocess.check_output(
        [
            "node",
            "-e",
            """require('./scripts/snowrecon_access_inventory.cjs').inventory(false,true).then(r=>process.stdout.write(JSON.stringify(r)))""",
        ],
        cwd=ROOT,
    )


def lookup(features, former):
    geoms = []
    records = []
    areas = {}
    for f in features:
        p = f["properties"]
        if not f["geometry"] or not (
            p.get("status") in ("disused", "abandoned") if former else order.operating(p)
        ):
            continue
        g = sh.make_valid(shape(f["geometry"]))
        if g.is_empty:
            continue
        if former and g.geom_type in ("Polygon", "MultiPolygon"):
            geoms.append(g)
            records.append(p)
        pt = g.representative_point()
        areas[p["id"]] = dict(name=p.get("name"), status=p["status"], point=[pt.x, pt.y])
    index = (sh.STRtree(geoms), records) if former else order.area_index(features)
    ids = list(areas)
    coords = np.radians([v["point"] for v in areas.values()])

    def xyz(x, y):
        return np.array([np.cos(x) * np.cos(y), np.sin(x) * np.cos(y), np.sin(y)])

    sphere = xyz(*coords.T)

    def nearest(origin, marker, footprint, used):
        inside = order.containing(index, marker, footprint)
        if inside:
            key = inside["openskimap_id"]
            result = dict(id=key, inside=inside["contains"])
        else:
            # WGS84 radii of curvature differ by < 2%. Keep every possible winner.
            d = ((sphere - xyz(*np.radians(origin))[:, None]) ** 2).sum(axis=0)
            km, key = min(
                (GEOD.inv(*origin, *areas[ids[i]]["point"])[2] / 1000, ids[i])
                for i in np.flatnonzero(d <= d.min() * 1.1)
            )
            result = dict(id=key, km=round(km, 2))
        used[key] = areas[key]
        return result

    return nearest


def refresh():
    raw = inventory()
    rows = json.loads(raw)
    points = centers([(t, [r[:4] for r in deck]) for t, deck in rows])
    features = order.extract(order.CACHE, True)
    active, former = [lookup(features, f) for f in (False, True)]
    lifts = (dem.CACHE / "lifts").read_bytes()
    manifest = json.loads((ROOT / "scripts/snowrecon_story_sources.json").read_bytes())
    assert digest(lifts) == manifest["sources"]["lifts"]["sha256"]
    lines = []
    status = []
    for feature in json.loads(lifts)["features"]:
        p = feature["properties"]
        if feature["geometry"] and p.get("status"):
            lines.append(shape(feature["geometry"]))
            status.append(p["status"])
    tree = sh.STRtree(lines)
    data = {}
    used = {}
    footprints = dem.geometries(rows)
    for tab, deck in rows:
        for pid, lat, lon, _, *m in deck:
            k, t, g = next(footprints)
            assert (k, t) == (pid, tab)
            point = points[pid][tab]
            marker = sh.Point(lon, lat) if lon is not None and lat is not None else sh.Point(point)
            key = pid if pid not in data else pid + "@" + tab
            if key != pid and point == next(iter(points[pid].values())):
                continue
            footprint = g if g is not None else marker
            data[key] = dict(
                origin=point,
                tab=tab,
                metric=m[0] if m else {},
                operating=active(point, marker, footprint, used),
                former=former(point, marker, footprint, used),
                lifts=sorted({status[i] for i in tree.query(footprint, predicate="intersects")}),
            )
    return dict(inventory=digest(raw), areas=used, records=data)


def terrain(snapshot):
    rows = inventory()
    assert digest(rows) == snapshot["inventory"]
    tiles = {}
    for pid, t, g in dem.geometries(json.loads(rows)):
        record = snapshot["records"].get(pid + "@" + t, snapshot["records"][pid])
        if record["tab"] != t:
            continue
        record["aspect"] = None
        for z in (
            [17, 15]
            if g is not None and g.centroid.x > 0 and pid.startswith(("HON-", "FN-", "RN-", "HB-"))
            else [15]
        ):
            ks = dem.keys(g, z)
            if not ks:
                continue
            for k in ks:
                p = dem.path(k)
                if p.name not in tiles:
                    tiles[p.name] = digest(p.read_bytes()) if p.exists() and p.stat().st_size else None
            if all(tiles[dem.path(k).name] for k in ks):
                record["aspect"] = dem.aspect(g, z)
                if record["aspect"]:
                    break
    snapshot["tiles"] = tiles


if __name__ == "__main__":
    output = Path(__file__).with_name("snowrecon_story_gazetteer.json")
    report = refresh()
    terrain(report)
    output.write_text(
        json.dumps(report, ensure_ascii=False, sort_keys=True, separators=(",", ":")) + "\n"
    )
