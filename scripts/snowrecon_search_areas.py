"""Resolve the named North44 lots, independently of the historical grid scan."""

import hashlib
import json
import os
import sys
from pathlib import Path

import shapely as sh
import snowrecon_core as core
import snowrecon_japan as japan
from shapely.geometry import mapping, shape

ROOT = Path(__file__).resolve().parents[1]
DOC = ROOT / "docs"
TARGET = DOC / "snowrecon_search_areas.json"


def read(path):
    return json.loads(path.read_bytes())


def moj_records(code, town):
    """Read only the two public cadastral fields needed to join the plot."""
    from urllib.request import urlopen

    from snowrecon_parcels_src import archive_polygons

    source = next(
        x
        for x in read(ROOT / "scripts/snowrecon_moj2026.json")
        if Path(x["url"]).name.startswith(code)
    )
    with urlopen(source["url"], timeout=120) as response:
        raw = response.read()
    if hashlib.sha256(raw).hexdigest() != source["sha256"]:
        raise ValueError("MOJ archive changed for " + code)
    groups = {}
    for g, props in archive_polygons(raw, labels=True):
        groups.setdefault((props["所在"], props["地番"]), []).append(g)
    return [(town, a, b, sh.union_all(parts)) for (a, b), parts in groups.items()]


def amx_records(window, names):
    """Follow named parcels beyond the seed, including across tile seams."""
    from functools import lru_cache

    from pmtiles.reader import Reader
    from snowrecon_dem import tile_xy
    from snowrecon_parcels_src import amx_tile, read_range

    reader = Reader(lru_cache(None)(read_range))

    def keys(g):
        west, south, east, north = g.bounds
        x, y = map(int, tile_xy(north, west, 14))
        u, v = map(int, tile_xy(south, east, 14))
        return {(i, j) for i in range(x, u + 1) for j in range(y, v + 1)}

    work, done, hits = keys(window), set(), {}
    while work - done:
        for tile in sorted(work - done):
            for props, g in amx_tile(reader, *tile):
                parts = props.get("地番区域", "").split("_")
                a, b = "".join(parts[1:]), props.get("地番", "")
                if b and (a + " " + b).strip() in names:
                    hits.setdefault((parts[0], a, b), []).append(g.buffer(0))
        done.update(work)
        for pieces in hits.values():
            merged = sh.union_all(pieces)
            if merged.intersects(window):
                work.update(keys(merged.buffer(0.00002)))
        if len(work) > 100:
            raise ValueError("Check AMX parcel identity and extent")
    return [(*key, sh.union_all(parts)) for key, parts in hits.items()]


def plots(refresh=False):
    pinned = {} if refresh else read(TARGET)
    archives = {}
    cards = read(ROOT / "data/snowrecon_decks.json")["cards"]
    names = {
        r["snowrecon_id"]: r["metrics"]["chiban_main"]
        for r in cards
        if r.get("deck") == "north44"
    }
    result = {}
    for f in read(DOC / "snowrecon_plots.geojson")["features"]:
        pid = f["properties"]["id"]
        if pid not in names:
            continue
        # Closing applies only to the sampling strips, never to cadastral lots.
        strips = sh.get_parts(shape(f["geometry"]))
        window = sh.union_all(sh.buffer(strips, 0.000004, join_style="mitre")).buffer(
            -0.000004, join_style="mitre"
        )
        window = sh.set_precision(window, 1e-6)
        lots = []
        if names[pid]:
            code = {
                "N44-03": "01514",
                "N44-10": "01514",
                "N44-11": "01514",
                "N44-12": "01514",
                "N44-18": "01512",
            }.get(pid)
            if not refresh:
                records = [
                    (*lot["key"].split("/"), shape(lot["geometry"]))
                    for lot in pinned[pid]["lots"]
                ]
            elif code:
                if code not in archives:
                    archives[code] = moj_records(
                        code, "枝幸町" if code == "01514" else "浜頓別町"
                    )
                records = archives[code]
            else:
                records = amx_records(window, names[pid])
            for label in names[pid]:
                matches = [
                    (town, a, b, g)
                    for town, a, b, g in records
                    if (a + " " + b).strip() == label and window.intersects(g)
                ]
                assert len(matches) == 1, (pid, label)
                town, a, b, g = matches[0]
                lots.append(
                    {
                        "key": f"{town}/{a}/{b}",
                        "label": label,
                        "geometry": mapping(
                            sh.set_precision(g, 1e-8) if refresh else g
                        ),
                    }
                )
        result[pid] = {
            "window": mapping(window),
            "lots": lots,
            "source": ("MOJ 2026" if code else "AMX 2024") if lots else None,
        }
    return result


def unions(rows):
    return {
        i: sh.union_all([shape(x["geometry"]) for x in v["lots"]])
        for i, v in rows.items()
        if not i.startswith("_") and v["lots"]
    }


def forest(lots):
    import snowrecon_forest as f

    towns = japan.screen_towns({i: (g, False) for i, g in lots.items()})
    results = {
        i: {"doyu": 0 if town and town not in japan.LISTED else None}
        for i, (town, _) in towns.items()
    }
    bounds = sh.union_all([g.envelope.buffer(0.001) for g in lots.values()])
    for kind in ("kokuyu", "hoan"):
        parts = f.load_kind(
            japan.CACHE / "A13-15_01_GML.zip",
            kind,
            bounds,
            simplify=False,
            windowed=True,
        )
        layer = sh.STRtree(parts)
        for i, g in lots.items():
            crs = core.local_crs(g)
            local = core.to_metres(g, crs)
            clipped = sh.union_all([g.intersection(parts[j]) for j in layer.query(g)])
            m = core.to_metres(clipped, crs)
            pct = m.area / local.area * 100
            results[i][kind] = max(0.000001, round(pct, 6)) if pct else 0
            if pct:
                results[i][kind + "_boundary"] = local.boundary.buffer(5).covers(m)
    return results


def terrain(pid, g):
    import numpy as np
    import snowrecon_lidar as lidar
    import snowrecon_snowline as snow
    import snowrecon_terrain as t
    from affine import Affine

    crs = core.local_crs(g)
    local = core.to_metres(g, crs)
    # Use high-resolution DEM1A with DEM10B fallback for residual voids.
    measured = None
    if pid == "N44-10":
        raw, src, coverage, _, digest = lidar.surface(g)
        print("DEM1A coverage", coverage, flush=True)
        if coverage > 0.99:
            step = 5
            z, dst, mask = lidar.resample(g, raw, src, step)
            source = "DEM1A"
            if coverage < 1:
                import snowrecon_dem as dem
                from rasterio.transform import from_origin

                a, b, c, d = lidar.tile_bounds(g, 14)
                tiles = dem.stitch(
                    lambda x, y: dem.GSI.format(layer="dem_png", z=14, x=x, y=y),
                    a,
                    b,
                    c,
                    d,
                    dem.decode_gsi,
                )
                world = 2 * np.pi * 6378137
                scale = world / 2**22
                tx = from_origin(
                    world * (a / 2**14 - 0.5), world * (0.5 - b / 2**14), scale, scale
                )
                alt, _, _ = lidar.resample(g, tiles, tx, step)
                z = np.where(np.isfinite(z), z, alt)
                source = "DEM1A + DEM10B"
            measured = t.diagnose(z, mask, step, source)[0]
            if measured:
                x, y = np.unravel_index(np.where(mask, z, np.inf).argmin(), z.shape)
                lon, lat = core.transformer(crs, 4326)(*(dst * (y + 0.5, x + 0.5)))
                measured.update(digest=digest, coverage=coverage)
    if not measured:
        grid = t.elevation_grid(g)
        if not grid:
            return {}
        z, mask, step, source, local, _, _ = grid
        dst = Affine.identity()
        measured = t.diagnose(z, mask, step, source)[0]
        _, (lon, lat) = t.minimum(g, grid)
    best = t.segment_return(z, mask, step, local=local, dst=dst)
    code = snow.mesh_code(lat, lon)
    mesh = read(ROOT / "data/snowrecon_mesh.json")
    depth = snow.load_mesh({code}, mesh["sha256"]).get(code)
    floor = read(DOC / "snowrecon_snowline.json")["regions"]["North44"]["floor_v2"]
    verdict = snow.verdict(depth, floor["threshold"], floor["se"])
    measured.pop("return_15_25_m")
    measured.update(
        back=round(float(best), 2),
        depth=depth,
        floor=verdict,
        mesh=code,
        low=round(float(z[mask].min()), 2),
        high=round(float(z[mask].max()), 2),
    )
    return measured


def approaches(lots, roads, path):
    import osmium
    import snowrecon_routes as routes
    from shapely.ops import nearest_points

    ids = {r[2] for r in roads.values()}
    starts = {}
    stream = (
        osmium.FileProcessor(path)
        .with_locations()
        .with_filter(osmium.filter.IdFilter(ids))
    )
    for way in stream:
        if not way.is_way():
            continue
        line = sh.LineString([(n.lon, n.lat) for n in way.nodes])
        for i, g in lots.items():
            if roads[i][2] != way.id:
                continue
            crs = core.local_crs(g)
            point = nearest_points(core.to_metres(g, crs), core.to_metres(line, crs))[1]
            starts[i] = list(core.transformer(crs, 4326)(point.x, point.y))
    routes.CACHE.mkdir(exist_ok=True, parents=True)
    routes.prefetch(lots, starts)
    return {i: routes.calculate(g, starts[i]) for i, g in lots.items()}


def land_checks(lots, path, cache):
    """Run the existing permit and land-use screens on Hokkaido polygon unions."""
    import snowrecon_landuse as land
    import snowrecon_permits as permits
    from shapely.ops import transform
    from snowrecon_inputs import LANDUSE, PERMITS

    pins = {k: v["sha256"] for k, v in read(ROOT / LANDUSE)["sources"].items()}
    pins.update(read(ROOT / PERMITS)["_sources"])

    def checked(name, source=None):
        source = source or cache / name
        digest = hashlib.sha256()
        with source.open("rb") as stream:
            for chunk in iter(lambda: stream.read(1048576), b""):
                digest.update(chunk)
        if digest.hexdigest() != pins[name]:
            raise ValueError("Unreviewed input: " + name)
        return source

    mask = sh.union_all([g.envelope.buffer(0.001) for g in lots.values()])
    layers = []
    for version in ("A12-15", "A13-15", "A09-18", "A29-19"):
        name = version + "_01_GML.zip"
        source = checked(
            name, japan.CACHE / name if version.startswith(("A12", "A13")) else None
        )
        layer = list(permits.features(source, mask))
        layers.append((sh.STRtree([g for g, _ in layer]), layer))

    checks = {}
    digest = hashlib.sha256()
    for pid, g in sorted(lots.items()):
        project = permits.projector(g)
        metric = transform(project, g)
        parts = []
        for tree, layer in layers:
            hits = []
            for i in tree.query(g, predicate="intersects"):
                poly, label = layer[i]
                clipped = transform(
                    project, poly.intersection(g.envelope.buffer(0.001))
                )
                hits.append((clipped, label) if label is not None else clipped)
            parts.append(hits)
        p = permits.profile(metric, *parts)
        fields = sh.union_all(
            [transform(project, f) for f in permits.farmland(g, digest)]
        )
        p["farmland_ha"] = metric.intersection(fields).area / 10000
        checks[pid] = {"permits": p}

    # N03 validates coverage. Park names are supplementary, A10/A11 determine status.
    coverage = checked("N03_01.zip", japan.CACHE / "N03-20260101_01_GML.zip")
    towns = sh.STRtree([g for _, g in land.features(coverage, mask.bounds)])
    zones = []
    sh.prepare(mask)
    for name in (
        "A10-15_01.zip",
        "A11-15_01.zip",
        "A15-15_01.zip",
        "W01-14.zip",
        "W09-05.zip",
    ):
        for props, g in land.features(checked(name), mask.bounds):
            if not g.is_valid:
                g = g.buffer(0)
            if not mask.intersects(g):
                continue
            label = ""
            if name.startswith("A15"):
                kind = {"1": "wildlife", "2": "wildlife_special"}.get(props["A15_004"])
                label = props["A15_001"]
            elif name.startswith("W"):
                kind = name[:3]
            else:
                kind = land.LAYERS[props["LAYER_NO"]]
            if kind:
                zones.append((kind, label, g))
    for g in land.osm_water(checked("hokkaido.pbf", path)):
        if mask.intersects(g):
            zones.append(("OSM", "", g if g.is_valid else g.buffer(0)))
    for pid, g in lots.items():
        if not len(towns.query(g, predicate="intersects")):
            raise ValueError("Outside municipality coverage " + pid)
        hits = [hit for hit in zones if hit[2].intersects(g)]
        crs = core.local_crs(g)
        checks[pid]["landuse"] = land.measure(
            g, hits, area=lambda part, crs=crs: core.to_metres(part, crs).area
        )
    return checks, digest.hexdigest()


def publish(rows, lots, forests, roads, vehicles, metrics, path):
    checks, rows["_maff_sha256"] = land_checks(
        lots, path, Path(os.environ.get("SNOWRECON_LANDUSE_CACHE", "/tmp/sr41"))
    )
    for pid, g in lots.items():
        distance, kind, way = roads[pid]
        rows[pid].update(
            geometry=mapping(g),
            area=round(core.to_metres(g, core.local_crs(g)).area, 2),
            forest=forests[pid],
            road=round(distance, 2),
            kind=kind,
            way=way,
            routes=vehicles[pid],
            terrain=metrics[pid],
            **checks[pid],
        )
    rows["_forest"] = forest(
        {
            f["properties"]["id"]: shape(f["geometry"])
            for f in read(DOC / "snowrecon_plots.geojson")["features"]
            if f["properties"]["id"] in ("SR-OSA-B01", "MP-01")
        }
    )
    from snowrecon_inputs import stamped

    rows = stamped("docs/snowrecon_search_areas.json", rows)
    TARGET.write_text(
        json.dumps(rows, ensure_ascii=False, allow_nan=False, separators=(",", ":"))
        + "\n"
    )


if __name__ == "__main__":
    from snowrecon_score_roads import regional

    path = Path(sys.argv[1])
    with path.open("rb") as stream:
        digest = hashlib.sha256()
        for chunk in iter(lambda: stream.read(1048576), b""):
            digest.update(chunk)
    assert (
        digest.hexdigest()
        in read(DOC / "snowrecon_score_roads.json")["inputs"].values()
    )
    rows = plots("--refresh-lots" in sys.argv)
    lots = unions(rows)
    roads = {i: hits[False] for i, hits in regional(lots, path).items()}
    publish(
        rows,
        lots,
        forest(lots),
        roads,
        approaches(lots, roads, path),
        {i: terrain(i, g) for i, g in lots.items()},
        path,
    )
