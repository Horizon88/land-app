"""Report-only follow-up to the Montana and Washington forest-edge screens."""

import gzip
import json
import os
from pathlib import Path

import fiona
import requests
import shapely as sh
import snowrecon_fs_edge_mt as mt
from pyproj import Transformer
from shapely.ops import transform
from snowrecon_fs_edge_mt import edge

W = Path(os.environ.get("EASE_WORK", "."))
ROOT = edge.ROOT
DOC = ROOT / "docs/snowrecon_us/fs-edge"
NCED = "https://services.arcgis.com/P3ePLMYs2RVChkJx/arcgis/rest/services/nced_DO_NOT_DELETE_240308_view/FeatureServer/0"
STATE = (
    "https://gisservice.mt.gov/arcgis/rest/services/msdi_cadastral_map_v1/MapServer/0"
)


def rows():
    claims = edge.read(ROOT / "data/snowrecon_us_lidar_claims.json")
    for r in edge.read(DOC / "mt.json")["rows"]:
        if r["snowrecon_id"] not in (
            "FSE-12-MT-E0EBF246D0D6F66C",
            "FSE-6-MT-13EA6937E34E8E9D",
        ):
            continue
        assert any(v["id"] == r["snowrecon_id"] for v in claims.values())
        for a in json.loads(gzip.decompress((DOC / "mt.ledger.json.gz").read_bytes())):
            if any(b["block_id"] == r["block_id"] for b in a["blocks"]):
                layouts = [
                    l
                    for l in a["layouts"]
                    if l["block_id"] == r["block_id"] and len(l["lots"]) <= 3
                ]
                if layouts:
                    yield r, layouts


def query(target, url, fields, **kw):
    path = W / target
    if not path.exists():
        response = requests.get(
            url + "/query",
            params=dict(
                f="geojson", geometryPrecision=9, outSR=4326, outFields=fields, **kw
            ),
            timeout=60,
        )
        response.raise_for_status()
        data = response.json()
        if (
            "features" not in data
            or data.get("exceededTransferLimit")
            or (data.get("properties") or {}).get("exceededTransferLimit")
        ):
            raise ValueError(target, str(data.get("error"))[:145])
        for f in data["features"]:
            if set(f["properties"]) != set(fields.split(",")):
                raise ValueError("Unexpected field in public feature")
        edge.save(path, data["features"])
    features = edge.read(path)
    if any(set(f["properties"]) != set(fields.split(",")) for f in features):
        raise ValueError("Unexpected stored field")
    return features


def download():
    for r, layouts in rows():
        keys = sorted({k.split(":")[1] for l in layouts for k in l["lots"]})
        name = r["snowrecon_id"]
        lots = query(
            name,
            edge.ob.co.DNRC,
            "PARCELID,PropType",
            where="PARCELID IN ('" + "','".join(keys) + "')",
        )
        print(name, len(lots), len(keys), flush=True)
        assert len(lots) == len(keys)
        area = sh.union_all([sh.geometry.shape(f["geometry"]).buffer(0) for f in lots])
        for src, url, fields in [
            ("state", STATE, "OBJECTID,EaseDate,GISAcreage"),
            (
                "nced",
                NCED,
                "unique_id,eholdtype,purpose,pubaccess,duration,year_est,gis_acres",
            ),
        ]:
            result = query(
                name + src,
                url,
                fields,
                geometry=",".join(map(str, area.bounds)),
                geometryType="esriGeometryEnvelope",
                inSR=4326,
                spatialRel="esriSpatialRelIntersects",
            )
            print(src, len(result), flush=True)


def prepare(r, layouts):
    name = r["snowrecon_id"]
    lots = {}
    for f in edge.read(W / name):
        assert f["properties"]["PropType"] in ("Vacant Land", "Improved Property")
        lot = f["properties"]["PARCELID"]
        geom = edge.polygon(transform(edge.xy, sh.geometry.shape(f["geometry"])))
        lots[lot] = geom
    gross = sh.union_all(list(lots.values()))
    archive = mt.belt.CACHE / "mt.zip"
    assert edge.us.file_digest(archive) == mt.belt.PAD_SHA
    cuts = []
    records = []
    fields = [
        "NCED_UID",
        "EHoldTyp",
        "GIS_Acres",
        "Date_Est",
        "Des_Tp",
        "Pub_Access",
        "Duration",
        "FeatClass",
    ]
    with fiona.open(
        "/vsizip/" + str(archive) + "/PADUS4_0_StateMT.gdb",
        layer="PADUS4_0Easement_State_MT",
        include_fields=fields,
    ) as src:
        assert src.crs.to_epsg() == 5070 or str(src.crs) == "ESRI:102039"
        for f in src.filter(bbox=gross.bounds):
            g = edge.polygon(sh.geometry.shape(f.geometry))
            if g.intersection(gross).area:
                cuts.append(g)
                records.append(
                    dict(source="PAD-US 4.0", feature=f.id, **dict(f.properties))
                )
    for src in ("state", "nced"):
        for f in edge.read(W / (name + src)):
            g = edge.polygon(transform(edge.xy, sh.geometry.shape(f["geometry"])))
            if g.intersection(gross).area:
                cuts.append(g)
                records.append(dict(source=src, **f["properties"]))
    for record, g in zip(records, cuts):
        record["by_lot_m2"] = {
            k: g.intersection(v).area for k, v in lots.items() if g.intersection(v).area
        }
    excluded = sh.union_all(cuts)
    fee, _, tribe = edge.layers("mt")
    remaining = {}
    audit = {}
    for k, p in lots.items():
        assert not len(tribe.query(p, predicate="intersects"))
        public = p.intersection(edge.clip(fee, p.buffer(1).envelope))
        strip = edge.ob.overlap(p, public) if public.area else None
        assert not strip or strip["status"] == "strip", (k, strip)
        if strip:
            strip["bounds_5070"] = strip.pop("bounds_utm12")
        private = edge.polygon(p.difference(public))
        remaining[k] = edge.polygon(private.difference(excluded))
        audit[k] = {
            "private_m2": private.area,
            "public_strip": strip,
            "remaining_m2": remaining[k].area,
        }
    edge.save(W / (name + ".audit"), {"features": records, "lots": audit})
    print(name, {k: round(g.area) for k, g in remaining.items()}, flush=True)
    return remaining


def start():
    mt.W = W
    mt.configure()
    edge.west.prior.LIMIT = 2**31
    for r, layouts in rows():
        remaining = prepare(r, layouts)
        g = sh.union_all(list(remaining.values()))
        if not g.area:
            continue
        item = dict(r, geometry=sh.geometry.mapping(transform(edge.ll, g)))
        edge.lidar(lambda item=item: [[item]])


def measure():
    import hashlib

    import numpy as np
    from affine import Affine
    from rasterio import windows

    mt.W = W
    mt.configure()
    for r, layouts in rows():
        key = r["snowrecon_id"]
        parts = prepare(r, layouts)
        cache = {}
        if any(g.area for g in parts.values()):
            source = edge.read(W / (key + ".source"))
            with np.load(W / (key + ".npz")) as f:
                z = f["z"]
                t = Affine(*f["t"])
            assert (
                hashlib.sha256(z.astype("<f4").tobytes()).hexdigest()
                == source["sha256"]
            )
        results = []
        for layout in layouts:
            ids = [s.split(":")[1] for s in layout["lots"]]
            p = edge.polygon(sh.union_all([parts[k] for k in ids]))
            row = {
                "id": layout["snowrecon_id"],
                "lots": ids,
                "remaining_m2": p.area,
                "components": [],
            }
            results.append(row)
            if not p.area:
                row["reason"] = "Entire footprint under mapped easement"
                continue
            for g in sh.get_parts(p):
                if not g.area:
                    continue
                signature = sh.normalize(g).wkb
                if signature not in cache:
                    edge.guard()
                    metrics = {
                        "area_m2": g.area,
                        "lots": [
                            k for k in ids if g.intersection(parts[k]).area > 0.000001
                        ],
                        "road_m": edge.distance(g),
                    }
                    geom = transform(edge.ll, g)
                    item = dict(
                        r, geometry=sh.geometry.mapping(geom), road_m=metrics["road_m"]
                    )
                    code, poly, _ = edge.west.rt.project(item)
                    assert code == source["epsg"]
                    win = (
                        windows.from_bounds(*poly.buffer(10).bounds, t)
                        .round_offsets()
                        .round_lengths()
                    )
                    grid = z[win.toslices()].astype(float)
                    tr = windows.transform(win, t)
                    mask = edge.geometry_mask([poly], grid.shape, tr, invert=True)
                    metrics["cells"] = int(mask.sum())
                    if mask.sum() < 2:
                        metrics["reason"] = "Fewer than two analysis cell centres"
                    else:
                        assert np.isfinite(grid[mask]).all()
                        m, _ = edge.west.measure(item, grid, tr, False, W)
                        decision = edge.verdict(item, m, grid, tr)
                        metrics.update(
                            decision,
                            **{
                                k: m[k]
                                for k in (
                                    "relief_m",
                                    "return_m",
                                    "vert_above_floor_m",
                                    "steep_max_run_m",
                                    "cat_steep_cells",
                                    "return_steep_cells",
                                    "days",
                                    "reachable_ski_ac",
                                    "reachable_vertical_m",
                                    "gates",
                                    "private_road",
                                )
                            },
                        )
                        metrics["private_road"] = m["private_road"]["status"]
                    cache[signature] = metrics
                row["components"].append(cache[signature])
            print(
                row["id"],
                [
                    (m["cells"], m.get("tier"), m.get("return_m"))
                    for m in row["components"]
                ][:4],
                flush=True,
            )
        edge.save(W / (key + ".results"), results)


NORTH = "89e600bafe53f0c1701796d0d5acdfbc7961206d"
SOUTH = "de5f402761d0b503087e6d8431aa45fb2d1fb467"
NOAA = "https://coast.noaa.gov/htdata/raster2/elevation/"
WA = "https://services.arcgis.com/jsIt88o09Q0r1j8h/arcgis/rest/services/Current_Parcels/FeatureServer/0"


def pinned(sha, name):
    import subprocess

    return json.loads(subprocess.check_output(["git", "show", sha + ":" + name]))


def equivalent(controls):
    return len({c["area"] for c in controls}) >= 3 and all(
        abs(c["usgs"][field] - c["noaa"][field]) <= 5
        for c in controls
        for field in ("return_m", "steep_max_run_m")
    )


def source_ready(covered, controls):
    return covered and equivalent(controls)


def washington():
    import hashlib

    from bs4 import BeautifulSoup

    indexes = {}
    if not (W / "noaa").exists():
        response = requests.get(NOAA, timeout=40)
        response.raise_for_status()
        (W / "noaa").write_bytes(response.content)
    for tr in BeautifulSoup((W / "noaa").read_bytes(), "html.parser").select("tr"):
        if "DEM" in tr.text and (
            ", WA" in tr.text or "Washington" in tr.text or "/WA_" in str(tr)
        ):
            for a in tr.select("a"):
                if "Index SHP" in a.text:
                    k = tr.select("td")[-1].text.strip()
                    if not k.isdigit() or not a["href"].startswith("https://"):
                        raise ValueError("Invalid tile index")
                    indexes[k] = {"url": a["href"]}
                    if not (W / k).exists():
                        response = requests.get(a["href"], timeout=35)
                        response.raise_for_status()
                        (W / k).write_bytes(response.content)
    if not {"9541", "8589", "9807"} <= indexes.keys():
        raise ValueError("Incomplete NOAA catalog")
    north = pinned(NORTH, "docs/snowrecon_us/fs-edge/wa-north.json")["rows"][0]
    south = pinned(SOUTH, "data/snowrecon_us_lewis_lidar.json")
    keys = sorted({k.split(":")[1] for l in south["layouts"] for k in l["lots"]})
    lots = query(
        "lewis_lots",
        WA,
        "ORIG_PARCEL_ID,COUNTY_NM",
        where="ORIG_PARCEL_ID IN ('" + "','".join(keys) + "')",
    )
    polys = {
        f["properties"]["ORIG_PARCEL_ID"]: sh.geometry.shape(f["geometry"]).buffer(0)
        for f in lots
        if str(f["properties"]["COUNTY_NM"]) == "41"
    }
    assert set(polys) == set(keys)
    groups = [
        {
            "id": north["snowrecon_id"],
            "lots": north["lots"],
            "previous_missing": north["missing_cells"],
        },
        *south["layouts"],
    ]
    output = []
    for l in groups:
        shape = (
            sh.geometry.shape(north["geometry"])
            if l is groups[0]
            else sh.union_all([polys[k.split(":")[1]] for k in l["lots"]])
        )
        g = transform(edge.xy, shape)
        hits = {}
        for k, row in indexes.items():
            raw = (W / k).read_bytes()
            row["sha256"] = hashlib.sha256(raw).hexdigest()
            with fiona.io.ZipMemoryFile(raw) as z, z.open() as f:
                p = transform(
                    Transformer.from_crs(4326, f.crs, always_xy=True).transform, shape
                )
                project = Transformer.from_crs(f.crs, 5070, always_xy=True).transform
                tiles = [
                    transform(project, sh.geometry.shape(b.geometry))
                    for b in f.filter(bbox=p.bounds)
                ]
                cut = g.intersection(sh.union_all(tiles))
                if cut.area:
                    hits[k] = cut
        covered = sh.union_all(list(hits.values())).area
        if covered >= g.area or source_ready(covered >= g.area, []):
            raise ValueError(
                "Review full coverage and controls before any NOAA analysis"
            )
        output.append(
            {
                "id": l["id"],
                "lots": l["lots"],
                "tier": "pending_lidar",
                "status": "lidar_unavailable",
                "usgs_missing_cells": l["previous_missing"],
                "indexed_m2": {k: x.area for k, x in hits.items()},
                "gross_m2": g.area,
                "uncovered_m2": g.area - covered,
                "reason": "Incomplete NOAA tile footprints. No approved control set or DTM used.",
            }
        )
    return {
        "catalog": NOAA,
        "dav": "https://coast.noaa.gov/dataviewer/",
        "indexes": indexes,
        "controls": [],
        "equivalence": "not established",
        "layouts": output,
        "north": NORTH,
        "south": SOUTH,
    }


REPORT = DOC / "easement-wa"
DRAFT = ROOT / "docs/snowrecon_records_requests"


def publish():
    from datetime import datetime, timezone

    mtdata = {}
    for r, layouts in rows():
        key = r["snowrecon_id"]
        audit = edge.read(W / (key + ".audit"))
        assert all(
            f.get("eholdtype", "NGO") in ("NGO", "FED", "STAT", "LOC", "UNK")
            and f.get("EHoldTyp", "") in ("", "NGO", "FED", "STAT", "LOC", "UNK")
            for f in audit["features"]
        )
        result = edge.read(W / (key + ".results"))
        assert [x["id"] for x in result] == [x["snowrecon_id"] for x in layouts]
        county = "Gallatin" if key.startswith("FSE-12-") else "Park"
        nced = {f["unique_id"]: f for f in audit["features"] if f["source"] == "nced"}
        for v in audit["lots"].values():
            strip = v["public_strip"]
            if strip and "bounds_utm12" in strip:
                strip["bounds_5070"] = strip.pop("bounds_utm12")
        for f in audit["features"]:
            code = f.get("NCED_UID") or f.get("unique_id")
            linked = nced.get(code, {})
            f["purpose_code"] = linked.get("purpose", "unknown")
            f["access_code"] = linked.get("pubaccess", f.get("Pub_Access") or "unknown")
            f["holder_class"] = linked.get("eholdtype", f.get("EHoldTyp") or "unknown")
            f["recording_year"] = "unknown"
            f["reported_year"] = (
                f.get("year_est")
                or f.get("Date_Est")
                or (
                    datetime.fromtimestamp(f["EaseDate"] / 1000, timezone.utc).year  # noqa: UP017
                    if f.get("EaseDate")
                    else "unknown"
                )
            )
            f["terms"] = "terms_not_public"
            f["restriction"] = (
                "closed to public" if f["access_code"] == "XA" else "unknown"
            )
        draft = key + "_easement.md"
        DRAFT.mkdir(exist_ok=True)
        (DRAFT / draft).write_text(f"""# DRAFT ONLY — unsent

Requester ____________________
Reply details ____________________
Date ____________________

To the {county} County Clerk and Recorder, Montana

Please provide public copies of the recorded conservation easements, amendments, releases and exhibits for the following parcel IDs. Please identify recording dates and where the instruments address development, structures, roads, commercial recreation, ski lifts, permitted access and approval procedures. Please omit personal contact information.

{", ".join(sorted(audit["lots"]))}

The following NCED map identifiers may help locate the instruments. They are not recording numbers.

{", ".join(sorted(nced))}

Please provide a fee estimate and await approval before incurring charges.
""")
        mtdata[key] = dict(
            county=county, floor_m=r["floor_m"], draft=draft, layouts=result, **audit
        )
        if any(t["remaining_m2"] for t in result):
            info = edge.read(W / (key + ".source"))
            info["window_key"] = info.pop("layouts")[0]
            mtdata[key]["lidar"] = info
    edge.save(
        REPORT / "report.json",
        {
            "as_of": "2026-12-30",
            "montana": mtdata,
            "wa": washington(),
            "meter": edge.read(W / "meter"),
            "sources": {
                "nced": NCED,
                "state": STATE,
                "pad": mt.belt.PAD_URL,
                "pad_sha256": mt.belt.PAD_SHA,
                "parcels": edge.ob.co.DNRC,
                "wa": WA,
            },
        },
    )


if __name__ == "__main__":
    if ROOT in W.resolve().parents or W.resolve() == ROOT:
        raise ValueError("Use external scratch")
    edge.guard()
    W.mkdir(exist_ok=True, parents=True)
    download()
    start()
    measure()
    publish()
