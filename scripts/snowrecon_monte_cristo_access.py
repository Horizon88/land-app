"""Trace two UGRC road chains from the #353 lidar road end. No title inference."""

import json
from pathlib import Path

import requests
from pyproj import Transformer
from shapely.geometry import Point, shape
from shapely.ops import linemerge, transform, unary_union

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data"
OUTPUT = DATA / "snowrecon_monte_cristo_access.json"
SITE = "FSE-MonteCristo-UT-17B604A7DF525E36"
UT = "https://services1.arcgis.com/99lidPhWCzftIe9K/arcgis/rest/services/"
DOT = "https://services.arcgis.com/pA2nEVnB6tquxgOW/arcgis/rest/services/"
XY = Transformer.from_crs(4326, 32612, always_xy=True).transform
CHAINS = [
    [82937, 82160, 84386, 82167, 82684, 84127, 151733],
    [82937, 82160, 84386, 82181, 80615, 151733],
]


def build(date):
    row = next(
        r
        for r in json.loads((DATA / "snowrecon_us_lidar_fsedge_ut.json").read_text())[
            "rows"
        ]
        if r["id"] == SITE
    )
    source = row["diligence"]
    end = row["metrics"]["private_road"]["route"]["polyline"][-1]
    start = Point(*XY(*end))
    queries = {}

    def fetch(label, url, fields, where="1=1", bounded=False):
        params = dict(where=where, outFields=fields, outSR=4326, f="geojson")
        if bounded:
            params.update(
                geometryType="esriGeometryEnvelope",
                geometry="-111.423,41.455,-111.405,41.484",
                inSR=4326,
            )
        url += "/query"
        result = requests.get(url, params=params, timeout=45).json()
        if result.get("properties", {}).get("exceededTransferLimit") or result.get(
            "exceededTransferLimit"
        ):
            raise ValueError("Incomplete service response")
        features = result["features"]
        count = requests.get(
            url, params=dict(params, f="json", returnCountOnly="true"), timeout=45
        ).json()
        if count["count"] != len(features):
            raise ValueError("Incomplete feature count")
        queries[label] = dict(url=url, params=params, count=len(features))
        return [
            (f["properties"], transform(XY, shape(f["geometry"]))) for f in features
        ]

    roads = {
        p["OBJECTID"]: (p, g)
        for p, g in fetch(
            "roads",
            UT + "UtahRoads/FeatureServer/0",
            "OBJECTID,STATUS,CARTOCODE,ACCESSCODE,DOT_RTNAME",
            bounded=True,
        )
    }
    parcels = fetch(
        "parcels", source["class_source"], "PARCEL_ID,OWN_TYPE,OBJECTID", bounded=True
    )
    signs = fetch(
        "posts",
        DOT + "Physical_Location_of_Reference_Post_Open_Data_RP/FeatureServer/3",
        "OBJECTID,ROUTE_ID,LEGEND_NUM",
        "ROUTE_ID='0039PM'",
    )
    snow = fetch(
        "priority",
        DOT + "sn_gdb/FeatureServer/0",
        "objectid,roadname,routepriority,snowroutesegmentid,servicestatus",
        "roadname='0039PM'",
    )
    junction = Point(roads[151733][1].coords[0])
    assert roads[328474][0]["DOT_RTNAME"] == "0039P"
    assert junction.distance(roads[328474][1]) < 5
    routes = []
    site = {x.split(":")[1] for x in row["lots"]}
    for chain in CHAINS:
        parts = [roads[i][1] for i in chain]
        line = linemerge(parts)
        assert line.geom_type == "LineString" and line.is_simple
        assert (
            junction.distance(line.boundary) < 0.01
            and start.distance(line.boundary) < 5
        )
        hits = []
        covered = []
        for p, polygon in parcels:
            cut = line.intersection(polygon)
            if cut.length > 0:
                covered.append(cut)
                hits.append(
                    dict(
                        fragment_id=p["OBJECTID"],
                        parcel=p["PARCEL_ID"],
                        site=p["PARCEL_ID"] in site,
                        land_class=p["OWN_TYPE"],
                        length_m=cut.length,
                    )
                )
        mapped = unary_union(covered).length
        routes.append(
            dict(
                chain=chain,
                length_m=line.length,
                hits=sorted(hits, key=lambda h: (h["parcel"], h["fragment_id"])),
                off_site_m=line.length
                - unary_union(
                    [line.intersection(g) for p, g in parcels if p["PARCEL_ID"] in site]
                ).length,
                unmapped_m=line.length - mapped,
                duplicate_coverage_m=sum(g.length for g in covered) - mapped,
            )
        )
    result = dict(
        site=SITE,
        date=date,
        sources=queries,
        crs="EPSG:32612",
        lidar_end=end,
        start_gap_m=start.distance(roads[82937][1].boundary),
        boundary_route_m=source["winter_road"]["unverified_m"],
        routes=routes,
        local_roads=[roads[i][0] for i in sorted(set(sum(CHAINS, [])))],
        winter_access="unknown",
        sale_status="unknown",
        land_swap="unknown",
        deed_limits="unknown",
        easement_rights="unknown",
        owner_type=source["owner_type"],
        land_class=source["own_type"],
    )
    for name, values in [("nearest_post", signs), ("priority_segment", snow)]:
        p, g = min(values, key=lambda pair: junction.distance(pair[1]))
        result[name] = dict(fields=p, offset_m=junction.distance(g))
    return result


if __name__ == "__main__":
    from datetime import date

    OUTPUT.write_text(json.dumps(build(date.today().isoformat()), indent=2) + "\n")
