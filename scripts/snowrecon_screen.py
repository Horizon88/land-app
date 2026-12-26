"""Screen below-cut Hokkaido candidates. Never infer a pass from missing evidence."""
from concurrent.futures import ThreadPoolExecutor
import json
import math
import os
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
POOL = "data/snowrecon_screen_pool.json"
SCREEN = "data/snowrecon_screen.json"


def allowed(town):
    return bool(town and town[0] not in ("渡島", "檜山") and town[1] != "岩内町")


def failed_gates(row):
    def metres(key):
        v = row.get(key)
        return v if type(v) in (int, float) and math.isfinite(v) and v >= 0 else math.nan

    checks = dict(clear=row.get("base_clear") is True,
                  floor=row.get("floor_verdict") == "pass",
                  steep=row.get("steep_sustained") is False,
                  **{"return": metres("return_15_25_m") >= 150},
                  cat=row.get("cat_ok") is True, road=metres("osm_road_m") <= 1000)
    return [name for name, passed in checks.items() if not passed]


def terrain(lot):
    import snowrecon_terrain as model
    grid = model.elevation_grid(lot)
    if grid is None or not grid[1].any():
        return {}
    metrics, _ = model.diagnose(*grid[:4])
    if not metrics:
        return {}
    height, point = model.minimum(lot, grid)
    return dict(base_m=height, base_pt=point,
                steep_sustained=bool(metrics["steep_sustained"]),
                return_15_25_m=metrics["return_15_25_m"])


def roads(lots):
    import snowrecon_routes as routes

    roads = routes.road_points(lots, regions=("hokkaido",), context={})
    starts = {pid: road["point"] for pid, road in roads.items()}
    routes.prefetch(lots, starts)
    result = {}
    for pid, lot in lots.items():
        if pid not in starts:
            result[pid] = {}
            continue
        start = starts[pid]
        cat = (routes.calculate(lot, start) or {}).get("cat") or {}
        result[pid] = dict(osm_road_m=roads[pid]["distance_m"], cat_ok=cat.get("feasible"),
                           cat_km=cat.get("cat_route_km"))
    return result


def forests(lots, *, adjacency=False):
    import snowrecon_forest as forest
    from shapely.ops import unary_union

    inventory = {pid: (lot, False) for pid, lot in lots.items()}
    coverage = forest.load_doyu()
    towns = forest.screen_towns(inventory, {"DOP": coverage})
    mask = forest.clip_mask() if coverage else None
    bounds = unary_union([g.envelope.buffer(.04) for g in lots.values()])
    path = Path(forest.A13_DIR) / forest.ZIPS["Hokkaido"]
    national, protection = (forest.index_of(forest.load_kind(path, kind, bounds))
                            for kind in ("kokuyu", "hoan"))
    result = {}
    for pid, lot in lots.items():
        town = towns[pid][0]
        if not allowed(town):
            result[pid] = None
            continue
        c, near = lot.centroid, lot.buffer(.01)

        def local(layer):
            clipped = unary_union([g.intersection(near) for g in forest.hits(*layer, near)])
            return forest.to_m(clipped, c.y, c.x)

        extra = ()
        if coverage and mask.covers(forest.transform(forest.METRIC, lot).buffer(500)):
            extra = forest.polygon_args(coverage, town, local)
        gate = forest.screened_gate(forest.to_m(lot, c.y, c.x), local(national),
                                    local(protection), town, *extra)
        result[pid] = {k: gate[k] for k in ("base_clear", "doyu_basis", "block_basis") if k in gate}
        if adjacency:
            result[pid]["skithru"] = gate["skithru"]
    return result


def validate_pool(data):
    import re
    if (set(data) != {"source_ref", "screen_min", "screen_min_source", "plots"}
            or not re.fullmatch("[0-9a-f]{40}", data["source_ref"])
            or not ((data["screen_min_source"] == "fallback" and data["screen_min"] == 60)
                    or (data["screen_min_source"] == "score.cfg.shortlist_min"
                        and type(data["screen_min"]) in (int, float) and 0 <= data["screen_min"] < 70))):
        raise ValueError("invalid screen metadata")
    seen = set()
    for r in data["plots"]:
        if (set(r) != {"id", "lat", "lon", "score", "area_ha", "drop_m"}
                or not re.fullmatch("[A-Z0-9][A-Za-z0-9-]*(?:#[0-9]+)?", r["id"])
                or r["id"] in seen or r["id"] == "SR-OG064"
                or not all(type(v) in (float, int) and math.isfinite(v)
                           for k, v in r.items() if k != "id" and v is not None)
                or not data["screen_min"] <= r["score"] < 70 or not r["area_ha"] > 0
                or not (41 < r["lat"] < 46 and 139 < r["lon"] < 146)):
            raise ValueError("invalid screen candidate")
        seen.add(r["id"])


def resolve(rows):
    from shapely.geometry import Point, shape
    from snowrecon_legacy import japan
    from snowrecon_polygons import resolve_japan_lots

    listed = {r["id"]: dict(r, m2=r["area_ha"] * 10000) for r in rows}
    plots = {pid: {} for pid in listed}
    with ThreadPoolExecutor(6) as pool:
        faces = dict(zip(listed, pool.map(lambda r: japan(Point(r["lon"], r["lat"])), rows)))
    resolve_japan_lots(plots, [], listed, faces_by_id=faces)
    skipped = {pid: "area" if len(faces[pid]) == 1 else "ambiguous"
               for pid in listed if pid not in plots}
    return {pid: shape(ft["geometry"]) for pid, ft in plots.items()}, skipped


def floor_for(row, base, seeds, regions, base_pt=None):
    if __package__:
        from . import snowrecon_snowline as snow
    else:
        import snowrecon_snowline as snow
    point = row["lat"], row["lon"]
    km, region = min((snow.distance(point, q["point"]), q["region"]) for q in seeds.values()
                     if q["deck"] in ("rankoshi", "furano", "north44"))
    code = snow.mesh()["screen"].get(row["id"]) if base is not None else None
    if os.environ.get("SNOWRECON_VERIFY_MESH"):
        snow.verify_base(row["id"], base_pt, code)
    elif base_pt and snow.mesh_code(*base_pt[::-1]) != code:
        raise ValueError(f"Update screen mesh cell for {row['id']}")
    nearby = snow.mesh()["within_15km"].get(row["id"], [])
    return snow.plot_result(dict(region=region if km <= snow.RADIUS else None, base=base,
                                 mesh_code=code, local_ids=nearby), regions)


def refresh_forest(rows, directory):
    """Replay only the forest gate on previously resolved, cached MOJ faces."""
    from shapely.geometry import shape
    from snowrecon_polygons import clean_geom, matches_unit
    from snowrecon_inputs import cached_payload

    results = cached_payload(SCREEN)
    lots = {}
    for p in rows:
        pid = p["id"]
        if "skipped" in results[pid]:
            continue
        lot = shape(clean_geom(json.loads((directory / (pid + ".json")).read_bytes())))
        if not matches_unit(lot, dict(p, m2=p["area_ha"] * 10000)):
            raise ValueError(f"{pid}: cached face mismatch")
        lots[pid] = lot
    print(len(lots), "resolved", len(results) - len(lots), "skipped")
    for pid, evidence in forests(lots).items():
        row = results[pid]
        row.pop("block_basis", None)
        row.update(evidence or dict(base_clear="unverified", doyu_basis="unverified"))
        row["failed_gates"] = failed_gates(row)
        row["promoted"] = not row["failed_gates"]
    return results


def build(rows):
    import snowrecon_snowline as snow
    lots, skipped = resolve(rows)
    print(len(lots), "resolved", len(skipped), "skipped", flush=True)
    if not lots:
        return {p["id"]: dict(score=p["score"], promoted=False, failed_gates=["outline"],
                              skipped=skipped[p["id"]]) for p in rows}
    seeds = snow.plots()
    regions = json.loads((ROOT / "data/snowrecon_snowline.json").read_bytes())["regions"]
    forest = forests(lots)
    road = roads(lots)
    with ThreadPoolExecutor(6) as pool:
        grids = dict(zip(lots, pool.map(terrain, lots.values())))
    output = {}
    for row in rows:
        pid = row["id"]
        if pid in skipped:
            print(pid, skipped[pid])
            output[pid] = dict(score=row["score"], promoted=False, failed_gates=["outline"],
                               skipped=skipped[pid])
            continue
        info = forest[pid] or dict(base_clear="unverified", doyu_basis="unverified")
        line = floor_for(row, grids[pid].get("base_m"), seeds, regions, grids[pid].pop("base_pt", None))
        record = dict(score=row["score"], **info, **grids[pid], **road[pid],
                      region=line["region"], floor_verdict=line["verdict"])
        failures = failed_gates(record)
        output[pid] = dict(record, promoted=not failures, failed_gates=failures)
    return output


def checked_results(root=ROOT):
    """Strict public schema, including the reason for every non-promotion."""
    if __package__:
        from .snowrecon_inputs import payload, WINNERS
        from . import snowrecon_snowline as snow
    else:
        from snowrecon_inputs import payload, WINNERS
        import snowrecon_snowline as snow

    pool = payload(POOL, json.loads((root / POOL).read_bytes()))
    results = payload(SCREEN, json.loads((root / SCREEN).read_bytes()))
    validate_pool(pool)
    winners = {p["id"] for p in json.loads((root / WINNERS).read_bytes())["plots"]}
    if set(results) != {p["id"] for p in pool["plots"]} or winners.intersection(results):
        raise ValueError("screen inventory mismatch")
    seeds = snow.plots()
    regions = json.loads((root / "data/snowrecon_snowline.json").read_bytes())["regions"]
    common = {"score", "promoted", "failed_gates"}
    metrics = {"base_m", "return_15_25_m", "cat_km", "osm_road_m"}
    flags = {"cat_ok", "steep_sustained"}
    for p in pool["plots"]:
        r = results[p["id"]]
        if "skipped" in r:
            valid = set(r) == common | {"skipped"} and r["skipped"] in ("area", "ambiguous")
            failures = ["outline"]
        else:
            line = floor_for(p, r.get("base_m"), seeds, regions)
            valid = (set(r) <= common | metrics | flags | {"base_clear", "block_basis", "doyu_basis", "region", "floor_verdict"}
                     and all(type(r[k]) in (float, int) and math.isfinite(r[k])
                             for k in metrics if r.get(k) is not None)
                     and all(r.get(k) is None or type(r[k]) is bool for k in flags)
                     and (type(r["base_clear"]) is bool or r["base_clear"] == "unverified")
                     and r["doyu_basis"] in ("municipality-absent", "polygon", "unverified")
                     and (r["doyu_basis"] != "unverified" or r["base_clear"] is not True)
                     and (r.get("block_basis") != "doyu" or r["doyu_basis"] == "polygon")
                     and (r.get("block_basis") in ("kokuyu", "hoan", "kokuyu+hoan", "doyu")
                          if r["base_clear"] is False else "block_basis" not in r)
                     and r["region"] == line["region"] and r["floor_verdict"] == line["verdict"])
            failures = failed_gates(r)
        if (not valid or r["score"] != p["score"] or r["failed_gates"] != failures
                or r["promoted"] is not (not failures)):
            raise ValueError("invalid screen evidence")
    return pool, results


def main():
    from snowrecon_inputs import parcel_source, payload, stamped

    if parcel_source()["name"] != "amx2024":
        raise ValueError("published screen outlines are pinned to amx2024")
    data = payload(POOL, json.loads((ROOT / POOL).read_bytes()))
    validate_pool(data)
    cache = os.environ.get("SNOWRECON_SCREEN_LOTS")
    result = refresh_forest(data["plots"], Path(cache)) if cache else build(data["plots"])
    (ROOT / SCREEN).write_text(json.dumps(stamped(SCREEN, result), indent=1, allow_nan=False) + "\n")
    print(sum(r["promoted"] for r in result.values()), "promoted")


if __name__ == "__main__":
    main()
