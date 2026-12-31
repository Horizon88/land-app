"""SEARCH-GATE-2. Coordinates in metres. Grid hints never enter the route graph."""

from functools import lru_cache
import json
import numpy as np
import snowrecon_ak_snowfit as ak
import shapely as sh
from shapely.ops import transform
from pyproj import Geod
from scipy.sparse import csr_matrix
from scipy.sparse.csgraph import dijkstra
import snowrecon_us_gates as us
import snowrecon_r2_route_detail as rt
from snowrecon_rank_mt53 import fit as footprint_fit
from snowrecon_owner_blocks import groups

EXCLUDED = "not a lead: resort or club land"


def floor_status(f):
    r = f["r2"]
    if f["n"] >= 6 and r is not None and r >= 0.4 and f.get("floor_m") is not None:
        return "qualified"
    if f["n"] == 5 or (r is not None and 0.38 <= r < 0.4):
        return "floor_near_miss"
    return "no_R0_floor"


@lru_cache(None)
def _ak_inventory():
    # us.inventory filters by the lower-48 state list. Join the separately
    # reviewed AK observations by station triplet, preserving their fit order.
    base = json.loads(ak.OUT.read_text())
    observations = json.loads(
        ak.OUT.with_name("snowrecon_us_ak_snowfit_2.json").read_text()
    )
    locations = {s["id"]: s for s in base["stations"]}
    return [
        {**locations[s["id"]], **s}
        for s in observations["stations"]
        if s["eligible"] and s["source"] == "ghcn" and s["ghcn_id"].startswith("USS")
    ]


def site_fit(geometry):
    """Use each final clipped WGS84 footprint, never a parent or grid fit."""
    point = geometry.centroid
    if point.y > 50:  # Alaska is the only US state north of 50°.
        stations = _ak_inventory()
        # Same WGS84 distance and radius as the Alaska inventory, after
        # transforming the usable EPSG:3338 footprint to WGS84.
        f = ak.local(stations, point.y, point.x)
        ids = {s["id"]: s["ghcn_id"] for s in stations}
        return dict(
            lat=point.y,
            lon=point.x,
            n=f["n"],
            stations=[dict(id=i, ghcn=ids[i]) for i in f["stations"]],
            r2=f["r2"],
            floor_m=f["floor_m"],
            status=floor_status(f),
        )
    f = footprint_fit(geometry)
    return dict(f, status=floor_status(f))


def search_hint(grid, project):
    """S1 scheduling extent. Return the 1 km S2 halo too. No state clipping."""
    step = grid["spacing_m"]
    cells, near, stations = [], [], set()
    for i, j, k in grid["nodes"]:
        f = grid["fits"][k]
        p = sh.box(
            (i - 0.5) * step, (j - 0.5) * step, (i + 0.5) * step, (j + 0.5) * step
        )
        if f["n"] >= 6 and (f["r2"] or 0) >= 0.4:
            cells.append(p)
            if f["floor_m"] is not None:
                stations.update(f["stations"])
        if f["n"] == 5 or 0.38 <= (f["r2"] or 0) <= 0.42:
            near.append(p)
    az = np.arange(360.0)
    geod = Geod(ellps="WGS84")
    circles = []
    for key in sorted(stations):
        s = grid["stations"][key]
        x, y, _ = geod.fwd(
            np.full_like(az, s["lon"]),
            np.full_like(az, s["lat"]),
            az,
            np.full_like(az, 60000 + step),
        )
        circles.append(transform(project, sh.Polygon(np.column_stack([x, y]))))
    area = sh.union_all(
        [sh.union_all(cells), sh.union_all(near).buffer(step), *circles]
    )
    return area, area.buffer(1000)


def ratios(rows, benchmark):
    ratios = [v["lidar_m"] / v["proxy_m"] for v in rows if v["proxy_m"] > 0]
    assert len(ratios) >= 8
    p90 = float(np.percentile(ratios, 90))
    return dict(
        n=len(ratios),
        median=float(np.median(ratios)),
        empirical_p90=p90,
        p90=max(p90, 150 / benchmark),
    )


def shortlist(drop, cal):
    return dict(
        keep=drop * cal["p90"] >= 150, rank_m=drop * cal["median"], triage_only=True
    )


def paths(z, t, *, footprint=None, min_drop=0):
    """S2. One maximum drop per origin, directed D8 edges at 15–25 degrees.
    Optional footprint is a private layout for matched controls only.
    Finite DEM boundary includes the halo. No floor or hint argument.
    """
    mask = np.isfinite(z)
    if footprint is not None:
        mask &= rt.geometry_mask([footprint], z.shape, t, invert=True)
    else:
        footprint = sh.box(t.c, t.f + t.e * z.shape[0], t.c + t.a * z.shape[1], t.f)
    mask[[0, -1], :] = False
    mask[:, [0, -1]] = False
    a, b, length, grade = rt.links(z, mask, footprint, t)
    ok = (abs(grade) >= 15) & (abs(grade) <= 25)
    if not ok.any():
        return
    low = np.where(grade[ok] > 0, a[ok], b[ok])
    high = np.where(grade[ok] > 0, b[ok], a[ok])
    seeds = np.setdiff1d(low, high)
    levels, idx = np.unique(z.flat[seeds], return_inverse=True)
    step = (length[ok].max() + 1) * z.size
    graph = csr_matrix(
        (
            np.r_[length[ok], idx * step],
            (np.r_[low, np.full(len(seeds), z.size)], np.r_[high, seeds]),
        ),
        shape=(z.size + 1, z.size + 1),
    )
    dist, prev = dijkstra(graph, indices=z.size, return_predecessors=True)
    nodes = np.unique(high)
    drops = z.flat[nodes] - levels[(dist[nodes] // step).astype(int)]
    for j in np.argsort(-drops, kind="stable"):
        if drops[j] < min_drop:
            break
        line = rt.follow(prev, nodes[j])[:-1]
        yield dict(
            drop_m=float(drops[j]),
            top_m=float(z.flat[line[0]]),
            bottom_m=float(z.flat[line[-1]]),
            cells=line,
        )


def upper(z, t, top, floor, provisional=False):
    """S3. Flood strictly uphill inside 500 m. Measure consecutive 25–45° rise."""
    y, x = divmod(int(top), z.shape[1])
    radius = int(500 / t.a)
    y0, x0 = max(0, y - radius), max(0, x - radius)
    sub = z[y0 : y + radius + 1, x0 : x + radius + 1]
    yy, xx = np.ogrid[: sub.shape[0], : sub.shape[1]]
    inside = ((yy + y0 - y) ** 2 + (xx + x0 - x) ** 2) * t.a**2 <= 500**2
    rise = np.full(sub.shape, -np.inf)
    rise[y - y0, x - x0] = 0
    ids = np.flatnonzero(inside & np.isfinite(sub))
    for i in ids[np.argsort(sub.flat[ids])]:
        if not np.isfinite(rise.flat[i]):
            continue
        iy, ix = divmod(int(i), sub.shape[1])
        for dy, dx in (
            (0, 1),
            (1, 0),
            (0, -1),
            (-1, 0),
            (1, 1),
            (1, -1),
            (-1, 1),
            (-1, -1),
        ):
            j, k = iy + dy, ix + dx
            if not (0 <= j < sub.shape[0] and 0 <= k < sub.shape[1] and inside[j, k]):
                continue
            h = sub[j, k] - sub.flat[i]
            if not h > 0 or not np.isfinite(h):
                continue
            grade = h / (t.a * (2**0.5 if dx and dy else 1))
            rise[j, k] = max(
                rise[j, k],
                rise.flat[i] + h if 0.4663076581549986 <= grade <= 1 else 0.0,
            )
    highest = float(sub[np.isfinite(rise)].max())
    steep = float(rise.max())
    return dict(
        high_m=highest,
        upper_m=steep,
        above_floor_m=highest - floor if floor is not None else None,
        floor_provisional=provisional,
        keep=steep >= 50 and (floor is None or highest - floor >= 150),
    )


def same_owner(graph, blocks, roots):
    adj = {
        i: {j for j in neighbors if blocks[i] and blocks[i] == blocks[j]}
        for i, neighbors in graph.items()
    }
    return sorted(groups(adj, roots), key=lambda ids: (len(ids), ids))


def land_status(
    *,
    inside=False,
    affiliated=False,
    subdivision=False,
    near=False,
    irs_category=None,
    verified=False
):
    if inside or affiliated or subdivision:
        return EXCLUDED
    if near or irs_category == "ski_or_club":
        return "operating land review"
    return "clear" if verified else "unresolved"


def sort_key(v):
    return (v["land"] == EXCLUDED, -(v["rank_m"] or 0))


def steep_discretion(row, cat_clear, descent_clear, discretion_with_steep_review=False):
    """Optional terrain comparison. Site eligibility remains in decision()."""
    if (
        discretion_with_steep_review
        and row["steep_sustained"]
        and cat_clear
        and descent_clear
        and row["transport"]
    ):
        # Compare only. Preserve all original gates and the exact margin.
        reviewed = us.evaluate(dict(row, steep_sustained=False))
        return reviewed["tier"] == "discretion"
    return False


def decision(
    row,
    fit,
    *,
    native_verified,
    lots,
    cat_clear,
    descent_clear,
    land,
    discretion_with_steep_review=False
):
    """S4–6. No alternate scoring or changes to the shared gates."""
    if land == EXCLUDED:
        return land
    if floor_status(fit) != "qualified":
        return floor_status(fit)
    if not native_verified:
        return "pending_lidar"
    if not lots or any(
        not layers or any(max(v["width_m"], v["depth_m"]) > 5 for v in layers.values())
        for layers in lots
    ):
        return "boundary review"
    result = us.evaluate(row)
    if (
        set(k for k, g in result["gates"].items() if not g["pass"]) == {"steep"}
        and cat_clear
        and descent_clear
    ):
        return "steep terrain review"
    if steep_discretion(row, cat_clear, descent_clear, discretion_with_steep_review):
        return "discretion_with_steep_review"
    if result["tier"] == "pass" and not (
        cat_clear and descent_clear and land == "clear"
    ):
        return "review"
    return result["tier"]
