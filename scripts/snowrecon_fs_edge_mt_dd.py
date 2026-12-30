"""Dated diligence for the four lidar-confirmed Montana forest-edge cards."""

import gzip
import json
from collections import Counter
from urllib.parse import urlsplit
from unittest.mock import patch
from concurrent.futures import ThreadPoolExecutor

import requests
import shapely as sh
from shapely.ops import transform

import snowrecon_dd_mt as dd

ROOT = dd.ROOT
DECK = ROOT / "docs/snowrecon_us/fs-edge"
WORK = ROOT / ".west/fsdd"
OUT = DECK / "mt/diligence.json"


def sites():
    return [
        dict(
            r,
            key=r["snowrecon_id"],
            ids=[k.split(":")[1] for k in r["lots"]],
            state="MT",
            counties=[r["area"][:-4]],
        )
        for r in dd.read(DECK / "mt.json")["rows"]
        if r["tier"] == "pass" and r["lidar_class"] == "confirmed"
    ]


def collect():
    WORK.mkdir(parents=True, exist_ok=True)
    dd.winter.WORK = WORK
    dd.guard()
    rows = sites()
    dd.winter_routes(rows)
    for r in rows:
        with patch.object(
            dd,
            "FORESTS",
            [
                "https://www.fs.usda.gov/r01/"
                + {
                    "Missoula": "lolo",
                    "Gallatin": "custergallatin",
                    "Park": "custergallatin",
                    "Meagher": "helena-lewisclark",
                }[r["counties"][0]]
                + "/projects"
            ],
        ):
            dd.save(WORK / (r["key"] + ".projects"), dd.projects(r))


def coverage(p, geoms):
    union = sh.union_all(geoms)
    area = union.area
    assert area <= p.area * (1 + 1e-10)
    return dict(overlap_m2=min(area, p.area), percent=min(100, 100 * area / p.area))


def local_pad(r):
    import fiona
    from pyproj import Transformer
    from snowrecon_fs_edge_mt import belt, edge

    archive = belt.CACHE / "mt.zip"
    assert edge.us.file_digest(archive) == belt.PAD_SHA
    layer = "PADUS4_0Easement_State_MT"
    with fiona.open(
        "/vsizip/" + str(archive) + "/PADUS4_0_StateMT.gdb", layer=layer, include_fields=["NCED_UID"]
    ) as src:
        p = transform(
            Transformer.from_crs(4326, src.crs, always_xy=True).transform,
            sh.geometry.shape(r["geometry"]),
        )
        all_hits, linked = [], []
        for feat in src.filter(bbox=p.bounds):
            hit = p.intersection(sh.make_valid(sh.geometry.shape(feat.geometry)))
            if hit.area:
                all_hits.append(hit)
                if feat.properties["NCED_UID"]:
                    linked.append(hit)
    return dict(
        url=belt.PAD_URL,
        sha256=belt.PAD_SHA,
        layer=layer,
        area_m2=p.area,
        pad=coverage(p, all_hits),
        nced_linked=coverage(p, linked),
    )


def overlay(r, k):
    p, _, fwd, _ = dd.winter.frame(r)
    args = dict(
        f="geojson",
        geometryType="esriGeometryEnvelope",
        geometry=",".join(map(str, sh.geometry.shape(r["geometry"]).bounds)),
        inSR=4326,
        outSR=4326,
        spatialRel="esriSpatialRelIntersects",
        where="Category='Easement'" if k == "pad_4_1" else "1=1",
        outFields="OBJECTID,DeedRef" if k == "state" else "OBJECTID",
        returnGeometry="true",
    )
    url = dd.LAYERS[k] + "/query"

    def get(params):
        res = requests.get(url, params=params, timeout=30)
        res.raise_for_status()
        obj = res.json()
        if "error" in obj or obj.get("exceededTransferLimit"):
            raise ValueError(obj.get("error", {}).get("code", "incomplete"))
        return obj

    evidence = dict(url=url, query=args)
    try:
        n = get(dict(args, f="json", returnCountOnly="true", returnGeometry="false"))["count"]
        features = get(args)["features"] if n else []
        if len(features) != n:
            raise ValueError("count mismatch")
        hits = []
        refs = 0
        for feat in features:
            geom = sh.make_valid(transform(fwd, sh.geometry.shape(feat["geometry"])))
            hit = p.intersection(geom)
            if hit.area:
                hits.append(hit)
                refs += bool(feat["properties"].get("DeedRef"))
        evidence.update(
            status="checked", count=n, intersections=len(hits), area_m2=p.area, **coverage(p, hits)
        )
        if k == "state":
            evidence.update(deed_reference_count=refs)
    except (requests.RequestException, ValueError, KeyError) as e:
        evidence.update(
            status="unavailable", reason="service quota (429)" if str(e) == "429" else type(e).__name__
        )
    dd.save(WORK / (r["key"] + "." + k), evidence)
    print(r["area"], k, evidence.get("percent"), evidence.get("deed_reference_count"), flush=True)


def overlays():
    with ThreadPoolExecutor(3) as pool:
        list(
            pool.map(
                lambda pair: overlay(*pair),
                [(r, k) for r in sites() for k in ["state", "mlr", "pad_4_1"]],
            )
        )


def neighbors(r, ledger):
    from snowrecon_fs_edge_corners import rank
    from snowrecon_owner_blocks import groups

    cell = next(c for c in ledger if c["fit"]["cell"] == int(r["key"].split("-")[1]))
    block = next(b for b in cell["blocks"] if b["block_id"] == r["block_id"])
    lots = block["lots"]
    assert cell["parity"] and block["query_counts"] and block["truncated_acres"] == 0
    assert all(
        not v["unidentified_neighbors"] and set(v["same"]) == set(v["neighbors"]) & lots.keys()
        for v in lots.values()
    )
    valid = {k for k, v in lots.items() if not v.get("outcome")}
    graph = {k: set(lots[k]["same"]) & valid for k in valid}
    expected = {x for x in groups(graph, valid & set(block["roots"])) if len(x) <= 3}
    layouts = [x for x in cell["layouts"] if x["block_id"] == block["block_id"]]
    assert expected == {tuple(sorted(x["lots"])) for x in layouts if len(x["lots"]) <= 3}
    candidates = [x for x in layouts if x.get("site_reference") == r["key"]]
    assert min(candidates, key=rank)["snowrecon_id"] == r["key"]
    adjacent = set().union(*(set(lots[k]["neighbors"]) for k in r["lots"])) - set(r["lots"])
    return dict(
        block_id=block["block_id"],
        block_lots=len(lots),
        direct_neighbors=len(adjacent),
        same_block_neighbors=len(adjacent & lots.keys()),
        eligible=len(valid),
        checked_one_to_three=len(expected),
        smaller_new_passes=sum(x["tier"] == "pass" and len(x["lots"]) < len(r["lots"]) for x in layouts),
        by_size={
            str(i): dict(Counter(x["tier"] for x in layouts if len(x["lots"]) == i)) for i in range(1, 6)
        },
    )


def listings(rows):
    inputs = [
        "listings.json",
        *dd.read(ROOT / "docs/shards/manifest.json")["countries"]["USA"]["shards"],
    ]
    # Google map pins in mt_parcels can include entire inferred neighboring
    # holdings. They are neither listing URLs nor evidence of an offer.
    corpus = {}
    for path in inputs:
        for v in dd.read(ROOT / "docs" / path):
            if v.get("cf") != "USA" or not v.get("u"):
                continue
            host = urlsplit(v["u"]).hostname
            if host in ("www.google.com", "maps.google.com", "google.com"):
                continue
            x, y = v.get("lon"), v.get("lat")
            pid = (v.get("mt_parcel") or {}).get("id")
            if pid or (x and y and -116.1 < x < -104 and 44.3 < y < 49.05):
                corpus[v["u"]] = (pid, sh.Point(x, y) if x and y else None)
    cache = dd.read(ROOT / "data/mt_parcels.json")
    result = {}
    for r in rows:
        g = sh.geometry.shape(r["geometry"])
        hits = sum(pid in r["ids"] or bool(pt and g.covers(pt)) for pid, pt in corpus.values())
        overlaps = [
            url
            for url, v in cache.items()
            if v.get("geom") and sh.geometry.shape(v["geom"]).intersection(g).area > 0
        ]
        result[r["key"]] = dict(
            records=len(corpus),
            id_or_point_hits=hits,
            cached_candidate_hits=sum(url in corpus for url in overlaps),
            excluded_map_pins=sum(urlsplit(url).hostname == "www.google.com" for url in overlaps),
            inputs=inputs,
        )
    return result


def fields(site):
    p = site["easements"]
    local = p["pad_4_0"]
    state = p["state"]
    winter = site["winter"]
    project = site["projects"]["sources"][1]
    sale = site["listing_search"]
    exchange = (
        "county mentioned, parcel link unverified"
        if project.get("county_mentions")
        else (
            "no county match in DNRC notices" if project["status"] == "checked" else "notice unavailable"
        )
    )
    refs = state.get("deed_reference_count")
    deed = f"{refs} mapped deed references, review instruments" if refs else "recorder review needed"
    easements = (
        f"PAD-US 4.0 {local['pad']['percent']:.4f}% · NCED-linked {local['nced_linked']['percent']:.4f}%"
    )
    for key, label in [("state", "MT"), ("mlr", "MLR")]:
        if p[key]["status"] == "checked":
            easements += f" · {label} {p[key]['percent']:.4f}%"
    plow = winter["nearest_published_plowed_m"]
    road = (
        f"{plow:,.1f} m to MDT winter service along mapped approach"
        if plow is not None
        else "no verified approach"
    )
    gap = winter["path"]["boundary_gap_m"]
    if gap:
        road += f" including {gap:,.1f} m off road"
    return dict(
        owner_type={"company_or_llc": "Company or LLC", "ranch_entity": "Ranch entity"}.get(
            site["type"], site["type"].replace("_", " ")
        )
        + " (inferred from DNRC, title unverified)",
        land_swap="unknown · " + exchange,
        deed_limits="unknown · " + deed,
        easement_map=easements,
        winter_road="unknown · " + road,
        sale_status=f"unknown · {sale['id_or_point_hits']} parcel or pin matches in {sale['records']:,} listing records",
    )


LABELS = ["Recorded owner type", "Land swap", "Deed limits", "Easements", "Winter road", "For sale"]


def attach():
    data = dd.read(OUT)
    cards = dd.read(DECK / "mt.json")
    handoff = dd.read(DECK / "mt/handoff_dd.json")
    lookup = {r["id"]: r for r in handoff["sites"]}
    for r in cards["rows"]:
        uid = r["snowrecon_id"]
        if uid not in data["sites"]:
            continue
        s = data["sites"][uid]
        assert (
            r["lots"] == s["lots"] == lookup[uid]["lots"]
            and r["lidar_class"] == "confirmed"
            and r["tier"] == "pass"
        )
        values = fields(s)
        lookup[uid].update(values)
        r["dd_date"] = data["as_of"]
        r["dd_lines"] = [label + " · " + value for label, value in zip(LABELS, values.values())]
    dd.save(DECK / "mt.json", cards)
    dd.save(DECK / "mt/handoff_dd.json", handoff)


def publish():
    rows = sites()
    # An end-of-name Co. token is a company indication, never proof of an LLC.
    with patch.dict(dd.CLASSES, {"company_or_llc": dd.CLASSES["company_or_llc"] + r"|\bCO$"}):
        classes, raw = dd.ownership(rows)
    listing = listings(rows)
    ledger = json.loads(gzip.decompress((DECK / "mt.ledger.json.gz").read_bytes()))
    evidence = {}
    for r in rows:
        key = r["key"]
        assert classes[key]["owners_count"] == 1

        def cached(ext):
            return dd.read(WORK / (key + "." + ext))

        evidence[key] = dict(
            lots=r["lots"],
            type=classes[key]["result"],
            neighbors=neighbors(r, ledger),
            easements=dict(
                pad_4_0=local_pad(r), state=cached("state"), mlr=cached("mlr"), pad_4_1=cached("pad_4_1")
            ),
            winter=cached("winter"),
            county_search=dd.read(WORK / (r["counties"][0] + ".catalog")),
            projects=cached("projects"),
            listing_search=listing[key],
        )
    data = dict(as_of=dd.TODAY, registry=dd.DNRC, sites=evidence)
    dd.privacy([data], raw)
    dd.save(OUT, data)
    attach()


if __name__ == "__main__":
    collect()
    overlays()
    publish()
