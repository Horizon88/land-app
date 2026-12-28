"""Display evidence for Run 91. Never publish a gate, a plot or a new alignment."""

import argparse
import hashlib
import json

import numpy as np
import shapely as sh
from rasterio.features import shapes

import snowrecon_batch as batch
import snowrecon_core as core
import snowrecon_decision_deck as deck
import snowrecon_inputs as inputs
import snowrecon_lidar as lidar
import snowrecon_tbar as lift
from snowrecon_handoff_audit import digest
from snowrecon_trim import archive

IDS = ("HB-026", "HB-032", "HB-033", "HB-034", "HB-029")
SUMMARY = inputs.ROOT / "docs/snowrecon_route_layers.json"
FOLDER = SUMMARY.with_suffix("")
MOJ = "scripts/snowrecon_moj2026.json"
SOURCES = (
    inputs.DECISIONS,
    inputs.TBAR_DECISION,
    inputs.FLOOR_CURRENCY,
    batch.ID_BOOK.relative_to(inputs.ROOT).as_posix(),
    deck.SEEDS,
    MOJ,
    "scripts/snowrecon_tbar.py",
    "scripts/snowrecon_lidar.py",
    "scripts/snowrecon_terrain.py",
    "scripts/snowrecon_route_layers.py",
)


def require(ok, message):
    if not ok:
        raise ValueError(message)


def stamps():
    # BATCH has a closed projection registry. Pin its entire file here, without
    # registering an additional shared product or changing the existing consumers.
    return {
        **inputs.stamp(SOURCES),
        inputs.BATCH: hashlib.sha256((inputs.ROOT / inputs.BATCH).read_bytes()).hexdigest(),
    }


def feature(layer, geometry, **attrs):
    return dict(
        type="Feature", geometry=sh.geometry.mapping(geometry), properties=dict(layer=layer, **attrs)
    )


def pitch_class(deg):
    return 0 if deg < 8 else 1 if deg < 15 else 2 if deg < 25 else 3 if deg <= 35 else 4


def strips(path, name, crs, features):
    """Split at 10 m chainage. Preserve intermediate vertices and interpolate their recorded Z."""
    from shapely.ops import substring

    xy = path[:, :2]
    chain = np.r_[0.0, np.cumsum(np.linalg.norm(np.diff(xy, axis=0), axis=1))]
    line = sh.LineString(xy)
    cuts = np.r_[np.arange(0, chain[-1] - 1e-6, 10), chain[-1]]
    heights = np.interp(cuts, chain, path[:, 2])
    vertical = heights[0] - heights[-1]
    require(vertical > 0 and np.all(np.diff(heights) < 1e-6), name + " must descend")
    span = longest = 0
    by_band = np.zeros(5)
    for start, end, z0, z1 in zip(cuts, cuts[1:], heights, heights[1:]):
        drop = z0 - z1
        angle = np.degrees(np.arctan2(drop, end - start))
        band = pitch_class(angle)
        by_band[band] += drop
        span = span + drop if band == 2 else 0
        longest = max(span, longest)
        piece = substring(line, start, end)
        ll = np.column_stack(core.transformer(crs, 4326)(*np.array(piece.coords).T))
        features.append(
            feature(
                "returnPitch",
                sh.LineString(ll),
                route=name,
                band=band,
                degrees=round(float(angle), 4),
                length=round(float(end - start), 4),
                drop=round(float(drop), 4),
            )
        )
    return dict(
        vertical=round(float(vertical), 2),
        length=round(float(chain[-1]), 2),
        percent=np.round(by_band * 100 / vertical, 2).tolist(),
        longest=round(float(longest), 2),
    )


def descent(z, mask, dst):
    """Maximum strictly downhill vertical on shared edges in the winning M0 patch.
    Break equal-drop ties by shortest distance, then steepest next step.
    A connected patch can cross saddles, so keep its relief separate.
    """
    cells = sorted(zip(*mask.nonzero()), key=lambda p: z[p])
    best = {}
    for y, x in cells:
        p = (y, x)
        choices = [
            (best[q][0], best[q][1] + 1, z[q], q)
            for q in ((y - 1, x), (y + 1, x), (y, x - 1), (y, x + 1))
            if q in best and z[q] < z[p]
        ]
        best[p] = min(choices, default=(z[p], 0, z[p], None))
    p = max(cells, key=lambda p: (z[p] - best[p][0], -best[p][1]))
    points = []
    while p is not None:
        y, x = p
        points.append((*(dst * (x + 0.5, y + 0.5)), z[p]))
        p = best[p][-1]
    return np.array(points)


def routes(card, g, src, crs, features):
    grid, dst, inside = lidar.resample(g, *src[:2], 3)
    ev = {}
    metrics, span = lidar.diagnose(grid, inside, 3, evidence=ev)
    mask = ev["return_mask"]
    require(abs(span - metrics["return_15_25_m"]) <= 0.5, "M0 drift")
    (geom,) = [
        sh.geometry.shape(geo) for geo, _ in shapes(mask.astype("uint8"), mask=mask, transform=dst)
    ]
    outline = sh.transform(geom, lambda a: np.column_stack(core.transformer(crs, 4326)(*a.T)))
    features.append(feature("returnPitch", outline, route="M0", span_m=round(span, 4)))
    natural = strips(descent(grid, mask, dst), "natural", crs, features)
    xyz = np.array(card["map"]["track"]["coordinates"])
    xyz[:, :2] = np.column_stack(core.transformer(4326, crs)(*xyz[:, :2].T))
    graded = strips(xyz, "graded", crs, features)
    return (
        dict(
            m0_m=round(span, 4), return_15_25_m=metrics["return_15_25_m"], natural=natural, graded=graded
        ),
        grid,
        dst,
    )


def lift_grid(card, g, crs, grid, dst):
    if card["flag"]:
        # Same DEM1A origin and sampling as bst.lift_line.
        def height(a):
            x, y = (~dst) * (a[..., 0], a[..., 1])
            return lift.map_coordinates(grid, [y - 0.5, x - 0.5], order=1, cval=np.nan)

        access = core.transformer(4326, crs)(*card["map"]["cat"][0])

        def inverse(a):
            return np.column_stack(core.transformer(crs, 4326)(*a.T))

        return core.to_metres(g, crs), height, access, inverse, "DEM1A"
    # Two passing lifts were actually measured on the original batch DEM.
    z, _, scale, source, poly, inverse, project = lift.elevation_grid(
        sh.make_valid(g), stitch=batch.scan.mosaic
    )

    def height(a):
        return lift.map_coordinates(z, np.moveaxis(a[..., ::-1] / scale - 0.5, -1, 0), order=1)

    access = project(np.array([card["map"]["cat"][-1]]))[0] * scale
    return sh.transform(poly, lambda a: a * scale), height, access, lambda a: inverse(a / scale), source


def clearance(card, line, local, crs, features, pin):
    gap = line.buffer(lift.CLEARANCE).difference(local)
    to_geo = lambda g: sh.transform(g, lambda a: np.column_stack(core.transformer(crs, 4326)(*a.T)))
    features.append(feature("liftGap", to_geo(gap), kind="uncovered"))
    # All numbered whole lots in the corridor, resolved across XML sheets.
    # Test coverage before checking adjacency: even adding every nearby lot
    # cannot clear a corridor with an unmapped strip through it.
    meta = next(r for r in batch.read(MOJ) if r["sha256"] == pin)
    base = {digest(sh.geometry.shape(p["geometry"])) for p in card["map"]["parcels"]}
    rows = archive((meta, to_geo(line.buffer(lift.CLEARANCE + 1))))
    candidates = [
        (g, ref)
        for g, ref, _ in rows
        if digest(g) not in base and core.to_metres(g, crs).intersection(gap).area > 0
    ]
    extra = [g for g, _ in candidates]
    missing = gap.difference(core.to_metres(sh.union_all(extra), crs)).area if extra else gap.area
    lots = []
    if extra and missing == 0:
        from itertools import combinations

        original = [sh.geometry.shape(p["geometry"]) for p in card["map"]["parcels"]]
        # Only direct shared edges can supply continuous physical clearance.
        edges = batch.graph(original + extra, sh.STRtree([]))
        neighbors = sorted({j - len(original) for i, j in edges if i < len(original) <= j})
        for size in range(1, len(neighbors) + 1):
            for group in combinations(neighbors, size):
                enlarged = sh.union_all([local] + [core.to_metres(extra[i], crs) for i in group])
                if (
                    enlarged.buffer(-lift.CLEARANCE).covers(line)
                    and enlarged.boundary.distance(line) >= lift.CLEARANCE - 1e-7
                ):
                    for i in group:
                        g, ref = candidates[i]
                        lots.append(dict(fingerprint=digest(g), 所在=ref["所在"], 地番=ref["地番"]))
                        features.append(feature("liftGap", g, kind="adjacent", fingerprint=digest(g)))
                    break
            if lots:
                break
    return dict(area_m2=round(gap.area, 2), unmapped_m2=round(missing, 2), lots=lots, archive=pin)


def field(card, g, crs, grid, dst, reference, pin, features):
    poly, height, access, inverse, source = lift_grid(card, g, crs, grid, dst)
    result, info = lift.search(poly, height, access, diagnose="pairs")
    pairs = info.pop("pairs")
    xy = np.array(info.pop("xy"))
    ll = inverse(xy)
    if card["flag"]:
        require(
            result is None and dict(info, line=ll.tolist()) == reference["lift"], "Run 84 lift drift"
        )
    else:
        require(
            result and lift.record(None, True, source, **result[0]) == reference["lift"],
            "batch lift drift",
        )
    require(np.allclose(ll, np.array(card["map"]["tbar"])[:, :2], atol=1e-9, rtol=0), "lift endpoints")
    # Use first fit per bottom or its highest-gain attempt in search order.
    best = {}
    for key, a, b, why in pairs:
        if key not in best or (why is None and best[key][2] is not None):
            best[key] = (a, b, why)
    for a, b, reason in best.values():
        tip = a + (b - a) * min(1, 45 / np.linalg.norm(b - a))
        features.append(
            feature("liftFit", sh.LineString(inverse(np.array([a, tip]))), kind="bottom", reason=reason)
        )
    reason = info["reason"]
    line = sh.LineString(xy)
    features.append(feature("liftFit", sh.LineString(ll), kind="best", reason=reason))
    features.append(feature("liftGap", sh.LineString(ll), kind="best", reason=reason))
    step = info["length"] / (len(info["profile"]) - 1)
    slopes = np.degrees(np.arctan(np.diff(info["profile"]) / step))
    for i in np.flatnonzero((slopes < 0) | (slopes > lift.TBAR_MAX_PITCH)):
        segment = np.linspace(*xy, len(slopes) + 1)[i : i + 2]
        features.append(
            feature(
                "liftGap",
                sh.LineString(inverse(segment)),
                kind="pitch",
                degrees=round(float(slopes[i]), 2),
            )
        )
    gap = clearance(card, line, poly, crs, features, pin) if reason == "clearance" else None
    return dict(
        source=source,
        profiles=len(pairs),
        bottoms=len(best),
        step_m=round(step, 2),
        pitch_margin=round(max(0.0, slopes.max() - lift.TBAR_MAX_PITCH), 2),
        reversal=round(max(0.0, -slopes.min()), 2),
        cross_margin=round(max(0, info["cross_deg"] - lift.TBAR_MAX_CROSS), 2),
        gap=gap,
        **{k: info[k] for k in ("reason", "length_m", "gain_m", "avg_deg", "max_deg", "cross_deg")}
    )


def build():
    currency = inputs.cached_payload(inputs.FLOOR_CURRENCY)
    require(
        {r["id"] for r in currency["sites"] if r["G02-22"]["verdict"] == "pass"} == set(IDS),
        "snow shortlist changed",
    )
    cards = {r["id"]: r for r in inputs.cached_payload(inputs.DECISIONS)["cards"]}
    flags = {pid: (v, row["chiban_source"].split()[-1]) for pid, row, v in deck.flag_rows()}
    batch_rows = inputs.cached_payload(inputs.BATCH)["plots"]
    sites, files = {}, {}
    for pid in IDS:
        card = cards[pid]
        if pid in flags:
            ref, pin = flags[pid]
        else:
            ref, pin = batch_rows[pid], None
        g = sh.geometry.shape(card["map"]["base"])
        crs = core.local_crs(g)
        src = lidar.surface(g)
        require(src[2] == 1 and src[4] == ref.get("dem", ref.get("dem1a_sha256")), "DEM1A drift")
        features = []
        paths, grid, dst = routes(card, g, src, crs, features)
        require(abs(paths["m0_m"] - ref.get("return_single_3m", paths["m0_m"])) < 0.0001, "grid drift")
        line = field(card, g, crs, grid, dst, ref, pin, features)
        sites[pid] = dict(dem1a=src[4], routes=paths, lift=line)
        files[pid] = dict(type="FeatureCollection", features=features)
        print(
            pid,
            paths["m0_m"],
            paths["natural"]["vertical"],
            line["bottoms"],
            line["reason"] or "fits",
            flush=True,
        )
    return dict(_inputs=stamps(), sites=sites), files


def encode(data):
    return json.dumps(data, ensure_ascii=False, separators=(",", ":"), allow_nan=False) + "\n"


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--sites", default=",".join(IDS))
    args = parser.parse_args()
    if set(args.sites.split(",")) != set(IDS):
        parser.error("build all five sites together")
    report, files = build()
    FOLDER.mkdir(exist_ok=True)
    for key, data in files.items():
        (FOLDER / (key + ".geojson")).write_text(encode(data))
    SUMMARY.write_text(encode(report))
