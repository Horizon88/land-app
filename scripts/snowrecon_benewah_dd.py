"""Parcel-level evidence for the five-lot alternative and Boundary review sites."""

import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import requests
import shapely as sh
import snowrecon_id_counties_follow as f
from pyproj import Transformer
from shapely.ops import nearest_points, transform

OUT = f.e.ROOT / "data/snowrecon_us_benewah_dd.json"
ROAD = "https://services5.arcgis.com/ZopoLvPkBp5W7W8U/arcgis/rest/services/1_publishToArcGisOnline_author_roads/FeatureServer/2"
ITD = "https://gisp.itd.idaho.gov/server/rest/services/GDWarehouse/RoadNetwork_Other/FeatureServer/7"
NCED = "https://services.arcgis.com/P3ePLMYs2RVChkJx/arcgis/rest/services/nced_DO_NOT_DELETE_240308_view/FeatureServer/0"
MLRS = "https://nlsdbpubgis.blm.gov/arcgishub/rest/services/HUB/BLM_Natl_MLRS_Acquisitions/FeatureServer/1"
COUNTY = "https://boundarycountyid.org/departments/road-bridge/road-bridge-winter-operations/"
STATE = "https://itd.idaho.gov/winter-driving/"
utm = Transformer.from_crs(4326, 32611, always_xy=True).transform
ll = Transformer.from_crs(32611, 4326, always_xy=True).transform
BEN = f.uid(f.targets()[0])
BOUNDARY = {f.uid(r): r for r in f.CARDS if r["tier"] == "steep_review"}


def query(g, url, lots=None):
    # Use cadastral footprints for legal-description overlaps. The ski
    # footprint excludes disputed strips and is used only for travel/terrain.
    cadastral = url == MLRS and lots is not None
    project = f.e.xy if cadastral else utm
    p = (
        sh.union_all(list(lots.values()))
        if cadastral
        else transform(project, sh.geometry.shape(g))
    )
    road = url in (ROAD, ITD)
    box = (
        transform(ll, p.envelope.buffer(30000).envelope).bounds
        if road
        else sh.geometry.shape(g).bounds
    )
    if cadastral:
        box = transform(f.e.ll, p).bounds
    fields = {
        NCED: "OBJECTID",
        ROAD: "OBJECTID,snow_plow",
        ITD: "OBJECTID,Route",
        MLRS: "OBJECTID,BLM_PROD,CSE_DISP",
    }
    params = {
        "f": "geojson",
        "geometryType": "esriGeometryEnvelope",
        "geometry": ",".join(map(str, box)),
        "inSR": 4326,
        "outSR": 4326,
        "spatialRel": "esriSpatialRelIntersects",
        "returnGeometry": "true",
        "outFields": fields[url],
        "where": "snow_plow IN ('1','2','3','4','5','6','7','City by Agreement','Bonner Ctny by Agreement')"
        if url == ROAD
        else "1=1",
    }
    src = {"url": url + "/query", "query": params}
    try:
        response = requests.get(src["url"], params=params, timeout=40)
        response.raise_for_status()
        data = response.json()
        if data.get("exceededTransferLimit") or data.get("properties", {}).get(
            "exceededTransferLimit"
        ):
            return dict(src, status="not_checked", reason="truncated response")
        features = data["features"]
        items = [
            (
                transform(project, sh.geometry.shape(v["geometry"])),
                {field: v["properties"][field] for field in fields[url].split(",")},
            )
            for v in features
        ]
    except (requests.RequestException, KeyError, ValueError) as ex:
        return dict(src, status="not_checked", reason=type(ex).__name__)
    src.update(status="checked", features=len(items))
    if cadastral:
        src.update(
            crs="EPSG:5070", footprint="county parcels before terrain exclusions"
        )
    if not road:
        hits = [v for v, _ in items if v.intersects(p)]
        src["records"] = [
            dict(
                meta,
                overlap_m2=v.intersection(p).area,
                per_lot_m2={
                    k: lot.intersection(v).area for k, lot in (lots or {}).items()
                },
                lots=[
                    key
                    for key, lot in (lots or {}).items()
                    if lot.intersection(v).area > 0
                ],
            )
            for v, meta in items
            if v.intersects(p)
        ]
        return dict(
            src,
            intersections=len(hits),
            overlap_m2=p.intersection(sh.union_all(hits)).area,
        )
    if not items:
        return dict(src, reason="no mapped segments within search box")
    line, meta = min(items, key=lambda pair: p.distance(pair[0]))
    start, end = nearest_points(p, line)
    assert p.distance(line) < 29000
    return dict(
        src,
        distance_m=p.distance(line),
        segment=meta,
        from_lonlat=ll(*start.coords[0]),
        to_lonlat=ll(*end.coords[0]),
        policy=COUNTY if url == ROAD else STATE,
    )


def assembly():
    row = f.targets()[0]
    parcels = f.parcels("Benewah", f.members(row))
    trees = f.e.layers("id")
    parts = {
        key: sh.from_wkb(f.e.inspect_lot(v[0], trees)["shape"])
        for key, v in sorted(parcels.items())
    }
    union = sh.union_all(list(parts.values()))
    assert abs(union.area / 4046.8564224 - row["acres"]) < 0.01
    return sh.geometry.mapping(transform(f.e.ll, sh.set_precision(union, 0.0001))), {
        k: transform(f.e.xy, sh.geometry.shape(parcels[k][0]["geometry"]))
        for k in parts
    }


def collect(work):
    f.c.W = work
    f.c.configure()
    geo, lots = assembly()
    f.save(work / "geo", geo)
    geometries = {BEN: geo, **{k: v["geometry"] for k, v in BOUNDARY.items()}}
    with ThreadPoolExecutor(8) as pool:
        jobs = {
            (k, u): pool.submit(query, v, u, lots if k == BEN else None)
            for k, v in geometries.items()
            for u in ([NCED, MLRS, ITD] if k == BEN else [NCED, MLRS, ITD, ROAD])
        }
        for (k, u), j in jobs.items():
            result = j.result()
            print(
                k,
                result.get("status"),
                result.get("records", result.get("distance_m")),
                flush=True,
            )
            f.save(work / (k + u[-1]), result)


def travel(work, cache):
    f.e.travel.sources(cache)
    f.save(
        work / "travel",
        f.e.travel.build(
            cache, [("fs-edge", [(BEN, None, None, f.read(work / "geo"))])]
        ),
    )


def access(table, key):
    codes = table["plots"][key]
    return {
        label: {"destination": table["points"][codes[i]], "km": codes[i + 1] / 10}
        for label, i in zip(
            ("strip", "public", "airline", "major", "town", "50k", "100k"),
            (0, 2, 6, 10, 12, 18, 20),
        )
    }


def lines(key, s):
    a = s["getting_there"]
    if key == BEN:
        h = s["winter"]["reporting"]
        row = next(v for v in s["acquisitions"]["records"] if v["OBJECTID"] == 52895)
        areas = row["per_lot_m2"]
        main = areas["RP46N01E044800"]
        sliver = areas["RP46N01E051800"]
        assert main > 1_000_000 and 0 < sliver < 0.02
        result = [
            "Five-lot alternative · " + " + ".join(s["owner_type"]["query"]),
            f"BLM reciprocal road right-of-way 52895 · RP46N01E044800 {main:,.2f} m² · RP46N01E051800 boundary sliver only ({sliver} m²). Obtain the agreement. Public use unknown.",
            f"Plowed road unknown · ITD {h['segment']['Route']} winter reporting {h['distance_m'] / 1000:.2f} km straight-line. Verify with the road district.",
            "Five-lot Getting there · "
            + " · ".join(
                f"{label} {v['destination'][0].split(',')[0]} {v['km']} km"
                for label, v in a.items()
            ),
        ]
    else:
        h = s["winter"]["county"]
        result = [
            f"Boundary County plow area {h['segment']['snow_plow']} · {h['distance_m'] / 1000:.2f} km straight-line to assigned road. Verify final approach with Road & Bridge.",
            "No BLM acquisition footprint found. Exchange history unknown.",
        ]
    owner = s["owner_type"]["value"].replace("_", " ")
    return result + [
        f"Recorded type · {owner}"
        + (" · verify county classification" if owner == "unknown" else ""),
        "NCED and PAD-US · 0% mapped easement overlap. Exchange and deed limits unknown · obtain title report and agency files.",
        "Winter access unknown · confirm private maintenance rights.",
        "Sale unknown · no listing match in Plot Swipe. Verify current MLS inventory.",
    ]


def publish(work):
    prior = f.read(f.OUT)["diligence"]
    tables = f.read(f.c.INFO / "access.json")
    report = {}
    for key in [BEN, *BOUNDARY]:
        d = prior[key]
        s = {
            k: d[k]
            for k in ("owner_type", "land_swap", "deed_limits", "sale", "easement")
        }
        s["nced"] = f.read(work / (key + "0"))
        s["acquisitions"] = f.read(work / (key + "1"))
        s["winter"] = {
            "status": "unknown",
            "reporting": f.read(work / (key + "7")),
            "county": f.read(work / (key + "2")) if key != BEN else None,
        }
        s["getting_there"] = access(
            f.read(work / "travel") if key == BEN else tables, key
        )
        assert s["nced"]["overlap_m2"] == s["easement"]["easement_pct"] == 0
        assert s["sale"]["value"] == "no_listing_found"
        assert all(
            k["status"] == "checked"
            for k in [s["acquisitions"], s["nced"], s["winter"]["reporting"]]
        )
        if key == BEN:
            assert any(
                v["BLM_PROD"] == "RIGHT-OF-WAY ROAD RECIPROCAL"
                and set(v["lots"]) == {"RP46N01E044800", "RP46N01E051800"}
                for v in s["acquisitions"]["records"]
            )
        else:
            assert s["acquisitions"]["intersections"] == 0
        s["resolve"] = lines(key, s)
        report[key] = s
    deck = f.read(f.DECK)
    for row in deck["rows"]:
        key = f.uid(row)
        if key in BOUNDARY:
            row["dd_lines"] = report[key]["resolve"]
        if key == f.uid(f.BEN):
            row["dd_lines"] = row["dd_lines"][:5] + report[BEN]["resolve"]
    f.save(OUT, {"date": f.dd.TODAY, "sites": report})
    f.save(f.DECK, deck)


if __name__ == "__main__":
    work = Path(sys.argv[1])
    collect(work)
    travel(work, Path(sys.argv[2]))
    publish(work)
