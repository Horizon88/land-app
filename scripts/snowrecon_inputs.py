"""Committed inputs of each SnowRecon product. Never record local cache paths."""
import hashlib
import json
from pathlib import Path
import re

ROOT = Path(__file__).resolve().parents[1]
PLOTS = "docs/snowrecon_plots.geojson"
WINNERS = "data/snowrecon_winners.json"
OUTLINES = "data/snowrecon_outlines.geojson"
ROUTES = "docs/snowrecon_routes.json"
CONTEXT = "data/snowrecon_context.json"
DOYU_POLYGONS = "data/snowrecon_doyu_polygons.geojson"
DOYU_TABLE = "data/snowrecon_doyu_municipalities.json"
FOREST = "data/snowrecon_forest.json"
PERMITS = "data/snowrecon_permits.json"
TERRAIN = "data/snowrecon_terrain.json"
MESH = "data/snowrecon_mesh.json"
LANDUSE = "data/snowrecon_landuse.json"
# Pin the complete external source manifest (version and SHA-256 for every file).
LANDUSE_SOURCES = "821724e1fe4a8e3d0c064ad9a9754cddc24b1bd63a66d7e4ca70ab6d17a30527"
LOCAL = "data/snowrecon_local.json"
AUDIT = "data/snowrecon_floor_check.json"
V2_FIELDS = ("verdict_v2", "ski_base_m", "snowline_m_v1", "snowline_m_v2",
             "vert_above_snowline_m_v1", "vert_above_snowline_m_v2")
PUBLIC = "data/snowrecon_publicland.json"

GRID = "docs/snowrecon_opportunity.json"
TARGETS = "data/snowrecon_scan_targets.json"
VIEW_MANIFEST = "docs/shards/manifest.json"
GRID_INPUTS = (VIEW_MANIFEST, "scripts/snowrecon_policy.json", "docs/snowrecon_snowline.json", AUDIT,
               "data/snowrecon_snowline.json", MESH, TERRAIN, ROUTES, DOYU_TABLE,
               "data/snowrecon_decks.json", WINNERS, "docs/snowrecon_v2.json", LANDUSE,
               FOREST, "docs/snowrecon_terrain.json", "data/snowrecon_resort_belt.json")

# Ordered upstream first. Terrain and route summaries cover their overlay shards.
BATCH = "data/snowrecon_batch.json"
WATCH = "data/snowrecon_doyu_watch.json"
PARK = "Niseko-Shakotan-Otaru Kaigan Quasi-National Park, ordinary zone (A10 11)"
MAP_REV = "4fae2f97e9c2c8dfda74d147a136adf827a8868a"


def watch_fields(root=ROOT):
    if __package__:
        from .snowrecon_doyu_watch import HOST
    else:
        from snowrecon_doyu_watch import HOST
    watch = json.loads((root / WATCH).read_bytes())
    return dict(doyu_host=HOST, doyu_checked_at=watch["checked_at"])

PRODUCTS = {
    BATCH: ((TARGETS, GRID, FOREST, WATCH, "docs/snowrecon_parcels.geojson", "scripts/snowrecon_batch_ids.json",
             "scripts/snowrecon_moj2026.json", "scripts/snowrecon_policy.json",
             "data/snowrecon_handoff.json", "data/snowrecon_snowline.json", MESH,
             DOYU_TABLE, PLOTS, LANDUSE, PERMITS, "data/snowrecon_decks.json"), "batch.py --region japan --prepare"),
    LANDUSE: ((WINNERS, OUTLINES, PLOTS, "data/snowrecon_screen_pool.json",
               "data/snowrecon_resort_belt.json"), "landuse.py"),
    "data/snowrecon_legacy.json": ((WINNERS,), "legacy.py"),
    CONTEXT: ((WINNERS, OUTLINES), "context.py"),
    FOREST: ((WINNERS, OUTLINES, PLOTS, DOYU_TABLE), "forest.py"),
    "data/snowrecon_resorts.json": ((WINNERS, OUTLINES, PLOTS), "resorts.py"),
    "data/snowrecon_decks.json": ((FOREST, CONTEXT, PLOTS), "honshu.py"),
    TERRAIN: ((PLOTS,), "terrain.py"),
    ROUTES: ((PLOTS, CONTEXT), "routes.py"),
    PUBLIC: ((PLOTS,), 'publicland.py --padus "$PADUS" --convert'),
    "docs/snowrecon_v2.json": ((PUBLIC, WINNERS, "data/snowrecon_decks.json"), 'west.py "$SCAN" "$MODEL" --metrics-only'),
    LOCAL: ((TERRAIN, MESH, WINNERS, "data/snowrecon_decks.json", "docs/snowrecon_v2.json"),
            "snowline.py (SNOWRECON_REFRESH_LOCAL=1)"),
    "data/snowrecon_snowline.json": ((WINNERS, "data/snowrecon_decks.json",
                                      "docs/snowrecon_v2.json", TERRAIN, CONTEXT, MESH, LOCAL, AUDIT), "snowline.py"),
    "data/snowrecon_resort_belt.json": ((DOYU_TABLE, MESH, "data/snowrecon_snowline.json"), "scan.py resort_belt"),
    "data/snowrecon_floor_check.json": (("data/snowrecon_snowline.json", MESH, WINNERS,
                                       "data/snowrecon_decks.json", "docs/snowrecon_v2.json", TERRAIN), "floor_check.py"),
    "docs/snowrecon_floor_check.json": (("data/snowrecon_floor_check.json",), "floor_check.py"),
    "docs/snowrecon_snowline.json": (("data/snowrecon_snowline.json",), "merge.py"),
    "data/snowrecon_screen_pool.json": ((WINNERS, DOYU_TABLE), 'snapshot.py --screen --repo "$REPO" --ref "$REF"'),
    "data/snowrecon_screen.json": (("data/snowrecon_screen_pool.json", "data/snowrecon_snowline.json"), "screen.py"),
    PERMITS: ((WINNERS, OUTLINES, PLOTS, "data/snowrecon_resort_belt.json",
               "data/snowrecon_screen_pool.json", "data/snowrecon_screen.json"), "permits.py"),
    "data/snowrecon_tbar.json": ((PLOTS, CONTEXT, ROUTES,
                                  "docs/snowrecon_routes", "docs/snowrecon_v2.json",
                                  "data/snowrecon_decks.json"), "tbar.py"),
    "docs/snowrecon_tbar.json": (("data/snowrecon_tbar.json",), "merge.py"),
    "docs/snowrecon_terrain.json": ((TERRAIN, "data/snowrecon_tbar.json"), "merge.py"),
    GRID: (GRID_INPUTS, "opportunity.py"),
    TARGETS: (GRID_INPUTS + (GRID,), "opportunity.py"),
}


def dependencies(product, root=ROOT):
    paths = PRODUCTS[product][0]
    if product in (FOREST, BATCH) and (root / DOYU_POLYGONS).is_file():
        return paths + (DOYU_POLYGONS,)
    return paths


def cached_payload(product, root=ROOT):
    """Reuse cached metrics only if the product still matches its inputs."""
    import json
    data = json.loads((root / product).read_bytes())
    if data.get("_inputs") != stamp(dependencies(product, root), root):
        raise ValueError(f"gate-only refresh requires current inputs for {product}")
    return payload(product, data, root)


def v1_projection(data):
    """#112, screen and belt consume only v1. Exclude the feedback edge."""
    for path in (LOCAL, AUDIT):
        data["_inputs"].pop(path, None)
    for fit in data["regions"].values():
        fit.pop("floor_v2", None)
    for row in data["plots"].values():
        for key in V2_FIELDS:
            row.pop(key, None)
    return data


def stamp(paths, root=ROOT):
    def digest(path):
        if not path.is_dir():
            raw = path.read_bytes()
            if path == root / VIEW_MANIFEST:
                # Only the SnowRecon view matters. Hourly unrelated shard rotations are common.
                view = json.loads(raw).get("views", {}).get("snowrecon", {})
                sha = view.get("sha256")
                if not re.fullmatch("[a-f0-9]{64}", sha or "") or view.get("path") != f"shards/snowrecon.{sha}.json":
                    raise ValueError("invalid SnowRecon view manifest")
                raw = (root / "docs" / view["path"]).read_bytes()
                if hashlib.sha256(raw).hexdigest() != sha:
                    raise ValueError("stale SnowRecon view shard")
                # Run 61 consumes the Run 59 grid. Keep downstream HB cards
                # out of its inputs after validating the full shard above.
                if b'"hokkaido-batch"' in raw:
                    if __package__:
                        from .shards import encode_view
                    else:
                        from shards import encode_view
                    _, raw = encode_view([r for r in json.loads(raw) if r.get("deck") != "hokkaido-batch"])
            if path.name == "snowrecon_snowline.json" and AUDIT not in paths and any(
                    key in paths for key in (WINNERS, DOYU_TABLE, "data/snowrecon_screen_pool.json")):
                raw = (json.dumps(v1_projection(json.loads(raw)), indent=1) + "\n").encode()
            # HB owns its independent evidence. Do not invalidate other decks
            # or create a self-dependency when its outlines are replaced.
            if path.name == Path(PLOTS).name and b'"hokkaido-batch"' in raw:
                bundle = json.loads(raw)
                bundle["features"] = [f for f in bundle["features"]
                                      if f["properties"]["deck"] != "hokkaido-batch"]
                raw = json.dumps(bundle, ensure_ascii=False, separators=(",", ":")).encode()
            # RB diagnostics live in the belt product and its own shards. Keep
            # the original byte digest for every other deck and its dependencies.
            if (path.name == Path(PLOTS).name and b'"resort-belt"' in raw
                    and "data/snowrecon_resort_belt.json" not in paths):
                bundle = json.loads(raw)
                bundle["features"] = [f for f in bundle["features"]
                                      if f["properties"]["deck"] != "resort-belt"]
                raw = json.dumps(bundle, ensure_ascii=False, separators=(",", ":")).encode()
            return hashlib.sha256(raw).hexdigest()
        # Cat-route endpoints live in the shards, outside the route summary.
        result = hashlib.sha256()
        for file in sorted(path.glob("*.json")):
            result.update(file.name.encode() + b"\0" + hashlib.sha256(file.read_bytes()).digest())
        return result.hexdigest()

    stamps = {path: digest(root / path) for path in paths}
    if WATCH in paths:
        stamps.update(watch_fields(root))
    return stamps


def stamped(product, data, root=ROOT):
    return {"_inputs": stamp(dependencies(product, root), root), **payload(product, data, root)}


def payload(product, data, root=ROOT):
    """Keep metadata out of plot iteration, without opening a free-text field."""
    if product == LANDUSE:
        import json
        manifest = json.dumps(data.get("sources"), sort_keys=True).encode()
        if hashlib.sha256(manifest).hexdigest() != LANDUSE_SOURCES:
            raise ValueError("unreviewed land-use source versions or hashes")
    if "_inputs" not in data:
        return data
    inputs = data["_inputs"]
    if product == BATCH and isinstance(inputs, dict):
        inputs = inputs.copy()
        if any(inputs.pop(k, None) != v for k, v in watch_fields(root).items()):
            raise ValueError("invalid DOP provenance")
    if (not isinstance(inputs, dict) or inputs.keys() != set(dependencies(product, root))
            or not all(isinstance(v, str) and re.fullmatch("[a-f0-9]{64}", v)
                       for v in inputs.values())):
        raise ValueError(f"invalid _inputs for {product}")
    return {k: v for k, v in data.items() if k != "_inputs"}


PARCEL_SOURCES = {
    "amx2024": {
        "url": "https://data.source.coop/smartmaps/amx-2024-04/MojMap_amx_2024.pmtiles",
        "release": "2024-04-18",
    },
    "mojxml": {
        "url": "https://www.geospatial.jp/ckan/dataset/houmusyouchizu-2026-1-72",
        "release": "2026-04-15",
    },
}


def parcel_source():
    import os
    name = os.environ.get("SNOWRECON_PARCEL_SOURCE", "amx2024")
    if name not in PARCEL_SOURCES:
        raise ValueError("unknown SNOWRECON_PARCEL_SOURCE")
    return dict(name=name, **PARCEL_SOURCES[name])


def companion(forest, cards, mapped_ids=()):
    # Keep legacy mapped references separate from XML-replayed HB assemblies.
    metrics = {r["snowrecon_id"]: r.get("metrics", {}) for r in cards}
    result = {}
    for pid, r in sorted(forest.items()):
        if not (r.get("base_clear") == r.get("doyu_basis") == "unverified"
                and r.get("kokuyu_pct") == r.get("hoan_pct") == 0):
            continue
        m = metrics.get(pid, {})
        refs = m.get("chiban") or []
        mapped = (pid in mapped_ids and len(refs) == m.get("parcel_count") and refs
                  and all(re.fullmatch(r"[一-龯ぁ-んァ-ヶー々０-９0-9－・ノ -]+ [0-9]+(?:-[0-9]+)*", x)
                          for x in refs))
        result[pid] = dict(
            municipality=r["doyu_muni"], base_clear=r["base_clear"], kokuyu_pct=0, hoan_pct=0,
            outline="legacy parcel assembly (not XML replayed)" if mapped else
                    "outline not parcel-exact: resolve before lookup",
            parcels=[dict(zip(("所在", "地番"), x.rsplit(" ", 1))) for x in refs] if mapped else [],
        )
    return result


def batch_csv(plots, sent):
    import io, csv

    output = io.StringIO()
    writer = csv.writer(output, lineterminator="\n")
    extra = ["prefecture", "pref_forest", "floor_v1", "floor_v2", "lidar_coverage",
             "lidar_return_5m", "lidar_return_10m", "park_zone", "special_zone_m"]
    watch = stamp([WATCH])
    provenance = [watch[WATCH], watch["doyu_checked_at"], watch["doyu_host"]]
    writer.writerow(
        "id municipality 所在 地番 parcel_area_m2 projected_crs holding forest_office assembly_area_ha vertical_m floor(active) return_m steep road_m cat tbar land_use permit ski_through_edge_m map_link lane check".split() + extra + ["watch_sha256", "watch_checked_at", "watch_host"]
    )
    for pid, r in plots.items():
        if pid in set(sent) | {"RB-002", "RN-07"}:
            raise ValueError("excluded handoff")
        verify = r.get("handoff_lane") == "verify-doyu"
        tab = "verify-doyu" if verify else "hokkaido-batch"
        for parcel in r["parcels"]:
            writer.writerow(
                [
                    pid,
                    r["municipality"],
                    parcel["所在"],
                    parcel["地番"],
                    parcel["area_m2"],
                    f"EPSG:{r['area_crs']} WGS84 UTM",
                    "HB-006 + HB-007 contiguous holding (~61 ha), verify title separately"
                    if pid in {"HB-006", "HB-007"} else
                    "340-3 is a 161 m² sliver. Partial DEM1A, 5 m return below 150 m. Review before lookup."
                    if pid == "HB-016" else "",
                    f"Confirm 国有林 boundary ({r['forest_office_m']} m)" if r["forest_office_m"] is not None else "",
                    r["area_ha"],
                    r["vertical_m"],
                    r["floor"],
                    r["return_m"],
                    r["steep_m"],
                    r["road_m"],
                    r["cat"],
                    r["tbar"],
                    r["land_use"],
                    r["permit"],
                    r["ski_through_edge_m"],
                    f"https://raw.githack.com/Horizon88/land-app/{MAP_REV}/docs/index.html?plot={pid}#snowrecon-{tab}",
                    tab,
                    "Confirm title is not 北海道 (道有林)" if verify else "",
                    *(round(r[k], 2) if k.startswith("lidar_return") and r.get(k) is not None
                      else r.get(k, "") for k in extra),
                    *(provenance if verify else ["", "", ""]),
                ]
            )
    return output.getvalue()

def exclusion_csv(misses):
    """No parcel references or map links for withdrawn sites."""
    import csv, io

    output = io.StringIO()
    writer = csv.writer(output, lineterminator="\n")
    writer.writerow("reserved_id municipality decision failed return_m lidar_return_5m lidar_return_10m park_zone special_zone_m".split())
    for r in sorted(misses, key=lambda m: m.get("reserved_id", "")):
        if r.get("reserved_id"):
            writer.writerow([r["reserved_id"], r["municipality"], "EXCLUDED - do not pursue",
                             r["failed"], r["return_m"],
                             *(round(r[k], 2) if r.get(k) is not None else "" for k in
                               ("lidar_return_5m", "lidar_return_10m")),
                             r.get("park_zone", ""), r.get("special_zone_m", "")])
    return output.getvalue()
