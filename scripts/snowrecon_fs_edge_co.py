"""Colorado forest-edge preflight. Publish the grid before testing ski-area controls."""

from pathlib import Path
from unittest.mock import patch
from collections import Counter
from tempfile import TemporaryDirectory

import fiona
from shapely.geometry import box, shape
import snowrecon_colorado as co
import snowrecon_fs_edge_corners as edge
import snowrecon_us_gates as us

OUT = edge.OUT / "co"
COUNTIES = "Routt|Grand|Summit|Eagle|Pitkin|Gunnison|Chaffee|Lake|Park|Clear Creek|Gilpin|Jackson|San Miguel|Ouray|San Juan|Hinsdale|La Plata|Archuleta|Mineral|Rio Grande".split(
    "|"
)
TIGER = co.CACHE.parent / "tl_2025_us_county.zip"


def grid():
    if not TIGER.exists():
        TIGER.parent.mkdir(exist_ok=True, parents=True)
        us.download(TIGER, "https://www2.census.gov/geo/tiger/TIGER2025/COUNTY/tl_2025_us_county.zip")
    with fiona.open("zip://" + str(TIGER)) as features:
        counties = {
            f.properties["NAME"]: shape(f.geometry)
            for f in features
            if f.properties["STATEFP"] == "08" and f.properties["NAME"] in COUNTIES
        }
    assert set(counties) == set(COUNTIES)
    # Grid anchored at the southwest of Colorado. Clip the study mask to the county union.
    for i in range(13):
        for j in range(18):
            x, y = (-10905 + 40 * j) / 100, (3699 + 32 * i) / 100
            bounds = box(x, y, x + 0.4, min(y + 0.32, 41.0))
            names = [n for n in COUNTIES if counties[n].intersects(bounds)]
            if names:
                yield dict(
                    cell=f"CO-{i:02}-{j:02}",
                    bounds=list(bounds.bounds),
                    lat=round(bounds.centroid.y, 3),
                    lon=round(x + 0.2, 2),
                    inside=True,
                    counties=names,
                )


def fits():
    if not (us.sl.CACHE / "awdb-stations").is_file():
        raise RuntimeError("Requires cached station inventory")
    rows = list(grid())
    with patch.object(co, "WINDOWS", {r["cell"]: (r["lat"], r["lon"]) for r in rows}):
        results = co.fits()
    for r in rows:
        fit = results[r["cell"]]
        r.update({k: fit[k] for k in ("n", "r2", "floor_m", "se_m")})
    edge.save(
        OUT / "fits.json",
        dict(rows=rows, county_sha256=us.file_digest(TIGER), radius_km=us.CFG["radius_km"]),
    )
    return rows


WAYS = {
    "530998526": "Steamboat",
    "460246666": "Winter Park",
    "531005986": "Copper Mountain",
    "531005985": "Breckenridge",
    "528965906": "Telluride",
    "530521512": "Crested Butte",
    "530503256": "Wolf Creek",
    "531009607": "Vail",
    "531000583": "Keystone",
    "461239598": "Arapahoe Basin",
    "530531925": "Aspen Mountain",
    "308152532": "Monarch Mountain",
    "529997955": "Purgatory",
    "531009608": "Beaver Creek",
    "427517284": "Eldora",
}


def controls(cache):
    import rasterio
    import subprocess

    sources = {"geofabrik": {}, "ways": {}, "3dep": {}}
    local = us.download

    def window(path, url):
        edge.guard()
        if path.suffix != ".tif":
            return local(path, url)
        if path.stem not in sources["3dep"]:
            headers = subprocess.check_output(["curl", "-fsSI", "--retry", "3", url], text=True)
            etag = next(
                s.split(":", 1)[1].strip() for s in headers.splitlines() if s.lower().startswith("etag:")
            )
            sources["3dep"][path.stem] = dict(url=url, etag=etag)
        return "/vsicurl/" + url

    with patch.dict(us.CFG, controls={"colorado": WAYS}), patch.object(
        us, "download", window
    ), rasterio.Env(
        GDAL_DISABLE_READDIR_ON_OPEN="EMPTY_DIR", GDAL_HTTP_MAX_RETRY="3", GDAL_HTTP_RETRY_DELAY="2"
    ):
        tests = us.controls(cache, sources)
        gaps, accepted = us.control_status(tests)
    assert not gaps
    for row in tests.values():
        del row["models"], row["gross_models"]
    edge.save(OUT / "controls.json", dict(accepted=accepted, tests=tests, sources=sources))
    return tests


def stop_report(rows, tests, disk):
    with patch.dict(us.CFG, controls={"colorado": WAYS}):
        _, accepted = us.control_status(tests)
    if accepted:
        raise RuntimeError("Controls cleared. Revisit county screening before publishing a new verdict.")
    if set(tests) != set(WAYS.values()):
        raise ValueError("Incomplete control table")
    failed = [k for k, v in tests.items() if v["floor_tier"] not in ("pass", "near")]
    cells = {
        r["cell"]: dict(
            outcome="controls_failed" if r["floor_m"] is not None else "unverified_floor",
            parcel_queries=0,
            new_sites=0,
        )
        for r in rows
    }
    totals = Counter(v["outcome"] for v in cells.values())
    edge.save(
        OUT / "sources.json",
        {
            n: dict(
                status="not_checked", reason="controls_failed", requested_fields=[], parcel_queries=0
            )
            for n in COUNTIES
        },
    )
    edge.save(
        OUT / "report.json",
        dict(
            status="controls_failed",
            states={"co": dict(cells=cells, totals=totals)},
            binding_gates=failed,
            new_sites=0,
            parcel_queries=0,
            disk=disk,
            lidar=dict(used=0, limit=2**31),
        ),
    )
    notice = f"Colorado · {len(tests)-len(failed)} of {len(tests)} ski areas cleared the R0 floor check. Unverified at {' and '.join(failed)}. Parcel screening stopped before any queries."
    edge.save(edge.OUT / "co.json", dict(status="controls_failed", notice=notice, rows=[]))


def main():
    disk = {"before": edge.guard()}
    with TemporaryDirectory() as tmp:
        rows = fits()
        disk["fits"] = edge.guard()
        tests = controls(Path(tmp))
        disk["controls"] = edge.guard()
    disk["after"] = edge.guard()
    stop_report(rows, tests, disk)


if __name__ == "__main__":
    main()
