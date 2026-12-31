"""Terrain-first calibration only. No parcel requests or regional screening."""

import subprocess
from statistics import median
import numpy as np
import rasterio
from rasterio.features import geometry_mask
from rasterio.warp import reproject, Resampling
from affine import Affine
import shapely as sh
from shapely.ops import transform
from snowrecon_inholdings70 import DOC, OUT, edge, read, save, n

BASE = DOC.parent
REPORT = BASE / "return73/calibration.json"
TRIO = ("40111708101010000", "40111705101010000", "40111707101010000")


def controls():
    # Every distinct singleton with a positive proxy outside the operating holds.
    lidar = read(DOC / "cards.json")["layouts"]
    coarse = read(BASE / "return71/returns.json")["layouts"]
    native = read(OUT / "footprints.json")
    ranked = read(OUT.parent / "snowrecon_us_return71/footprints.json")
    rows = []
    for k, v in lidar.items():
        if len(v["lots"]) != 1 or v["status"] != "affiliation unresolved":
            continue
        key = v["state"] + "-" + v["objects"][0]
        r = coarse[key]
        if not r["proxy_m"]:
            continue
        assert r["lots"] == v["lots"] and sh.geometry.shape(native[k]).equals(
            sh.geometry.shape(ranked[key])
        )
        assert r["fit"]["floor_m"] == v["lidar"]["fit"]["floor_m"] <= r["end_m"]
        y = v["lidar"]["return_m"]
        rows.append(
            dict(
                id=k,
                comparison=key,
                lot=v["lots"][0],
                floor_m=r["fit"]["floor_m"],
                proxy_m=r["proxy_m"],
                lidar_m=y,
                ratio=y / r["proxy_m"],
                getting_there_km=v["getting_there_km"],
            )
        )
    assert len(rows) == 5
    return rows


def free():
    size = (
        int(
            subprocess.check_output(["df", "-k", str(BASE)]).splitlines()[-1].split()[3]
        )
        * 1024
    )
    assert size >= 5 * 2**30
    return size


def maximum_drop(edges, z):
    """Exact maximum over all downhill D8 pitch-band paths, any base."""
    a, b, _, grade = edges
    keep = (abs(grade) >= 15) & (abs(grade) <= 25)
    higher = np.where(grade[keep] > 0, b[keep], a[keep])
    lower = np.where(grade[keep] > 0, a[keep], b[keep])
    source = np.arange(z.size)
    for idx in np.argsort(-z.flat[higher]):
        i, j = higher[idx], lower[idx]
        if z.flat[source[i]] > z.flat[source[j]]:
            source[j] = source[i]
    if not len(lower):
        return 0.0, None
    drops = z.flat[source[lower]] - z.flat[lower]
    k = int(drops.argmax())
    return float(drops[k]), float(z.flat[lower[k]])


def calibration():
    sg = read(BASE / "sweetgrass/sweetgrass.json")
    ref = sg["rows"]["base-north-west"]
    assert tuple(ref["parcels"]) == TRIO
    line = sh.LineString(ref["return_line"]["polyline"])
    mask = sh.geometry.shape(read(DOC / "MT.geojson"))
    fits = read(OUT / "MT.json")
    nodes = {(i, j): fits["fits"][k] for i, j, k in fits["nodes"]}

    def node(pt):
        ij = tuple(round(x / 2000) for x in edge.xy(*pt))
        f = nodes[ij]
        return dict(
            node=list(ij),
            inside=mask.covers(sh.Point(pt)),
            n=f["n"],
            r2=f["r2"],
            floor_m=f["floor_m"],
        )

    start, end = node(line.coords[0]), node(line.coords[-1])
    fwd, inv, _ = n.w.projector(line.centroid.x)
    trio = sh.union_all(
        [sh.geometry.shape(sg["lots"][k]["geometry"]) for k in ref["lots"]]
    )
    area = transform(fwd, trio.intersection(mask))
    # All qualified cells touching this window have the same fit. Any
    # interpolation between qualified nodes gives exactly this floor.
    left, bot, right, top = transform(edge.xy, trio).bounds
    floors = {
        v["floor_m"]
        for (i, j), v in nodes.items()
        if left - 2000 <= i * 2000 <= right + 2000
        and bot - 2000 <= j * 2000 <= top + 2000
        and v["floor_m"] is not None
    }
    assert floors == {end["floor_m"]}
    floor = end["floor_m"]
    x, y, X, Y = [
        int(fn(v / 10)) * 10
        for fn, v in zip([np.floor, np.floor, np.ceil, np.ceil], area.buffer(30).bounds)
    ]
    t = Affine(10, 0, x, 0, -10, Y)
    z = np.full(((Y - y) // 10, (X - x) // 10), np.nan)
    tile = edge.mt.CACHE / "dem/USGS_13_n46w111.tif"
    disk = [free()]
    with rasterio.open(tile) as src:
        assert src.tags(ns="IMAGE_STRUCTURE")["LAYOUT"] == "COG"
        reproject(
            rasterio.band(src, 1),
            z,
            dst_crs="EPSG:32612",
            dst_transform=t,
            dst_nodata=np.nan,
            resampling=Resampling.bilinear,
        )
        end["sample_m"] = float(next(src.sample([line.coords[-1]]))[0])
    inside = geometry_mask([area], z.shape, t, invert=True)
    assert np.isfinite(z[inside]).all()
    high = float(z[inside].max())
    supported = inside & (z >= floor)
    rt = edge.west.rt
    edges = rt.links(z, supported, area, t)
    # Relax cell-slope and upper-terrain constraints. Every supported directed
    # pitch-band path is included, irrespective of base selection.
    drop, base = maximum_drop(edges, z)
    slope = np.degrees(np.arctan(np.hypot(*np.gradient(z, 10))))
    line_ids = rt.descent(edges, z, slope, floor)
    best = rt.describe(line_ids, z, t, area, inv)
    route = transform(fwd, line)
    disk.append(free())
    return dict(
        lots=TRIO,
        target_m=ref["return_m"],
        top=start,
        bottom=end,
        reference_outside_m=route.difference(transform(fwd, mask)).length,
        mask_high_m=high,
        max_supported_vertical_m=high - floor,
        relaxed_drop_m=drop,
        relaxed_end_m=base,
        cell_and_edge_drop_m=best["vertical_m"] if best else 0.0,
        source=tile.name,
        free_bytes=disk,
        network_bytes=0,
    )


def main():
    report = calibration()
    controls_data = controls()
    assert (
        not report["top"]["inside"]
        and report["bottom"]["sample_m"] < report["bottom"]["floor_m"]
    )
    assert report["relaxed_drop_m"] < report["target_m"]
    report.update(
        controls=controls_data,
        median_ratio=median(v["ratio"] for v in controls_data),
        result="calibration_failed",
        regional_screening=False,
    )
    print({k: v for k, v in report.items() if k != "controls"})
    save(REPORT, report)


if __name__ == "__main__":
    main()
