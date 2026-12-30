"""Pierce follow-up and independent Utah alternative DEM controls."""

import hashlib, sys
from itertools import combinations
from unittest.mock import patch
import io, requests, zipfile
from rasterio.warp import reproject, Resampling
from snowrecon_lidar_blocks_wywaut import UGRC
from snowrecon_terrain import steep_runs
from pyproj import Transformer

import shapely as sh
from shapely.ops import transform
import snowrecon_fs_edge_corners as e
from snowrecon_fs_edge_corners import read, save, guard, ROOT, xy, west, np, rio
import snowrecon_fs_edge_ornvut as d

W = ROOT / ".west/wanfollow"
WA = e.OUT / "wa-north.json"
OUT = ROOT / "data/snowrecon_us_wa_north_follow.json"
UT = ROOT / "data/snowrecon_us_ut_ugrc_gate.json"
CLAIMS = ROOT / "data/snowrecon_us_lidar_claims.json"
UID = "FSE-309-WA-180C68A6D254C193"


def claimed(r):
    key = "+".join(sorted(k.split(":")[-1] for k in r["lots"]))
    claims = read(CLAIMS)
    assert claims[key]["id"] == r["snowrecon_id"]
    assert not any(
        set(other.split("+")) & set(key.split("+")) for other in claims if other != key
    )


def pierce():
    guard()
    r = read(WA)["rows"][0]
    claimed(r)
    assert r["snowrecon_id"] == UID
    lots = {
        k: transform(xy, sh.geometry.shape(g))
        for k, g in zip(r["lots"], r["parcel_shapes"])
    }
    save(W / "wa" / "309.land", [dict(shape=g.wkb_hex) for g in lots.values()])
    e.ground()
    e.mosaics.cache_clear()
    with patch.object(e, "counties", d.counties):
        props = {k: (g, e.distance(g)) for k, g in lots.items()}
    graph = e.ob.edges(
        {k: sh.geometry.shape(g) for k, g in zip(r["lots"], r["parcel_shapes"])}
    )
    connected = set(e.ob.groups(graph))
    results = []
    for n in [1, 2, 3]:
        for keys in combinations(sorted(lots), n):
            if keys not in connected:
                results.append(dict(lots=keys, reason="disconnected"))
                continue
            v = e.site("wa", dict(cell=309, floor_m=r["floor_m"]), keys, props)
            fields = (
                "lots",
                "road_m",
                "vertical_m",
                "return_m",
                "tier",
                "binding_gate",
                "margin",
                "relief_m",
                "value",
            )
            results.append({k: v[k] for k in fields if k in v})
            print(keys, v["tier"], v.get("return_m"), flush=True)
    save(W / "subsets", results)
    save(W / "sites" / (UID + ".json"), r)
    e.lidar(lambda: [[r]])
    e.retry_gaps()
    source = read(W / (UID + ".source"))
    if "reason" not in source:
        e.process(lambda: [[r]])
    result = W / (UID + ".result")
    if result.exists():
        verdict = read(result)
        status = verdict.get("check", {}).get("status", "fails_on_lidar")
        proposed = verdict["tier"]
    else:
        status = "pending_retry"
        proposed = "pending_lidar"
        verdict = dict(
            reason=source["reason"],
            host=source["host"],
            missing_cells=source.get("retry", {}).get("missing_cells", {}).get(UID),
        )
    save(
        OUT,
        dict(
            site=UID,
            lots=r["lots"],
            owner_type="unknown",
            basis=d.NO,
            source=source,
            lidar_class=status,
            proposed_tier=proposed,
            verdict=verdict,
            subsets_10m=results,
            meter=read(W / "meter"),
        ),
    )
    print(status, proposed)


BASE = "https://storage.googleapis.com/state-of-utah-sgid-downloads/lidar/usfs-r4-2023/DEMs/"
LIMIT = 5.0


def meter():
    guard()
    m = e.Meter()
    vars(m).update(read(W / "meter"))
    return m


def archive(url, m):
    path = W / url.split("/")[-1]
    if path.exists():
        return path.read_bytes()
    with requests.get(url, stream=True, timeout=60) as res:
        res.raise_for_status()
        n = int(res.headers["Content-Length"])
        m.charge(n)
        save(W / "meter", vars(m))
        data = res.content
        assert len(data) == n
        return data


def sample(z, t, p, line, crs):
    slope = np.degrees(np.arctan(np.hypot(*np.gradient(z, t.a))))
    mask = e.geometry_mask([p], z.shape, t, invert=True)
    if not np.isfinite(slope[mask]).all():
        raise ValueError("incomplete grid")
    run, _ = steep_runs(z, mask & (slope > 35), t.a)
    coords = transform(
        Transformer.from_crs(4326, crs, always_xy=True).transform, sh.LineString(line)
    )
    a, b = rio.transform.rowcol(t, *np.asarray(coords.coords).T)
    h = z[a, b].astype(float)
    dist = np.hypot(np.diff(a), np.diff(b)) * t.a
    angles = np.degrees(np.arctan(-np.diff(h) / dist))
    band = (slope[a, b] >= 15) & (slope[a, b] <= 25)
    valid = band[:-1] & band[1:] & (angles >= 15) & (angles <= 25)
    return dict(
        return_length_m=float(dist[valid].sum()),
        line_length_m=float(dist.sum()),
        vertical_m=float(h[0] - h[-1]),
        steep_max_run_m=float(run),
    )


# Terrain-only controls. The window is inset from the tile edge so both DEMs
# support slope gradients without filling missing elevations.
TILES = ["1501_1740", "1274_2040", "1272_2053", "1258_2037", "1274_2036", "1273_2034"]


def control(tile, m):
    params = dict(
        where=f"PATH='{BASE}' AND TILE='{tile}'",
        outSR=4326,
        outFields="PATH,TILE,EXT",
        f="geojson",
    )
    (feature,) = requests.get(UGRC + "/query", params=params, timeout=40).json()[
        "features"
    ]
    center = sh.geometry.shape(feature["geometry"]).centroid
    crs = 32612
    point = transform(Transformer.from_crs(4326, crs, always_xy=True).transform, center)
    p = point.buffer(300).envelope
    inv = Transformer.from_crs(crs, 4326, always_xy=True).transform
    r = dict(
        lon=center.x, lat=center.y, geometry=sh.geometry.mapping(transform(inv, p))
    )
    urls = west.prior.catalog(r, m)
    if not urls:
        return dict(id=tile, reason="no 3DEP products")
    info = {}
    with west.prior.gateway(m) as register:
        grid = west.prior.surface(
            r, urls, register, info, buffer_m=24, private_only=True
        )
    if isinstance(grid, str):
        return dict(id=tile, reason=grid, reference=info)
    z, t = grid
    z = z.astype(float)
    mask = e.geometry_mask([p], z.shape, t, invert=True)
    slope = np.degrees(np.arctan(np.hypot(*np.gradient(z, t.a))))
    path = west.rt.descent(west.rt.links(z, mask, p, t), z, slope, float(z[mask].min()))
    if len(path) < 2:
        return dict(id=tile, reason="no qualifying return", reference=info)
    line = west.rt.describe(path, z, t, p, inv)["polyline"]
    ref = sample(z, t, p, line, crs)
    assert abs(ref["return_length_m"] - ref["line_length_m"]) < 1e-6
    url = BASE + tile + ".zip"
    data = archive(url, m)
    alt = np.full_like(z, np.nan)
    with zipfile.ZipFile(io.BytesIO(data)) as zipf:
        (name,) = [k for k in zipf.namelist() if k.lower().endswith(".tif")]
        with rio.MemoryFile(zipf.read(name)) as file, file.open() as ds:
            assert ds.tags(ns="IMAGE_STRUCTURE").get("LAYOUT") == "COG"
            record = dict(
                url=url,
                sha256=hashlib.sha256(data).hexdigest(),
                tile=name,
                resolution_m=ds.res[0],
            )
            reproject(
                rio.band(ds, 1),
                alt,
                dst_transform=t,
                dst_crs=crs,
                dst_nodata=np.nan,
                resampling=Resampling.bilinear,
            )
    result = dict(
        id=tile,
        product="USFS R4 2023",
        archive=record,
        reference=info,
        lon=center.x,
        lat=center.y,
        side_m=600,
        polyline=line,
        usgs=ref,
    )
    if not np.isfinite(alt[mask]).all():
        return dict(result, reason="partial state coverage")
    state = sample(alt, t, p, line, crs)
    return dict(
        result,
        ugrc=state,
        absolute_difference_m={
            k: abs(state[k] - ref[k]) for k in ("return_length_m", "steep_max_run_m")
        },
    )


def accepts(rows):
    return (
        len({r["id"] for r in rows}) >= 3
        and len({(r["lon"], r["lat"]) for r in rows}) >= 3
        and all(
            all(
                abs(r["usgs"][k] - r["ugrc"][k]) <= LIMIT
                for k in ("return_length_m", "steep_max_run_m")
            )
            for r in rows
        )
    )


def compare():
    m = meter()
    rows = []
    skipped = []
    for tile in TILES:
        path = W / (tile + ".control")
        try:
            if not path.exists():
                save(path, control(tile, m))
            row = read(path)
            print(tile, row.get("reason", row.get("absolute_difference_m")), flush=True)
            (skipped if "reason" in row else rows).append(row)
        finally:
            save(W / "meter", vars(m))
    save(
        UT,
        dict(
            index=UGRC,
            controls=rows,
            skipped=skipped,
            accepted=accepts(rows),
            meter=dict(vars(m), limit=e.LIMIT),
        ),
    )


def subsets():
    """Reuse the parent COG window. Test each promising footprint separately."""
    card = read(WA)["rows"][0]
    claimed(card)
    audit = read(OUT)
    source = read(W / (UID + ".source"))
    if source.get("reason") != "incomplete coverage":
        raise ValueError("Review changed Pierce coverage before publishing")
    items = {}
    for path in (W / "sites").glob("*.json"):
        v = read(path)
        if v["tier"] == "steep_review":
            assert set(v["lots"]) <= set(card["lots"])
            items[tuple(v["lots"])] = v
    source["layouts"] = [UID] + sorted(v["snowrecon_id"] for v in items.values())
    source.pop("retry", None)
    save(W / (UID + ".source"), source)
    e.retry_gaps()
    source = read(W / (UID + ".source"))
    gaps = source["retry"]["missing_cells"]
    for row in audit["subsets_10m"]:
        if "reason" in row:
            continue
        row["return_margin_m"] = (
            row["return_m"] - e.us.CFG["minimum_return_m"]
            if "return_m" in row
            else None
        )
        if row["tier"] != "steep_review":
            continue
        v = items[tuple(row["lots"])]
        m = v["metrics"]
        assert gaps[v["snowrecon_id"]] > 0
        row.update(
            id=v["snowrecon_id"],
            missing_cells=gaps[v["snowrecon_id"]],
            proposed_tier="pending_lidar",
            penalty_points=v["check"]["penalty_points"],
            metrics={
                key: m[key]
                for key in (
                    "cat",
                    "tracked",
                    "return_line",
                    "private_road",
                    "cat_steep_cells",
                    "return_steep_cells",
                    "steep_max_run_m",
                    "days",
                    "reachable_ski_ac",
                )
            },
        )
    audit.update(
        subset_retry=source["retry"],
        meter=read(W / "meter"),
        due_diligence="not_checked: incomplete lidar, no confirmed layout",
    )
    save(OUT, audit)
    best = min(items.values(), key=lambda v: (len(v["lots"]), -v["return_m"]))
    assert card["tier"] == "pending_lidar" and not card["passed"]
    card["lidar_followup"] = (
        f"Retry incomplete · 10 m only. Best two-lot return {best['return_m']} m on {' + '.join(k.split(':')[-1] for k in best['lots'])}. Two pairs and two triples need lidar. Five-lot measurements below."
    )
    save(WA, dict(rows=[card]))


def eligible(controls, site, claims):
    """Enforce both the calibration and parcel reservation before a site read."""
    if not accepts(controls):
        return False
    reserved = {pid for key in claims for pid in key.split("+")}
    return (
        not reserved.intersection(site["measured_lots"])
        and BASE in site["alternative_index"]["paths"]
    )


def inventory():
    sites = read(ROOT / "data/snowrecon_us_lidar_blocks_wywaut.json")["sites"]
    pending = [
        v
        for v in sites.values()
        if v["state"] == "UT"
        and (
            v.get("alt_lidar_available")
            or v["lidar_check"]["status"] == "pending_lidar"
        )
    ]
    forest = read(ROOT / "data/snowrecon_us_lidar_fsedge_ut.json")["rows"]
    assert not any(
        v.get("alt_lidar_available") or v["proposed_tier"] == "pending_lidar"
        for v in forest
    )
    claims = read(CLAIMS)
    gate = read(UT)
    rows = []
    for site in sorted(pending, key=lambda s: len(s["measured_lots"])):
        holders = [
            v
            for k, v in claims.items()
            if set(k.split("+")) & set(site["measured_lots"])
        ]
        if eligible(gate["controls"], site, claims):
            raise RuntimeError("New eligible site requires a claim and measurement")
        rows.append(
            dict(
                id=site["measured_id"],
                lots=site["measured_lots"],
                layouts=len(site["members"]),
                owner_type="unknown",
                indexed_products=site["alternative_index"]["paths"],
                claims=holders,
                reason="existing claim" if holders else "no validated product",
                proposed_tier="pending_lidar",
            )
        )
    gate.update(
        scope=BASE,
        threshold_m=LIMIT,
        sites=rows,
        forest_edge_pending=0,
        measured_sites=[],
        meter=dict(read(W / "meter"), limit=e.LIMIT),
    )
    save(UT, gate)


if __name__ == "__main__":
    W.mkdir(exist_ok=True, parents=True)
    e.W = W
    for cmd in sys.argv[1:]:
        {
            "pierce": pierce,
            "compare": compare,
            "subsets": subsets,
            "inventory": inventory,
        }[cmd]()
