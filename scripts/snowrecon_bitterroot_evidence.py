"""Bitterroot diagnostic companion. Run with the Bitterroot external DEM cache directory."""

import json
import sys
from pathlib import Path

import numpy as np
from pyogrio.raw import read
from pyproj import Transformer
from rasterio.features import geometry_mask
from rasterio.windows import from_bounds
from scipy.ndimage import binary_dilation
from scipy.sparse.csgraph import dijkstra
import shapely as sh
from shapely.ops import transform

if __package__:
    from . import snowrecon_bitterroot as br, snowrecon_us_gates as us
    from .snowrecon_routes import grade_graph
    from .snowrecon_terrain import steep_runs
else:
    import snowrecon_bitterroot as br, snowrecon_us_gates as us
    from snowrecon_routes import grade_graph
    from snowrecon_terrain import steep_runs

ROOT = Path(__file__).resolve().parents[1] / "docs/bitterroot"
PAD = "https://www.sciencebase.gov/catalog/file/get/652d4f80d34e44db0e2ee45c?f=__disk__35%2F56%2F75%2F3556758d9b72252542ceda0b5ec6bace2a8ee917"


def fee_land():
    archive = br.fetch("PADUS4_0_State_MT_GDB.zip", PAD)
    if us.file_digest(archive) != "6c7040d89474d609dd3368e83347c870529b24db29d329516d9410776b98ecf0":
        raise ValueError("Unexpected PAD-US 4.0 Montana archive")
    meta, _, geometry, _ = read(
        f"/vsizip/{archive}/PADUS4_0_StateMT.gdb",
        layer="PADUS4_0Fee_State_MT",
        columns=["Unit_Nm", "Own_Name"],
        where="Own_Name='USFS' AND Unit_Nm='Bitterroot National Forest'",
    )
    if len(geometry) != 2:
        raise ValueError("Expected two USFS fee features")
    project = Transformer.from_crs(meta["crs"], br.UTM, always_xy=True).transform
    return [transform(project, sh.from_wkb(g)).buffer(0) for g in geometry]


def pixels(geoms, shape, grid, touched=False):
    return geometry_mask(geoms, shape, grid, all_touched=touched, invert=True)


def eligible(fee, wilderness, closed, shape, grid):
    mask = pixels(fee, shape, grid)
    # Reject even partial intersections with mapped exclusions.
    if wilderness or closed:
        # Reserve a one-cell halo so slope and D8 descent never sample those heights.
        mask &= ~binary_dilation(
            pixels(wilderness + closed, shape, grid, True), structure=np.ones((3, 3), bool)
        )
    return mask


def returns(z, mid, edge, floor):
    """Propagate the lowest reachable contact uphill by strict D8 ascent."""
    low = np.where(mid & edge, z, np.inf)
    front = np.flatnonzero(np.isfinite(low))
    w = z.shape[1]
    # Caller leaves an empty border. No wrap or diagonal jump over a masked cell.
    while front.size:
        changed = []
        for dy, dx in ((0, 1), (0, -1), (1, 0), (-1, 0), (1, 1), (1, -1), (-1, 1), (-1, -1)):
            target = front + dy * w + dx
            ok = mid.flat[target] & (z.flat[target] > z.flat[front]) & (low.flat[target] > low.flat[front])
            if dy and dx:
                ok &= mid.flat[front + dy * w] & mid.flat[front + dx]
            low.flat[target[ok]] = low.flat[front[ok]]
            changed.append(target[ok])
        front = np.unique(np.concatenate(changed))
    drop = z - low
    return float(drop.max(initial=0)), float(drop[z >= floor].max(initial=0))


def corridor(z, mask, edge, ski, limit):
    if not edge.any() or not ski.any():
        return None
    graph, ids = grade_graph(np.where(mask, z, np.nan), 10, limit)
    # Disallow diagonal shortcuts across an excluded corner.
    edges = graph.tocoo()
    a, b = edges.row, edges.col
    w = z.shape[1]
    diagonal = (b - a != 1) & (b - a != w)
    i = np.flatnonzero(diagonal)
    edges.data[i[~(mask.flat[a[i] + w] & mask.flat[b[i] - w])]] = 0
    edges.eliminate_zeros()
    distance = dijkstra(edges.tocsr(), directed=False, indices=ids[edge], min_only=True)
    best = distance[ids[ski]].min()
    return float(best) if np.isfinite(best) else None


def measure(z, mask, parcel, h):
    mask = mask & ~parcel
    mask[[0, -1], :] = False
    mask[:, [0, -1]] = False
    if not mask.any() or np.ptp(z[mask]) == 0:
        raise ValueError("Missing or flat public DEM")
    edge = mask & binary_dilation(parcel)
    slope = np.degrees(np.arctan(np.hypot(*np.gradient(z, 10))))
    stats = us.above_floor((z, mask, slope, 100), {"floor_m": h})
    steep, _ = steep_runs(z, mask & (slope > 35), 10)
    ret, snow_ret = returns(z, mask & (slope >= 15) & (slope <= 25), edge, h)
    ski = mask & (z >= h) & (slope >= 15) & (slope <= 35)
    return dict(
        public_vert_above_floor_m=stats["vert_above_floor_m"],
        public_ski_ac_above_floor=stats["ski_ac_above_floor"],
        public_steep_max_run_m=float(steep),
        public_return_m=ret,
        public_return_from_above_floor_m=snow_ret,
        cat_m=corridor(z, mask, edge, ski, 25),
        tracked_m=corridor(z, mask, edge, ski, 15),
    )


def elevation():
    # The easternmost 3 km buffers extend beyond the original two-tile crop.
    tiles = [
        br.fetch(name + ".tif", br.AWS + tile + "/USGS_13_" + tile + ".tif")
        for name, tile in (("46", "n46w115"), ("47", "n47w115"), ("46east", "n46w114"))
    ]
    arr, affine = br.merge(tiles, bounds=(-114.5, 45.65, -113.95, 46.7))
    z, grid = br.reproject(
        arr[0],
        src_transform=affine,
        src_crs=4269,
        src_nodata=-999999,
        dst_crs=br.UTM,
        dst_resolution=10,
        dst_nodata=np.nan,
        resampling=br.Resampling.bilinear,
    )
    return z.squeeze(), grid


def terrain(cards):
    dem, grid = elevation()
    wild = [br.projected(f) for f in br.wilderness()]
    if not wild:
        raise ValueError("Missing wilderness")
    land = eligible(fee_land(), wild, [], dem.shape, grid)
    for key, card in cards.items():
        if "base_usfs" not in card:
            continue
        g = br.projected({"geometry": json.loads((ROOT / f"{key}.json").read_bytes())["plot"]})
        area = g.buffer(3000, quad_segs=64)
        window = from_bounds(*area.buffer(30).bounds, grid)
        sl = window.toslices()
        # Align the mask transform with the integer DEM slice.
        local = grid * grid.translation(sl[1].start, sl[0].start)
        z = dem[sl]
        mask = land[sl] & pixels([area], z.shape, local)
        if mask[[0, -1]].any() or mask[:, [0, -1]].any():
            raise ValueError("Clipped search")
        h = card["east_100"]["floor_m"]
        stats = measure(z, mask, pixels([g], z.shape, local), h)
        card["base_usfs"] = dict(
            tier="base-usfs",
            passed=False,
            osv_status="unknown",
            wilderness_m=min(g.distance(w) for w in wild),
            **stats,
        )
        print(key, stats, flush=True)


def diagnostic(fit):
    return dict(diagnostic=True, **{k: fit[k] for k in ("n", "r2", "floor_m", "se_m")})


def east_fit(lat, lon, radius):
    """Plan A's fixed reference meridian, distinct from the shared ridge polyline."""
    stations = us.floor(lat, lon, radius)["stations"]
    return us.fitted(
        [s for s in stations if s["id"].split(":")[1] == "MT" and us.inventory()[s["id"]][2][1] > -114.42]
    )


def fits(rows):
    cards = {}
    for r in rows:
        point = r["lat"], r["lon"]
        ladder = us.station_ladder(*point, "MT", "bitterroot")
        card = dict(
            floor_evidence={name: diagnostic(fit) for name, fit in ladder.items()},
            east_100=diagnostic(east_fit(*point, 100)),
        )
        if r["usfs"] <= 1:
            card["base_usfs"] = None
        cards["BR-" + "-".join(r["ids"])] = card
    u = np.mean([(r["lat"], r["lon"]) for r in rows if r["calibration"]["tier"] == "unverified"], axis=0)
    references = dict(
        ward={str(d): diagnostic(us.floor(46.25, -114.23, d)) for d in (60, 80, 100)},
        unverified_centroid={str(d): diagnostic(east_fit(*u, d)) for d in (80, 100)},
    )
    return dict(cards=cards, references=references)


def counts(cards):
    bases = [c["base_usfs"] for c in cards.values() if "base_usfs" in c]
    vertical = [b for b in bases if b["public_vert_above_floor_m"] >= us.CFG["minimum_vertical_m"]]
    returning = [b for b in vertical if b["public_return_m"] >= us.CFG["minimum_return_m"]]
    snow = [b for b in returning if b["public_return_from_above_floor_m"] >= us.CFG["minimum_return_m"]]

    def connected(rows):
        return sum(b["cat_m"] is not None or b["tracked_m"] is not None for b in rows)

    return dict(
        adjoining=len(bases),
        vertical=len(vertical),
        return_to_base=len(returning),
        corridor=connected(returning),
        return_from_above=len(snow),
        corridor_with_return_from_above=connected(snow),
    )


def publish(data):
    data["counts"] = counts(data["cards"])
    data["sha256"] = {
        name: us.file_digest(br.CACHE / name)
        for name in ("46.tif", "47.tif", "46east.tif", "selway", "PADUS4_0_State_MT_GDB.zip")
    }
    path = ROOT / "evidence/index.json"
    path.parent.mkdir(exist_ok=True)
    path.write_text(json.dumps(data, allow_nan=False, separators=(",", ":")) + "\n")
    print(data["counts"])


if __name__ == "__main__":
    br.CACHE = Path(sys.argv[1]).resolve()
    br.CACHE.mkdir(exist_ok=True, parents=True)
    if not hasattr(us, "station_ladder"):
        sys.exit("Use the snowrecon/usa-snow-evidence-ladder gates module at 2c96e827 or later")
    data = fits(json.loads((ROOT / "index.json").read_bytes())["rows"])
    terrain(data["cards"])
    publish(data)
