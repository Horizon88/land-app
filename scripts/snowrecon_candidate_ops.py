"""Run 107. Read-only operational evidence for existing Hokkaido book entries."""

import json
import os
import shutil
import subprocess
from collections import Counter
from contextlib import contextmanager
from pathlib import Path
from unittest.mock import patch

import numpy as np
import shapely as sh
from rasterio.features import shapes

import snowrecon_capacity_new_sites as capacity
import snowrecon_view_first as view
import snowrecon_route_layers as rl
from snowrecon_route_layers import core, lidar, lift, inputs, require, feature
from snowrecon_view_first import bst

PINS = {
    "232": [
        "7b4f87d530fed0d12997db41809e3d07ed9e75dd",
        "docs/snowrecon_candidate_book_v2.json",
        "4e7d150a45506d295cb97d83701774a6ec5fb0e661630bdc4e4ff878ff2dad6e",
    ],
    "243": [
        "391210acb7972054180c7a00b90c6bf317d71d12",
        "docs/snowrecon_lift_growth.json",
        "e0ada72a669a1ad0a9adc1fee5300d13bf4d3bc5fa714a82cb06b67c290f2024",
    ],
    "244": [
        "9fb25f6431002a5ee717b1e544e8606977ec95b4",
        "docs/snowrecon_cache_complete.json",
        "f189fd83e2101805b51cd5035db8d86a2eeac57173779cb821db6e5467705f7c",
    ],
}
IDS = inputs.CANDIDATE_OPS_IDS
OUT = inputs.ROOT / inputs.CANDIDATE_OPS
LIMIT = 500_000_000
COARSE_LIMIT = 100_000_000


def pinned(number):
    commit, path, digest = PINS[number]
    file = inputs.ROOT / path
    raw = file.read_bytes() if file.is_file() else b""
    if capacity.sha(raw) != digest:
        raw = subprocess.check_output(
            ["git", "--no-lazy-fetch", "show", commit + ":" + path], cwd=inputs.ROOT
        )
    require(capacity.sha(raw) == digest, path)
    return json.loads(raw)


@contextmanager
def guarded(folder):
    # Only Run 104's strict z15 URL allowlist. Native reads always use local files.
    import socket

    view.space()
    require(folder == Path("/tmp/sr107"), "dedicated scratch only")
    folder.mkdir(mode=0o700)
    try:
        with view.guard(), patch.object(view, "LIMIT", LIMIT), patch.object(
            view, "MAX_CACHE", COARSE_LIMIT
        ), patch.object(os, "system", side_effect=ValueError("network denied")), patch.object(
            socket.socket, "connect_ex", side_effect=ValueError("network denied")
        ), patch.object(
            socket.socket, "sendto", side_effect=ValueError("network denied")
        ):
            yield view.Terrain(folder)
    finally:
        shutil.rmtree(folder)


def expected(row):
    if row["product"] != inputs.RESUME:
        return row["dem"]
    # R93's site dem field is the view source list. Use the actual tested trim.
    stamps = {
        t["dem1a_sha256"]
        for group in inputs.cached_payload(inputs.RESUME)["groups"].values()
        for rec in group["rows"]
        for t in [rec, *rec.get("trims", [])]
        if t.get("outline") == row["fingerprint"] and t.get("dem1a_sha256")
    }
    (stamp,) = stamps
    return stamp


def native(keys, manifest):
    pins = {}
    for k in keys:
        p = view.native_path(k)
        if p.is_file() and p.stat().st_size:
            digest = view.digest(p)
            require(manifest.get(k, digest) == digest, "tile drift " + k)
            pins[k] = digest
    return pins


def pitch(card, g, src, crs, features, verified):
    grid, dst, inside = lidar.resample(g, *src[:2], 3)
    ev = {}
    metrics, span = lidar.diagnose(grid, inside, 3, evidence=ev)
    require(metrics and span > 0, "no M0 patch")
    mask = ev["return_mask"]
    geom = sh.union_all(
        [sh.geometry.shape(o) for o, _ in shapes(mask.astype("uint8"), mask=mask, transform=dst)]
    )
    features.append(feature("returnPitch", core.from_metres(geom, crs), route="M0", span_m=span))
    natural = rl.strips(rl.descent(grid, mask, dst), "natural", crs, features)
    graded = None
    if card["map"].get("track"):
        xyz = np.array(card["map"]["track"]["coordinates"], dtype=float)
        xyz[:, :2] = np.column_stack(core.transformer(4326, crs)(*xyz[:, :2].T))
        # Recorded design heights are not a new observation of natural ground.
        graded = rl.strips(xyz, "graded", crs, features)
    reference = None
    if verified:
        evidence = {}
        stats = lidar.msr(g, source=src, evidence=evidence)
        require(
            stats and all(abs(stats["return_msr"][k] - card[k]) < 1e-6 for k in ("median", "p25")),
            "source MSR drift",
        )
        reference = evidence["return_single_3m"]
        require(
            abs(reference - metrics["return_15_25_m"]) <= 0.5 and abs(reference - span) <= 0.5,
            "M0 drift",
        )
    return (
        dict(
            m0_m=span,
            return_15_25_m=metrics["return_15_25_m"],
            replayed_single_3m=reference,
            natural=natural,
            graded=graded,
        ),
        grid,
        dst,
    )


def lift_field(card, g, crs, grid, dst, features, verified):
    # All seven were measured by bst.lift_line on the local UTM lattice.
    local, height, _, inverse, _ = rl.lift_grid(dict(card, flag=True), g, crs, grid, dst)
    first = card["access"].get("point", card["map"]["cat"][0])
    access = core.transformer(4326, crs)(*first)
    result, info = lift.search(local, height, access, diagnose="pairs")
    pairs = info.pop("pairs")
    # Dictionary-encode repeated endpoints, retain every pair in search order.
    points = {}

    def index(a):
        return points.setdefault(tuple(a), len(points))

    trials = [[index(a), index(b), reason] for _, a, b, reason in pairs]
    starts = {}
    for key, a, b, why in pairs:
        if key not in starts or (why is None and starts[key][2] is not None):
            starts[key] = a, b, why
    for a, b, why in starts.values():
        tip = a + (b - a) * min(1, 45 / np.linalg.norm(b - a))
        features.append(
            feature("liftFit", sh.LineString(inverse(np.array([a, tip]))), kind="bottom", reason=why)
        )
    recorded = card["reason"]
    line = sh.LineString(np.array(card["map"]["tbar"])[:, :2])
    xy = core.to_metres(line, crs)
    if verified:
        require(
            (info["reason"] or "fits") == recorded and bool(result) == (recorded == "fits"),
            "lift verdict drift",
        )
        require(np.allclose(info["xy"], np.array(xy.coords), rtol=0, atol=1e-5), "lift line drift")
    for layer in ("liftFit", "liftGap"):
        features.append(
            feature(layer, line, kind="best", reason=None if recorded == "fits" else recorded)
        )
    gap = None
    if recorded == "clearance":
        gap = rl.clearance(card, xy, local, crs, features, card["audit"]["sha256"])
    # Coarse profiles are evaluated on the original line even if the coarse winner differs.
    length = xy.length
    centres = np.linspace(*xy.coords, int(np.ceil(length / lift.SAMPLE)) + 1)
    side = np.diff(np.array(xy.coords), axis=0)[0, ::-1] * [-1, 1] * lift.CLEARANCE / length
    z = height(centres)
    sides = np.array([height(centres + side), height(centres - side)])
    clear = (
        local.buffer(-lift.CLEARANCE).covers(xy) and local.boundary.distance(xy) >= lift.CLEARANCE - 1e-7
    )
    metrics = lift.profile_metrics(length, z, sides, clear)
    slopes = np.degrees(np.arctan(np.diff(z) * (len(z) - 1) / length))
    for i in np.flatnonzero((slopes < 0) | (slopes > lift.TBAR_MAX_PITCH)):
        features.append(
            feature(
                "liftGap",
                sh.LineString(inverse(centres[i : i + 2])),
                kind="pitch",
                degrees=float(slopes[i]),
            )
        )
    return dict(
        recorded=recorded,
        clearance_shortfall_m=(
            max(0, lift.CLEARANCE - xy.distance(local.boundary)) if local.covers(xy) else None
        ),
        search=info["reason"] or "fits",
        line=metrics,
        endpoints=inverse(np.array(list(points))).tolist() if points else [],
        pairs=trials,
        counts=dict(Counter(why or "fits" for *_, why in pairs)),
        gap=gap,
        pitch_excess=max(0, float(slopes.max()) - lift.TBAR_MAX_PITCH),
        reversal=max(0, -float(slopes.min())),
        cross_excess=(
            max(0, metrics["cross_deg"] - lift.TBAR_MAX_CROSS)
            if metrics["cross_deg"] is not None
            else None
        ),
    )


def grade_table(chain, z):
    steps = np.diff(chain)
    require(np.isfinite(z).all() and np.all(steps > 0), "cat raster gap")
    grades = np.degrees(np.arctan2(np.abs(np.diff(z)), steps))
    # Extrema of a sliding 30 m rise occur at a vertex at either end.
    start = np.unique(np.r_[chain, chain - 30])
    start = start[(start >= 0) & (start + 30 <= chain[-1])]
    delta = np.abs(np.interp(start + 30, chain, z) - np.interp(start, chain, z))
    i = int(delta.argmax())
    return dict(
        km=chain[-1] / 1000,
        grades=grades.tolist(),
        steps=steps.tolist(),
        share_le25=steps[grades <= 25].sum() / chain[-1],
        metres_by_band=[float(steps[[rl.pitch_class(v) == k for v in grades]].sum()) for k in range(5)],
        max_deg=float(grades.max()),
        steepest_30=dict(start_m=start[i], degrees=np.degrees(np.arctan2(delta[i], 30))),
        review=bool(np.any(grades > 25)),
    )


def display_surface(g, terrain):
    # Use the reviewed z15 seam interpolation. Terrain.tile never fetches z14.
    from rasterio.transform import from_origin

    grid, _, _, source, _, inverse, _ = lift.elevation_grid(
        g.envelope.buffer(0.0004), stitch=terrain.stitch
    )
    origin = inverse(np.zeros((1, 2)))[0]
    x, y = core.transformer(4326, 3857)(*origin)
    pixel = 2 * np.pi * 6378137 / 2**23
    raw = grid.astype(float)
    return (
        raw,
        from_origin(x, y, pixel, pixel),
        1,
        None,
        capacity.sha(raw.astype("<f8").tobytes()),
        source,
    )


def cat_trace(card, window, crs, features, verified, terrain):
    ll = np.array(card["map"]["cat"])
    xy = np.column_stack(core.transformer(4326, crs)(*ll.T))
    raw = lidar.surface(window) if verified else display_surface(window, terrain)
    require(raw is not None, "cat surface")
    grid, dst, _ = lidar.resample(window, *raw[:2], 3)
    col, row = (~dst) * xy.T
    z = grid[np.floor(row).astype(int), np.floor(col).astype(int)]
    chain = np.r_[0, np.cumsum(np.linalg.norm(np.diff(xy, axis=0), axis=1))]
    table = grade_table(chain, z)
    require(card["share_le25"] == 1 and card["cat_max_deg"] <= 25, "recorded cat check")
    require(abs(table["km"] - card["cat_km"]) < 0.001, "cat length drift")
    table["surface"] = raw[4]
    table["heights"] = z.tolist()
    table["basis"] = "DEM1A" if verified else raw[5]
    table["alternative"] = None
    if verified and table["review"]:
        alt = bst.cat_route(ll[0], ll[-1], crs)
        if alt and alt["feasible"]:
            table["alternative"] = {k: alt[k] for k in ("cat_route_km", "max_grade")}
            features.append(feature("cat", sh.LineString(alt["path"]), kind="alternative"))
    for i, val in enumerate(table["grades"]):
        features.append(feature("cat", sh.LineString(ll[i : i + 2]), kind="trace", degrees=val))
    # Project the recorded low station onto the actual path. Never subtract
    # straight-line road distance from the travelled length.
    line = sh.LineString(xy)
    low = sh.Point(core.transformer(4326, crs)(*card["low"]))
    join = line.project(low)
    vertical = card["median"] if card["natural"] else min(card["graded"])
    km = (line.length - join) / 1000
    features.append(feature("cat", core.from_metres(line.interpolate(join), crs), kind="pickup"))
    lap = dict(
        vertical=vertical,
        first_km=card["cat_km"],
        approach_km=join / 1000,
        repeat_km=km,
        offset_m=line.distance(low),
        km_per_100m=100 * km / vertical,
    )
    return table, lap


def build_site(card, row, cap, terrain, manifest):
    pid = card["id"]
    require(row["snow"] == card["snow"] and cap["source"] == card["source"], "book source drift")
    if row["product"] == inputs.WHOLELOT:
        require(
            row["values"]["median"] == card["median"] and row["gates"]["cat"] and row["gates"]["tbar"],
            "base 33",
        )
    else:
        require(
            all(
                row[k] == card[k]
                for k in ("median", "p25", "graded", "needs", "miss", "reason", "cat_km", "natural")
            ),
            "decision drift",
        )
        require(
            all(row["map"].get(k) == card["map"].get(k) for k in ("base", "cat", "tbar", "track")),
            "alignment drift",
        )
    require(row["fingerprint"] == cap["fingerprint"] and card["audit"]["status"] in inputs.PASSING, pid)
    parcels = card["map"]["parcels"]
    hashes = sorted(rl.digest(sh.geometry.shape(p["geometry"])) for p in parcels)
    require(hashes == sorted(card["audit"]["hashes"]) == sorted(row["audit"]["hashes"]), "lot drift")
    archive = Path(os.environ["SNOWRECON_MOJ_CACHE"]) / cap["archive"]
    require(view.digest(archive) == cap["sha256"] == card["audit"]["sha256"], "local archive drift")
    g = sh.geometry.shape(card["map"]["base"])
    crs = core.local_crs(g)
    cat = card["map"]["cat"]
    window = bst.cat_window(cat[0], cat[-1], crs)
    keys = sorted(set(view.keys(g) + view.keys(window)))
    pins = native(keys, manifest)
    missing = sorted(set(keys) - pins.keys())
    stamp = expected(row)
    replay = view.surface_pins(g, stamp)
    verified = bool(replay and not missing)
    label = "DEM1A" if verified else "DEM5A display"
    features = [
        feature(
            "parcel", sh.geometry.shape(p["geometry"]), **{k: p[k] for k in ("所在", "地番", "hash")}
        )
        for p in parcels
    ]
    loader = view.offline_loader(pins)

    def load(x, y, z, layer="dem1a_png"):
        if z == 17:
            require(verified, "native during backup")
            return loader(x, y, z, layer)
        raise ValueError("unexpected lidar request")

    with patch.object(lidar, "load", load), patch.object(lidar, "prefetch", lambda g: None):
        src = lidar.surface(g) if verified else display_surface(g, terrain)
        require(src[2] == 1 and (not verified or src[4] == stamp), "surface drift " + pid)
        routes, grid, dst = pitch(card, g, src, crs, features, verified)
        field = lift_field(card, g, crs, grid, dst, features, verified)
        trace, lap = cat_trace(card, window, crs, features, verified, terrain)
    for f in features:
        f["properties"]["source"] = label
    site = {
        k: card[k]
        for k in (
            "id",
            "town",
            "source",
            "needs",
            "lane",
            "miss",
            "snow",
            "median",
            "p25",
            "natural",
            "access",
            "low",
            "cat_km",
            "cat_ratio",
            "cat_max_deg",
            "share_le25",
        )
    }
    site.update(
        cat_feasible=True,
        graded=card.get("graded"),
        road_class=row.get("road_class"),
        fingerprint=row["fingerprint"],
        lots=hashes,
        archive=cap["sha256"],
        surface=label,
        basis="DEM1A" if verified else src[5],
        status="reproduced" if verified else "dem1a_pending",
        expected=stamp,
        actual=src[4],
        base_keys=view.keys(g),
        window_keys=view.keys(window),
        pins=pins,
        missing=missing,
        routes=routes,
        lift=field,
        cat=trace,
        lap=lap,
        tiers=cap["tiers"][:3],
    )
    print(
        pid[:16],
        label,
        len(missing),
        "missing",
        routes["m0_m"],
        "M0",
        field["recorded"],
        field["search"],
        "cat max",
        trace["max_deg"],
        flush=True,
    )
    return site, dict(type="FeatureCollection", features=features)


def build():
    view.space()
    book = {s["id"]: s for s in pinned("232")["groups"]}
    for number in ("243", "244"):
        require(not pinned(number)["sites"], "review additional finds")
    sources = capacity.sources()
    caps = inputs.cached_payload(inputs.CAPACITY_NEW_SITES)["sites"]
    manifest = inputs.cached_payload(inputs.VIEW_FIRST)["native"]
    sites, files = {}, {}
    folder = Path(os.getenv("SNOWRECON_SCRATCH", "/tmp/sr107"))
    with guarded(folder) as terrain, patch.dict(
        os.environ, SNOWRECON_MOJ_CACHE=os.environ.get("SNOWRECON_MOJ_CACHE", "/tmp/r90/moj")
    ):
        for pid in IDS:
            view.space()
            sites[pid], files[pid] = build_site(book[pid], sources[pid], caps[pid], terrain, manifest)
            terrain.account()
        data = dict(sites=sites, references=PINS, peak_bytes=terrain.peak, coarse=terrain.pins)
    return data, files


if __name__ == "__main__":
    data, files = build()
    folder = OUT.with_suffix("")
    folder.mkdir(exist_ok=True)
    for pid, fc in files.items():
        (folder / (pid + ".geojson")).write_text(rl.encode(fc))
    OUT.write_text(rl.encode(inputs.stamped(inputs.CANDIDATE_OPS, data)))
    print("Run 107", len(files), "sites", data["peak_bytes"], "scratch bytes")
