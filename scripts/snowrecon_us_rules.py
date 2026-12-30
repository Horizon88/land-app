"""Optional US standing rules. No changes to stamped R0 inputs or deployed decks.

Run as a script with a temporary directory for TNM index responses. The
report retains the tile index needed for offline review, never elevation data.
"""

from concurrent.futures import ThreadPoolExecutor
from functools import lru_cache
import hashlib
import json
import math
from pathlib import Path
import re
import shutil
import subprocess
import sys

import requests
import shapely as sh
from pyproj import Transformer
from shapely.geometry import shape
from shapely.ops import transform

if __package__:
    from . import snowrecon_us_gates as gates
else:
    import snowrecon_us_gates as gates

ROOT = gates.ROOT
US = ROOT / "docs/snowrecon_us"
OUT = ROOT / "data/snowrecon_us_standing_rules_diff.json"
FLAGS = dict(steep_review=False, overlap_strip_m=0, lidar_required=False)
# Edmund 2026-12-30 rule 3 specifies a penalty. Reuse the 20-point
# composite deduction in snowrecon_inholdings.py, never charge it twice.
CONFIG = dict(steep_penalty_points=20, source="Edmund 2026-12-30 rule 3")
STEEP = "Steep terrain review"
PENDING = "Pending lidar check"
TNM = "https://tnmaccess.nationalmap.gov/api/v1/products"
DATASET = "Digital Elevation Model (DEM) 1 meter"


def sources():
    yield from sorted(US.glob("*/index.json"))
    yield from sorted(US.glob("*/plots.json"))
    for f in [
        "wyoming/screen",
        "wyoming/snow-evidence",
        "wy-ranch/rescreen",
        "colorado/montana-index",
        "nv-sweep/r0-newcells",
        "../nevada/index",
        "../bitterroot/index",
        "../snowrecon_inholdings",
        "../snowrecon_v2",
    ]:
        yield (US / (f + ".json")).resolve()


def rows():
    for file in sources():
        data = json.loads(file.read_bytes())
        for r in data.get("rows", []) + data.get("rejected", []):
            state = r.get("area", "")[-2:]
            if file.parent.name in ("bitterroot", "wa-west"):
                state = {"bitterroot": "MT", "wa-west": "WA"}[file.parent.name]
            if file.stem == "snowrecon_v2":
                state = {
                    "McCall": "ID",
                    "Ruby Mountains": "NV",
                    "Wallowas": "OR",
                    "Baker / Elkhorns": "OR",
                }[r["area"]]
            if state in gates.CFG["states"]:
                yield file, state, r.get("id") or gates.plot_id(r), r
    # The usa shard repeats the same Montana IDs.
    for file in (ROOT / "docs/shards").glob("snowrecon.*.json"):
        for r in json.loads(file.read_bytes()):
            if r.get("rb") == "src:snowrecon-us" and r["rg"] == "Montana":
                yield file, "MT", r["snowrecon_id"], {}


def tier(row):
    return row.get("tier", row.get("calibration", {}).get("tier", "not_rated"))


def guard(cache):
    if (
        shutil.disk_usage(cache).free < 5 * 2**30
        or sum(f.stat().st_size for f in cache.iterdir()) > 190 * 2**20
    ):
        raise RuntimeError("Disk guard")


def lookup(entry, cache):
    _, geom = entry
    guard(cache)
    # Do not reuse a parcel ID after an assembly footprint changes.
    target = cache / (hashlib.sha256(geom.wkb).hexdigest() + ".json")
    if target.exists():
        return json.loads(target.read_bytes())
    try:
        response = requests.get(
            TNM,
            params=dict(
                datasets=DATASET, bbox=",".join(map(str, geom.bounds)), max=100
            ),
            timeout=15,
        )
        response.raise_for_status()
        data = response.json()
        if len(data["items"]) != data["total"]:
            return None
        names = []
        for item in data["items"]:
            name = item["downloadURL"].split("/")[-1]
            if not tile(name):
                # Legacy filenames omit the zone. Match the TNM bbox centre
                # to the named grid square, including cross-zone products.
                b = item["boundingBox"]
                lon, lat = (b["minX"] + b["maxX"]) / 2, (b["minY"] + b["maxY"]) / 2
                found = []
                for zone in range(10, 14):
                    code = f"{zone}:{name}"
                    cell = tile(code)
                    if cell and cell[1].contains(sh.Point(*projector(zone)(lon, lat))):
                        found.append(code)
                if len(found) == 1:
                    name = found[0]
            names.append(name)
        names = sorted(set(names))
        target.write_text(json.dumps(names))
        return names
    except (requests.RequestException, KeyError, ValueError, TypeError):
        return None


@lru_cache(maxsize=4096)
def tile(name):
    """TNM 1 m tile names encode UTM zone and upper-left 10 km grid indices."""
    m = re.fullmatch(r"USGS_1M_(\d+)_x(\d+)y(\d+)_.+\.tif", name, re.I)
    if not m:
        m = re.fullmatch(
            r"(\d+):USGS_(?:1m|one_meter)_x(\d+)y(\d+)_.+\.tif", name, re.I
        )
    if m:
        zone, x, y = map(int, m.groups())
        return zone, sh.box(x * 10000, (y - 1) * 10000, (x + 1) * 10000, y * 10000)


def index(cache):
    todo = {
        key: shape(r["geometry"])
        for _, _, key, r in rows()
        if tier(r) == "pass" and r.get("geometry")
    }
    with ThreadPoolExecutor(max_workers=4) as pool:
        return dict(zip(todo, pool.map(lambda e: lookup(e, cache), todo.items())))


def line_ok(path, grades, vertical, hits, *, descent):
    """Signed grades follow travel direction. Hits must be measured on the sustained mask."""
    if (
        hits != 0
        or not grades
        or len(path) != len(grades) + 1
        or not math.isfinite(vertical)
        or vertical <= 0
    ):
        return False
    if descent:
        return vertical >= gates.CFG["minimum_return_m"] and all(
            -25 <= g <= -15 for g in grades
        )
    return all(abs(g) <= 25 for g in grades)


def route_review(route_geometry, sustained_mask, grid):
    """XYZ vertices in grid CRS (metres). Use the gate's sustained mask directly.

    The cat polyline runs from access to the DEM high point, and returns run
    downhill. Check whole segments, including contacts at cell corners.
    """
    import numpy as np
    from rasterio.features import shapes

    if not route_geometry or sustained_mask is None or grid is None:
        return False
    mask = np.asarray(sustained_mask)
    if mask.ndim != 2 or mask.dtype != bool or not mask.any():
        return False
    footprint = sh.Polygon(
        [
            grid * p
            for p in (
                (0, 0),
                (mask.shape[1], 0),
                (mask.shape[1], mask.shape[0]),
                (0, mask.shape[0]),
            )
        ]
    )
    patches = sh.STRtree(
        [shape(g) for g, _ in shapes(mask.astype("uint8"), mask=mask, transform=grid)]
    )

    def clear(path, descent):
        if (
            not path
            or len(path) < 2
            or not all(len(p) == 3 and all(math.isfinite(x) for x in p) for p in path)
        ):
            return False
        grades = []
        for a, b in zip(path, path[1:]):
            distance = math.dist(a[:2], b[:2])
            grades.append(math.degrees(math.atan2(b[2] - a[2], distance)))
            if not distance:
                return False
        vertical = (path[0][2] - path[-1][2]) * (1 if descent else -1)
        line = sh.LineString([p[:2] for p in path])
        return footprint.covers(line) and line_ok(
            path,
            grades,
            vertical,
            len(patches.query(line, predicate="intersects")),
            descent=descent,
        )

    cat = route_geometry.get("cat")
    high = route_geometry.get("high_point")
    return bool(
        cat
        and high
        and tuple(cat[-1]) == tuple(high)
        and clear(cat, False)
        and any(clear(p, True) for p in (route_geometry.get("returns") or []))
    )


def public_overlap_ok(parcel, fee_union, width_m, ownership_class):
    """Return (accepted, evidence). Geometries must share a local metre CRS.

    The adapter supplies a single allow-listed (field, normalized class)
    pair. Never accept a parcel record. Width is the erosion diameter,
    measured by bisection to sub-millimetre precision, not area / length.
    """
    fields = {
        "PropType",
        "CLASS",
        "CLASS_CODE",
        "LAND_CLASS",
        "TAX_STATUS",
        "OWN_CLASS",
        "OWNERSHIP_CLASS",
    }
    field, value = ownership_class or (None, None)
    private = field in fields and str(value).strip().upper() in {
        "PRIVATE",
        "TAXABLE",
        "TAXABLE PROPERTY",
    }
    overlap = parcel.intersection(fee_union)
    area = overlap.area
    lo = hi = 0.0
    if area:
        x, y, X, Y = overlap.bounds
        hi = min(X - x, Y - y)
        for _ in range(48):
            mid = (lo + hi) / 2
            if overlap.buffer(-mid).is_empty:
                hi = mid
            else:
                lo = mid
    ok = bool(
        private
        and 0 < width_m <= 5
        and area > 0
        and overlap.buffer(-width_m / 2).is_empty
    )
    return ok, dict(
        overlap_m2=area,
        max_width_m=2 * hi,
        class_field=field if field in fields else None,
        reason=(
            "private_strip"
            if ok
            else "class_unverified" if not private else "no_exception"
        ),
    )


def public_excluded(parcel, fee, ownership_class=None, *, flags=None):
    """Clearwater/public_contact STRtree adapter, after the tribal exclusion."""
    width = (FLAGS if flags is None else flags)["overlap_strip_m"]
    hits = [
        fee.geometries[i]
        for i in fee.query(parcel, predicate="intersects")
        if not parcel.touches(fee.geometries[i])
    ]
    if not hits or not width:
        return bool(hits), None
    ok, details = public_overlap_ok(parcel, sh.union_all(hits), width, ownership_class)
    return not ok, details


@lru_cache(None)
def projector(zone):
    return Transformer.from_crs(4326, 32600 + zone, always_xy=True).transform


def coverage(footprint, names):
    """True for positive intersection with a TNM 1 m tile, None for unavailable index."""
    if names is None or footprint is None or footprint.is_empty:
        return None
    known = True
    for name in names:
        cell = tile(name)
        if not cell:
            known = False
            continue
        zone, box = cell
        if transform(projector(zone), footprint).intersection(box).area > 0:
            return True
    return False if known else None


def lidar_status(check, *, steep_review=False):
    """Only lidar's own summit and return evidence can clear a lidar failure."""
    if not isinstance(check, dict):
        return check
    status = check.get("status")
    if not steep_review or status != "fails_on_lidar":
        return status
    failed = check.get("failed") or check.get("misses") or {}
    tests = check.get("gates") or {}
    required = {"floor", "road", "intermediate", "transport", "capacity", "steep"}
    if (
        set(failed) != {"steep"}
        or not required.issubset(tests)
        or tests["steep"].get("pass") is not False
        or not all(g.get("pass") is True for k, g in tests.items() if k != "steep")
    ):
        return status
    hits = check.get("sustained_cells_touched") or {}
    cat, ret = check.get("cat") or {}, check.get("return_line") or {}
    if (
        not cat.get("polyline")
        or not ret.get("polyline")
        or ret["polyline"][-1] != cat["polyline"][0]
    ):
        return status
    for key, line in (("cat", cat), ("return", ret)):
        if not line_ok(
            line["polyline"],
            line.get("grade_deg"),
            line.get("vertical_m", 0),
            hits.get(key),
            descent=key == "return",
        ):
            return status
    return "confirmed_with_steep_review"


def apply_lidar(result, covered, check, *, steep_review=False):
    if result["tier"] != "pass" or covered is not True:
        return result
    status = lidar_status(check, steep_review=steep_review)
    if status in ("confirmed", "confirmed_with_steep_review"):
        return result
    tier, label = {
        "fails_on_lidar": ("fails_on_lidar", "Fails on lidar"),
        "weakened": ("discretion_on_lidar", "Discretion only on lidar"),
    }.get(status, ("pending_lidar", PENDING))
    return dict(result, tier=tier, binding_gate="lidar", lidar_label=label)


def evaluate(row, *, flags=None, sustained_mask=None, grid=None, tiles=None):
    """Opt-in wrapper around the unmodified R0 evaluator. No input mutation."""
    flags = FLAGS if flags is None else flags
    review = (
        flags["steep_review"]
        and row["steep_sustained"]
        and route_review(row.get("route_geometry"), sustained_mask, grid)
    )
    result = gates.evaluate(dict(row, steep_sustained=False) if review else row)
    if review:
        result["gates"]["steep"].update(value=1, margin=-1, review=True, label=STEEP)
        points = CONFIG["steep_penalty_points"]
        result["steep_penalty_points"] = points
        if "score" in row:
            result["score"] = (
                row["score"]
                if row.get("steep_penalty_applied")
                else max(0, row["score"] - points)
            )
    if flags["lidar_required"] and result["tier"] == "pass":
        geom = row.get("geometry")
        covered = coverage(shape(geom) if geom else None, tiles)
        result = apply_lidar(
            result, covered, row.get("lidar_check"), steep_review=flags["steep_review"]
        )
    return result


def inputs(r):
    """Reconstruct the exact R0 inputs from unrounded calibration evidence."""
    c = r["calibration"]
    g = c["gates"]
    values = dict(
        vert_above_floor_m=c["vert_above_floor_m"],
        ski_ac_above_floor=c["ski_ac_above_floor"],
        models=c["models"],
        road_m=g["road"]["value"],
        steep_sustained=bool(g["steep"]["value"]),
        return_15_25_m=g["intermediate"]["value"],
        transport=bool(g["transport"]["value"]),
    )
    if "vertical" in g:
        values["drop"] = g["vertical"]["value"]
    return values


# Supplemental, independently reviewed inputs are pinned separately from main.
WEST = "7e9f0f8437e9c011e04bbd862c4ad4bb2dd058a3"
SWEET = "e04c7c277358eaf0eb900728ea96b4b69ebd4e98"
WEST_FILE = "data/snowrecon_us_lidar_west.json"
SWEET_FILE = "docs/snowrecon_us/sweetgrass/sweetgrass.json"
AUDIT = "data/snowrecon_us_loss_audit.json"
LIDAR = [
    "data/snowrecon_us_lidar_audit_idwanv.json",
    "data/snowrecon_us_lidar_audit_mtwy.json",
    WEST_FILE,
]
TRIO = {"40111708101010000", "40111705101010000", "40111707101010000"}
ON = dict(steep_review=True, overlap_strip_m=5, lidar_required=True)


def pinned(commit, file):
    return json.loads(
        subprocess.check_output(["git", "show", commit + ":" + file], cwd=ROOT)
    )


def benchmark(data):
    """#311 measured all-touched intersections on the same sustained grid.
    Use only its audited summit path and descent, never a feasibility flag."""
    card = data["card"]
    r = data["rows"][card["sweetGrass"]]
    assert set(r["parcels"]) == set(card["parcel"].split("+")) == TRIO
    hits = card["sustained_cells_touched"]
    cat, ret = r["cat"], r["return_line"]
    status = lidar_status(
        dict(r, sustained_cells_touched=hits), steep_review=ON["steep_review"]
    )
    review = status == "confirmed_with_steep_review"
    return dict(
        name="Sweet Grass",
        id=card["snowrecon_id"],
        lots=sorted(TRIO),
        source=SWEET_FILE,
        commit=SWEET,
        original_lidar_check=r["status"],
        review=review,
        warning=STEEP if review else None,
        sustained_cells_touched=hits,
        cat_max_deg=cat["max_deg"],
        return_m=ret["vertical_m"],
        before="fail",
        after=status,
        included_in_main_counts=False,
    )


def report(cache):
    guard(cache)
    snapshot = subprocess.check_output(
        ["git", "log", "-1", "--format=%H", "--", "docs", AUDIT, *LIDAR[:2]],
        cwd=ROOT,
        text=True,
    ).strip()
    checks = {}
    for file in LIDAR:
        data = (
            pinned(WEST, file)
            if file == WEST_FILE
            else json.loads((ROOT / file).read_bytes())
        )
        for item in data["rows"]:
            assert item["id"] not in checks
            checks[item["id"]] = (file, item["lidar_check"])
    loss = json.loads((ROOT / AUDIT).read_bytes())
    refs = dict(
        loss["source_prs"],
        bitterroot=151,
        **{
            "snowrecon_inholdings": 152,
            "mtidwy-assemblies": 240,
            "mt-assemblies-2": 247,
            "mt-assemblies-3": 247,
            "mtidwy-recovery": 234,
            "swan-bigbelt": 192,
            "base-usfs": 271,
            "bigbelt-seam": 207,
        },
    )
    names = index(cache)
    stats = {
        s: dict(
            unchanged=[],
            fail_to_pass_steep=[],
            pass_to_pending_lidar=[],
            pass_to_fails_on_lidar=[],
            pass_to_discretion_on_lidar=[],
            overlap_rescreen=[],
        )
        for s in gates.CFG["states"]
    }
    evidence = {}
    reruns = {}
    for file, state, key, r in rows():
        before = tier(r)
        assert key not in evidence, key
        record = evidence[key] = dict(
            state=state, source=str(file.relative_to(ROOT)), before=before
        )
        flags = r.get("gates", {})
        steep = (
            flags.get("steep") is False
            or r.get("steep_sustained") is True
            or r.get("binding_gate") == "steep"
        )
        if steep:
            # Published rows retain no simultaneous route pair and sustained grid.
            record["steep_review"] = "needs_route_geometry"
            deck = file.stem if file.parent.name == "docs" else file.parent.name
            reruns[deck] = refs.get(deck, "not_recorded")
        check = None
        if key in checks:
            record["lidar_source"], check = checks[key]
            record["lidar_check"] = check["status"]
            if check["status"] == "weakened":
                record["lidar_shortfall"] = check["shortfall"]
        if before == "pass":
            geom = r.get("geometry")
            covered = coverage(shape(geom) if geom else None, names.get(key))
            record["coverage_1m"] = covered if covered is not None else "unknown"
        c = r.get("calibration", {})
        if "models" in c and "gates" in c:
            v = dict(
                inputs(r),
                geometry=r.get("geometry"),
                lidar_check=check,
            )
            assert evaluate(v)["tier"] == before
            after = evaluate(v, flags=ON, tiles=names.get(key))["tier"]
        else:
            # Legacy decks may lack raw R0 inputs. Only apply changes supported
            # by retained evidence. Never convert an unrated listing to a pass.
            after = apply_lidar(
                {"tier": before},
                record.get("coverage_1m"),
                check,
                steep_review=ON["steep_review"],
            )["tier"]
        record["after"] = after
        if before == after:
            bucket = "unchanged"
        elif before == "pass" and after in (
            "pending_lidar",
            "fails_on_lidar",
            "discretion_on_lidar",
        ):
            bucket = "pass_to_" + after
        elif before == "fail" and after == "pass" and steep:
            bucket = "fail_to_pass_steep"
        else:
            raise ValueError(key)
        stats[state][bucket].append(key)
    for w in loss["windows"]:
        for overlap in w.get("overlap_rows", []):
            if overlap["under_standing_rules"] == "pass":
                stats[w["state"]]["overlap_rescreen"].append(overlap["lot"])
    return dict(
        diagnostic=True,
        main_snapshot=snapshot,
        additional_commits={SWEET_FILE: SWEET, WEST_FILE: WEST},
        sources=LIDAR + [AUDIT, SWEET_FILE],
        defaults=FLAGS,
        simulation=ON,
        penalty=CONFIG,
        notes=[
            "Main snapshot applies to all source paths except the separately pinned inputs.",
            "Rows include published rejected examples and unrated historical listings. Duplicate Montana listings in the USA shard count once.",
            "Only existing passes need a TNM query. Positive tile footprint intersection does not prove complete usable DEM coverage.",
            "Pending means no usable check. Completed failures and discretion-only results retain separate outcomes.",
            "No #314 conflict established both a private source class and width at most 5 m. No re-screen performed.",
        ],
        counts={s: {k: len(v) for k, v in group.items()} for s, group in stats.items()},
        states=stats,
        benchmark=benchmark(pinned(SWEET, SWEET_FILE)),
        route_rerun_prs=reruns,
        rows=evidence,
        tnm=dict(endpoint=TNM, dataset=DATASET, tiles_by_id=names),
    )


if __name__ == "__main__":
    cache = Path(sys.argv[1])
    cache.mkdir(exist_ok=True, parents=True)
    result = report(cache)
    guard(cache)
    OUT.write_text(json.dumps(result, indent=2, sort_keys=True, allow_nan=False) + "\n")
    print(result["counts"], result["route_rerun_prs"])
