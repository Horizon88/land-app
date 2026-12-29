"""AK-5t. Run one borough per process. Publish both road tables before screening."""

from functools import lru_cache
from pathlib import Path

import fiona
import shapely as sh
import snowrecon_ak_matsu as ak
from shapely.ops import transform

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "docs/snowrecon_us/alaska"
SCRATCH = Path("/tmp/ak5C")
FIPS = {"fairbanks": "02090", "anchorage": "02020"}
original_guard = ak.guard
original_tiles = ak.tiles


@lru_cache(None)
def dtms():
    entries = original_tiles().copy()
    # The FY2014 Alaska IfSAR carryover uses a project name without the sensor.
    # Verify the product type against each USGS metadata record.
    for f in ak.read(ak.WORK / "tiles")["features"]:
        a = f["attributes"]
        if (
            a["Category"] != 1
            or a["DEM_Type"] != 1
            or a["Name"]
            not in ("AK_Mid-Accuracy_CarryOver-C146", "AK_Mid-Accuracy_CarryOver-C147")
            or not a["title"].endswith((" 1617", " 1618"))
        ):
            continue
        url = a["URL"].replace("/TIFF/", "/metadata/").replace(".tif", ".xml")
        meta = ak.request(url).text
        if (
            "<themekey>Bare Earth</themekey>" not in meta
            or "<themekey>Digital Terrain Model</themekey>" not in meta
        ):
            raise ValueError(url)
        entries[a["OBJECTID"]] = (sh.Polygon(f["geometry"]["rings"][0]).buffer(0), a)
    return entries


def guard():
    free, _ = original_guard()
    size = sum(p.stat().st_size for p in SCRATCH.rglob("*") if p.is_file())
    if size + 50_000_000 > 1.5 * 2**30:
        raise RuntimeError("Combined disk guard")
    return free, size


def configure(name):
    code = FIPS[name]
    SCRATCH.mkdir(exist_ok=True)
    ak.ROOT = ROOT
    ak.WORK = SCRATCH / name
    ak.OUT = ak.WORK
    ak.ROADS = ak.TIGER + f"ROADS/tl_2025_{code}_roads.zip"
    ak.guard = guard
    guard()

    @lru_cache(None)
    def boundary():
        if not ak.COUNTY.exists():
            ak.COUNTY.parent.mkdir(parents=True, exist_ok=True)
            ak.COUNTY.write_bytes(
                ak.request(ak.TIGER + "COUNTY/tl_2025_us_county.zip").content
            )
        with fiona.open("zip://" + str(ak.COUNTY)) as src:
            (g,) = [
                sh.geometry.shape(f.geometry)
                for f in src
                if f.properties["GEOID"] == code
            ]
        return transform(ak.forward, g)

    ak.boundary = boundary
    ak.roads.cache_clear()
    original_tiles.cache_clear()
    dtms.cache_clear()
    ak.tiles = dtms
    if name == "anchorage":
        import snowrecon_ak_lidar as lidar

        ak.heights = lidar.heights


def catalog():
    path = ak.WORK / "tiles"
    if path.exists():
        return
    bounds = transform(ak.inverse, ak.boundary().buffer(10000)).bounds
    params = {
        "where": "Category=1 AND (title LIKE 'USGS Alaska 5 Meter%' OR upper(title) LIKE '%IFSAR%DTM%')",
        "geometry": ",".join(map(str, bounds)),
        "inSR": 4326,
        "geometryType": "esriGeometryEnvelope",
        "spatialRel": "esriSpatialRelIntersects",
        "outFields": "Name,DEM_Type,Category,title,URL",
        "outSR": 3338,
        "returnGeometry": "true",
        "f": "json",
    }
    if ak.WORK.name == "anchorage":
        params["where"] = "Category=1 AND title LIKE 'USGS Alaska 5 Meter%'"
    ak.save(path, ak.request(ak.DEM + "/query", params).json())


def mask(name):
    catalog()
    ak.mask()
    d = ak.read(ak.WORK / "matsu_cells.json")
    if any(r.get("missing") for r in d["rows"]):
        raise ValueError("incomplete DEM")
    if name == "anchorage":
        import snowrecon_ak_lidar as lidar

        d["lidar"] = {
            "index": lidar.INDEX,
            "metadata": lidar.META,
            "overview": 8,
            "vertical_conversion": "US survey feet to metres",
            "tiles": sorted(p.stem for p in ak.WORK.glob("*_*_*_*.npz")),
        }
        d["method"] = d["method"].replace(
            "IfSAR terrain only",
            "IfSAR terrain with DGGS 2015 bare earth taking precedence",
        )
        for row in d["rows"]:
            if "bbox" in row:
                row["composite"] = ak.read(
                    ak.WORK / (ak.sha(sh.box(*row["bbox"]).wkb) + ".lidar")
                )
    ak.save(OUT / name / "cells.json", dict(d, borough=FIPS[name]))


def publish(name):
    from snowrecon_ak5_routes import AREA
    from snowrecon_inputs import stamped
    from snowrecon_swan import pass_sites

    guard()
    output = OUT / name
    report = ak.read(ak.WORK / "report.json")
    rows = ak.read(ak.WORK / "examples.json")
    rejects = ak.read(ak.WORK / "rejections.json")
    if len(rows) + len(rejects) != report["routed"]:
        raise ValueError("Incomplete replay")
    source = ak.read(ak.WORK / "inventory.json")["sources"]
    source.update(
        cells_commit="2092102f8281e2b12d1026bd43e7449a2b3d6428",
        area_crs=3338,
        allowlist_checked=True,
    )
    ak.save(output / "sources.json", source)
    report["measurements"] = [
        {
            k: r[k]
            for k in (
                "parcel",
                "mode",
                "drop",
                "return_15_25_m",
                "road_m",
                "steep_sustained",
                "ownership",
                "private_proxy",
            )
        }
        | {"transport": r["cat"]["feasible"]}
        for r in rows + rejects
    ]
    # Prefer fewer lots, then the longest return within each lot count.
    rows.sort(key=lambda r: (r["parcel"].count("+"), -r["return_15_25_m"], r["parcel"]))
    sites = pass_sites(
        [{"passed": True, "parcel": r["parcel"].replace(" ", "")} for r in rows]
    )
    component = {key: i for i, group in enumerate(sites) for key in group}
    leaders = {}
    lines = {}
    for row in sorted(rows, key=lambda r: not r["terrain_ready"]):
        site = component[row["parcel"].split(" + ")[0]]
        leaders.setdefault(site, row["snowrecon_id"])
        row["neighbor_indices"] = [
            lines.setdefault(tuple(map(tuple, line)), len(lines))
            for line in row.pop("neighbors")["coordinates"]
        ]
    for row in rows:
        row["site_id"] = leaders[component[row["parcel"].split(" + ")[0]]]
    rows.sort(key=lambda r: r["snowrecon_id"] != r["site_id"])
    report["site_leaders"] = [
        r["site_id"] for r in rows if r["snowrecon_id"] == r["site_id"]
    ]
    ak.save(output / "report.json", report)
    maximum = report["max_nonsteep_return_m"]
    note = f"{AREA[name]} · {report['terrain_ready']} terrain-ready of {report['routed']} tests"
    if report["shortfalls"]:
        note += f" · {report['shortfalls']} additional shortfalls"
    if maximum is not None:
        note += f" · longest non-steep return {maximum:.1f} m"
    if report["verdict"] != "validated":
        note += " · snow floor unverified"
    product = f"docs/snowrecon_us/alaska/{name}.json"
    ak.save(
        ROOT / product,
        stamped(product, {"rows": rows, "notice": note, "lines": list(lines)}),
    )


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser()
    parser.add_argument("action", choices=("mask", "land", "screen", "publish"))
    parser.add_argument("borough", choices=FIPS)
    parser.add_argument(
        "--fit", type=Path, default=ROOT / "data/snowrecon_us_ak_snowfit_2.json"
    )
    args = parser.parse_args()
    name = args.borough
    configure(name)
    if args.action == "mask":
        mask(name)
    if args.action == "land":
        import snowrecon_ak5_land as land

        tables = {n: ak.read(OUT / n / "cells.json") for n in FIPS}
        land.acquire(name, tables[name])
    if args.action == "screen":
        import snowrecon_ak5_routes as routes

        routes.assess(name, args.fit)
    if args.action == "publish":
        publish(name)
