"""Sweet Grass evidence only. Use a private scratch directory and the existing R0 lidar grid."""

import itertools, json, sys
from pathlib import Path
import numpy as np
import shapely as sh
from shapely.ops import transform
from rasterio.features import geometry_mask
import snowrecon_sweetgrass as sg
from snowrecon_sweetgrass import route, audit
from shapely.ops import nearest_points, substring
import requests, subprocess
from concurrent.futures import ThreadPoolExecutor

W = Path(sys.argv[1]) if __name__ == "__main__" else None
D = route.read(sg.OUT)
CORE = ("base", "north", "west")
PLOTS = {k: sg.projected(r["geometry"]) for k, r in D["lots"].items()}


def acquire(work):
    claims = route.read(CLAIMS)
    for key, claim in claims.items():
        if set(key.split("+")).intersection(sg.IDS.values()) and claim["lane"] != "SWEET-GRASS-CLOSE":
            raise ValueError("Existing survey claim")
    sg.WORK = work
    audit.LIMIT = 2**31
    route.save(work / "base-north-west-east-south.json", D["source"]["products"])
    from unittest.mock import patch

    with patch.object(sg, "lots", return_value=PLOTS):
        sg.acquire()


def groups():
    for n in range(1, 6):
        for names in itertools.combinations(PLOTS, n):
            if set(names).intersection(CORE):
                yield names


def terrain(work):
    sg.WORK = work
    z, t = sg.grid()
    plots = {
        k: p.difference(sh.union_all([sg.projected(x["geometry"]) for x in D["lots"][k]["strips"]]))
        for k, p in PLOTS.items()
    }
    for names in groups():
        sg.guard()
        key = "-".join(names)
        output = work / (key + ".case")
        if output.exists():
            continue
        road = min(names, key=lambda k: D["rows"][k]["road_m"])
        p = sh.union_all([plots[k] for k in names])
        lon, lat = sg.co.mt.inverse(p.centroid.x, p.centroid.y)
        row = dict(
            rule="R0",
            lon=lon,
            lat=lat,
            geometry=sg.geo(p),
            floor_m=sg.BASE["floor_m"],
            road_m=D["rows"][road]["road_m"],
        )
        x, y, X, Y = p.buffer(15).bounds
        a, b = map(int, ~t * (x, Y))
        c, d = map(int, ~t * (X, y))
        sub = z[b : d + 1, a : c + 1]
        gt = t * Affine.translation(a, b)
        result = audit.analyse(row, (sub, gt))
        mask = geometry_mask([p], sub.shape, gt, invert=True)
        slope = np.degrees(np.arctan(np.hypot(*np.gradient(sub, gt.a))))
        run, sustained = route.terrain.steep_runs(sub, mask & (slope > 35), gt.a)
        assert run == result["steep_max_run_m"]
        ret = result["return_line"]

        def cell(point):
            x, y = ~gt * sg.co.mt.project(*point)
            return int(y) * sub.shape[1] + int(x)

        def hits(line):
            if not line:
                return None
            trace = sg.projected(sh.LineString(line["polyline"]).__geo_interface__)
            return int(
                (sustained & geometry_mask([trace], sub.shape, gt, all_touched=True, invert=True)).sum()
            )

        cat = None
        if ret and "base" in names:
            edges = route.links(sub, mask & ~sustained, p, gt)
            path = route.ascent(edges, sub, cell(ret["polyline"][-1]), cell(ret["polyline"][0]), 25)
            cat = route.describe(path, sub, gt, p, sg.co.mt.inverse)
            del edges
        result.update(
            road_lot=sg.IDS[road],
            road_m=row["road_m"],
            lots=[sg.IDS[k] for k in names],
            connected=p.geom_type == "Polygon",
            cat_hits=hits(cat),
            return_hits=hits(ret),
            cat_loop=cat,
            steep_margin_m=100 - run,
        )
        print(
            key,
            result["connected"],
            result["vertical_m"],
            result["return_m"],
            result["days"],
            result["failed"],
            result["cat_hits"],
            result["return_hits"],
            flush=True,
        )
        route.save(output, result)


ID = D["card"]["snowrecon_id"]
ROOT = sg.ROOT
DD = ROOT / "data/snowrecon_us_due_diligence"
SITE = route.read(DD / (ID + ".json"))
PATH = SITE["winter_access"]["path"]
FOOT = sh.union_all([PLOTS[k] for k in CORE])
TOWN = "https://sgcountymt.gov/government-departments/"
ROADS = TOWN + "other-departments/road-and-bridge/"
CLERK = TOWN + "county-govt/clerk-recorder/"
PIN = "d55919e40dac7125682db08fb18743298308db43"
OUT = sg.OUT.with_name("close.json")
CLAIMS = ROOT / "data/snowrecon_us_lidar_claims.json"
DATE = "2026-12-30"
FULL = "MB-" + "-".join(sorted(sg.IDS.values()))


def neighbors(work):
    sg.guard()
    envelope = transform(sg.co.mt.inverse, FOOT.buffer(35).envelope)
    params = dict(
        f="geojson",
        geometry=",".join(map(str, envelope.bounds)),
        geometryType="esriGeometryEnvelope",
        inSR=4326,
        outSR=4326,
        spatialRel="esriSpatialRelIntersects",
        outFields="PARCELID,PropType,OwnerName",
        returnGeometry="true",
    )
    data = requests.get(sg.co.DNRC + "/query", params=params, timeout=35).json()
    assert "features" in data and not data.get("properties", {}).get("exceededTransferLimit")

    def key(v):
        return v["properties"]["PARCELID"]

    base = next(v["properties"]["OwnerName"] for v in data["features"] if key(v) == sg.IDS["base"])
    assert base
    results = {}
    for v in data["features"]:
        g = sg.projected(v["geometry"])
        dist = g.distance(FOOT)
        if dist > 5:
            continue
        results[key(v)] = dict(
            geometry=v["geometry"],
            same_owner=v["properties"]["OwnerName"] == base,
            acres=g.area / sg.co.us.ACRE,
            prop_type=v["properties"]["PropType"],
            gap_m=dist,
        )
    route.save(work / "neighbors.json", results)


def maps():
    import snowrecon_access_rights as a

    layers = {
        k: v
        for k, v in a.MAPS.items()
        if k in ("row", "acq", "gtlf", "limited", "usfs", "mvum", "MDT", "fee", "plss")
    }
    routes = "https://gis.mtmdt.us/server/rest/services/MDTGIS/Routes/MapServer/"
    mt = "https://services.arcgis.com/qnjIrwR8z5Izc0ij/arcgis/rest/services/"
    layers.update(
        county=(mt + "Sweet_Grass_Dispatch_Update/FeatureServer/4", "OBJECTID,Road_Class"),
        state=(mt + "Montana_Cadastral_Framework/FeatureServer/0", "OBJECTID,EaseDate,GISAcreage"),
        plow=(
            "https://services6.arcgis.com/o8tYBvi7zCbkyszZ/arcgis/rest/services/Snow_Plow_Routes/FeatureServer/526",
            "OBJECTID,Class",
        ),
        mtlegacy=(sg.EASEMENTS["state"], "OBJECTID"),
        pad=(layers["fee"][0], "EHoldTyp,Des_Tp,Date_Est"),
        on=(routes + "0", "ROUTE_ID,STATE_MNT,SEASONAL"),
        off=(routes + "1", "ROUTE_ID,STATE_MNT,SEASONAL"),
        dnrc=(sg.co.DNRC, "PropType"),
        exchange=(
            "https://services6.arcgis.com/cGI8zn9Oo7U9dF6z/arcgis/rest/services/USFS_NEPA_ProjectBoundaries_2020/FeatureServer/0",
            "FID",
        ),
    )
    return layers


def lines():
    return [sg.projected(sh.LineString(x["line"]).__geo_interface__) for x in PATH["segments"]]


def fetch(work):
    sg.guard()
    layers = maps()
    extent = transform(
        sg.co.mt.inverse, sh.union_all([FOOT.buffer(1000), *lines()]).envelope.buffer(400)
    ).bounds

    def get(k):
        url, fields = layers[k]
        params = dict(
            f="geojson",
            where={"pad": "Category='Easement'", "fee": "Category='Fee'"}.get(k, "1=1"),
            outFields=fields,
            geometry=",".join(map(str, extent)),
            geometryType="esriGeometryEnvelope",
            inSR=4326,
            outSR=4326,
            spatialRel="esriSpatialRelIntersects",
            returnGeometry="true",
        )
        try:
            d = requests.get(url + "/query", params=params, timeout=30).json()
            assert not d.get("properties", {}).get("exceededTransferLimit")
            for v in d["features"]:
                v["properties"] = {a: b for a, b in v["properties"].items() if a in fields.split(",")}
            route.save(work / (k + ".geojson"), d)
        except requests.RequestException as e:
            if k not in ("usfs", "mvum"):
                raise
            route.save(work / (k + ".error"), type(e).__name__)

    with ThreadPoolExecutor(5) as pool:
        list(pool.map(get, layers))
    sections = [sg.projected(v["geometry"]) for v in route.read(work / "plss.geojson")["features"]]
    extent = transform(
        sg.co.mt.inverse,
        sh.union_all([g for g in sections if g.intersects(sh.union_all([*lines(), FOOT]))]),
    ).bounds
    for k in ("row", "acq"):
        layers[k + "_sections"] = layers[k]
        get(k + "_sections")


def layers(work):
    data = {}
    sources = {}
    for k, (url, fields) in maps().items():
        path = work / (k + ".geojson")
        if k in ("row", "acq"):
            path = work / (k + "_sections.geojson")
        if not path.exists():
            assert k in ("mvum", "usfs")
            sources[k] = dict(
                url=url, status="not_checked", reason=(work / (k + ".error")).read_text().strip('"')
            )
            continue
        data[k] = [(sg.projected(f["geometry"]), f["properties"]) for f in route.read(path)["features"]]
        sources[k] = dict(url=url, status="checked", count=len(data[k]))
    for k in ("row", "acq", "exchange", "gtlf", "limited", "plow"):
        assert not data[k], k
    return data, sources


def route_segments(data):
    """Split source chainage at corridor intersections. Centerlines do not grant rights."""
    roads = lines()
    start = nearest_points(FOOT, sh.Point(roads[0].coords[0]))
    gap = sh.LineString(start)
    classes = {}
    for g, a in data["dnrc"]:
        tax = a["PropType"] in ("Vacant Land", "Improved Property")
        if tax:
            classes.setdefault("taxable", []).append(g)
    private = sh.union_all(classes["taxable"])
    parts = []
    for i, line in enumerate([gap] + roads):
        pieces = []
        for k in ("county", "on", "off", "MDT"):
            for g, r in data[k]:
                pieces.append((k, r, line.intersection(g.buffer(12))))
        cuts = {0.0, line.length}
        for _, _, geom in pieces + [("land", None, line.intersection(private))]:
            for part in sh.get_parts(geom):
                if part.geom_type == "LineString" and part.length:
                    cuts.update(line.project(sh.Point(part.coords[j])) for j in (0, -1))
        cuts = sorted(cuts)
        scale = (PATH["boundary_gap_m"] if i == 0 else PATH["segments"][i - 1]["length_m"]) / line.length
        for a, b in zip(cuts, cuts[1:]):
            if b - a < 1e-7:
                continue
            mid = line.interpolate((a + b) / 2)
            matches = {k: r for k, r, g in pieces if mid.distance(g) < 1e-6}
            state = i == len(roads) and "on" in matches and "MDT" in matches
            juris = (
                "state highway"
                if state
                else (
                    "private land gap"
                    if i == 0
                    else (
                        "off-system, maintenance unknown"
                        if "off" in matches
                        else (
                            "county inventory, jurisdiction unknown"
                            if "county" in matches
                            else "unknown"
                        )
                    )
                )
            )
            info = dict(
                path_index=i - 1,
                jurisdiction=juris,
                inventory=matches,
                land="taxable parcel" if private.covers(mid) else "unverified",
                winter="plowed" if state else "unknown",
                legal="public_road" if state else "unknown",
            )
            if parts and all(parts[-1][k] == v for k, v in info.items()):
                parts[-1]["length_m"] += (b - a) * scale
                parts[-1]["end_m"] = b * scale
            else:
                parts.append(dict(info, start_m=a * scale, end_m=b * scale, length_m=(b - a) * scale))
    for r in parts:
        i = r["path_index"]
        line = gap if i == -1 else roads[i]
        scale = line.length / (PATH["boundary_gap_m"] if i == -1 else PATH["segments"][i]["length_m"])
        piece = substring(line, r["start_m"] * scale, r["end_m"] * scale)
        r["sections"] = sorted(a["FRSTDIVID"] for g, a in data["plss"] if g.intersects(piece))
        r["mlrs"] = "no_case_found"
    total = sum(r["length_m"] for r in parts)
    assert abs(total - SITE["winter_road_evidence"]["total_m"]) < 0.01
    return dict(
        segments=parts,
        total_m=total,
        legal="no_public_access_found" if any(x["legal"] == "unknown" for x in parts) else "public_road",
        winter="unknown" if any(x["winter"] == "unknown" for x in parts) else "plowed",
        nearest_published_plowed_m=SITE["winter_access"]["nearest_published_plowed_m"],
        evidence="12 m centerline match. County dispatch classes are not confirmed maintenance classes. No public right established across taxable land. Last state segment has MDT winter service level 4.",
    )


def nced(work):
    import io
    from PIL import Image

    url = "https://server5.tplgis.org/arcgis5/rest/services/National/NCED_CompleteDB/MapServer/export"
    area = transform(sg.co.mt.inverse, FOOT.buffer(1000)).bounds
    extent = (
        sh.union_all([sh.box(*area), transform(sg.co.mt.inverse, sh.union_all(lines()))])
        .buffer(0.003)
        .bounds
    )
    for k, b in [("nced-buffer", area), ("nced-control", extent)]:
        path = work / (k + ".png")
        if not path.exists():
            params = dict(
                f="image",
                bbox=",".join(map(str, b)),
                bboxSR=4326,
                imageSR=4326,
                size="1600,1200",
                format="png32",
                transparent="true",
                layers="show:0",
            )
            path.write_bytes(requests.get(url, params=params, timeout=24).content)
        assert bool(Image.open(path).convert("RGBA").getchannel("A").getbbox()) == (k == "nced-control")
    return dict(
        url=url,
        status="checked",
        bounds=area,
        layer=0,
        size=[1600, 1200],
        visible_pixels=0,
        control_nonempty=True,
        caveat="Archived map only. Vector queries returned ArcGIS 400. NCED stopped updates in January 2025.",
        notice="https://conservationeasement.us/downloads/",
    )


def easements(work, data):
    buffer = FOOT.buffer(1000)
    assert all(not g.intersects(buffer) for layer in ("state", "mtlegacy") for g, _ in data[layer])
    hits = [(g, a) for g, a in data["pad"] if g.intersects(buffer)]
    (only,) = hits
    g, r = only
    return dict(
        status="checked",
        state_1km_hits=0,
        nced=nced(work),
        terms="terms_not_public",
        type=r["Des_Tp"],
        holder_class=r["EHoldTyp"],
        year=r["Date_Est"],
        acres=g.area / sg.co.us.ACRE,
        overlap_m2=g.intersection(FOOT).area,
        easement_pct=100 * g.intersection(FOOT).area / FOOT.area,
        lot_overlap_m2={sg.IDS[k]: g.intersection(p).area for k, p in PLOTS.items()},
        route_overlap_m=sh.union_all([*lines()]).intersection(g).length,
        reservation_link="Unknown. Verify the legal description against the reported 1.03-acre reservation.",
    )


def close_title(work, data):
    snapshot = json.loads(
        subprocess.check_output(
            ["git", "show", PIN + ":data/snowrecon_us_due_diligence/" + FULL + ".title.json"]
        )
    )
    results = {}
    for k, p in PLOTS.items():
        divisions = {
            a["FRSTDIVID"]: p.intersection(g).area for g, a in data["plss"] if p.intersection(g).area > 0
        }
        section = max(divisions, key=divisions.get)
        code = section[-3:-1]
        assert section == "MT200020N0120E0SN" + sg.IDS[k][6:8] + "0"
        # Replay the manually checked public Advanced Search snapshot when offline.
        file = work / ("glo" + code + ".json")
        if not file.exists():
            saved = route.read(OUT)["title"]["glo"][sg.IDS[k]]
            assert saved["section"] == section
            results[sg.IDS[k]] = dict(saved, share=divisions[section] / p.area, sections_m2=divisions)
            continue
        hit = route.read(file)
        assert int(hit["total"]) == len(hit["rows"]) and all(r["hits"] > 0 for r in hit["rows"])
        for r in hit["rows"]:
            r["url"] = "https://glorecords.blm.gov/s/advanced-search#/searchresults?documentid=" + r.pop(
                "id"
            )
        results[sg.IDS[k]] = dict(
            section=section,
            share=divisions[section] / p.area,
            sections_m2=divisions,
            status="glo_matched" if hit["rows"] else "no_glo_record",
            **hit
        )
    return dict(
        glo=results,
        subsurface=snapshot["subsurface"],
        subsurface_revision=PIN,
        listing=snapshot["listing_match"]["result"],
        sale_status="unknown",
        deed=dict(status="not_available_public", url=CLERK, draft="sweet_grass_recorder.md"),
        exchange=dict(
            status="checked",
            basis="Forest Service exchange patent on section 8. Closing, deed limits and recording unverified.",
            project=dict(url=sg.EXCHANGE, status="not_checked", http=403),
            sopa=dict(url="https://www.fs.usda.gov/sopa/", status="not_checked", http=403),
            trust=dict(
                url="https://dnrc.mt.gov/TrustLand/land-transactions-easements/land-exchanges",
                status="checked",
                result="No Sweet Grass or Crazy Mountains match in published notices",
            ),
            mlrs_acquisitions=0,
            usfs_2020_archive=0,
        ),
        resort_check="pending (owned elsewhere)",
    )


def classify(r):
    if r["connected"] and set(r["failed"]) == {"steep"} and r["cat_hits"] == r["return_hits"] == 0:
        return "confirmed_with_steep_review"
    return r["strict_status"]


METHOD = (
    "MT DNRC parcel group equality in memory. Retain contacts and gaps up to 5 m. "
    "R0 on USGS 1 m lidar sampled on the benchmark 3 m grid. Remove public strips. "
    "For connected clear loops on up to three lots, prefer all R0 gates clear, then mapped "
    "road contact, fewer lots, smaller road gap and longer return. Published service follows "
    "the benchmark road from the same start on East."
)


def road_ranking(layouts):
    def rank(key):
        r = layouts[key]
        return (r["status"] != "confirmed", r["road_m"] > 0, len(r["lots"]),
                r["road_m"], -r["return_m"], key)

    return sorted(
        (k for k, r in layouts.items()
         if len(r["lots"]) <= 3 and r["connected"]
         and r["cat_hits"] == r["return_hits"] == 0
         and r["status"] in ("confirmed", "confirmed_with_steep_review")),
        key=rank,
    )


def comparison(work):
    results = {}
    for names in groups():
        key = "-".join(names)
        r = route.read(work / (key + ".case"))
        nearest = SITE["winter_access"]["nearest_published_plowed_m"]
        if "east" in names:
            assert PLOTS["east"].covers(sh.Point(lines()[0].coords[0]))
            nearest -= PATH["boundary_gap_m"]
        elif "base" not in names:
            nearest = None
        r["nearest_published_plowed_m"] = nearest
        if not r["connected"]:
            reason = "No continuous shared edge without the base. Combined figures are diagnostic only."
        elif set(r["failed"]) - {"steep"}:
            reason = "Other R0 misses. See exact gate margins."
        elif r["cat_hits"] != 0 or r["return_hits"] != 0:
            reason = "No verified clear loop."
        elif len(names) > 3:
            reason = "Additional lots do not improve the return or road gap."
        elif key == "base-east":
            reason = "Two lots reach the mapped road and clear every R0 gate."
        elif key == "base-east-south":
            reason = "South adds capacity but no return or road improvement over Base + East."
        elif "north" not in names:
            reason = "Shorter intermediate return and less vertical than the north alternatives."
        elif "east" not in names:
            reason = "Same return, but 749.45 m short of the road. West adds capacity."
        else:
            reason = "Longer return with mapped road contact. North requires steep terrain review."
        r["reason"] = reason
        r["strict_status"] = r["status"]
        r["status"] = classify(r)
        for item in ("cat", "tracked", "return_line", "cat_loop"):
            obj = r.get(item)
            if obj:
                obj.pop("grade_deg", None)
                if key not in ("base-east", "base-north-east", "base-north-west") or item not in (
                    "return_line",
                    "cat_loop",
                ):
                    obj.pop("polyline", None)
        results[key] = r
    return results


def publish(work):
    sg.guard()
    data, sources = layers(work)
    neighbors = route.read(work / "neighbors.json")
    assert {k for k, r in neighbors.items() if r["same_owner"]} == set(sg.IDS.values())
    current = {k: sg.projected(neighbors[sg.IDS[k]]["geometry"]) for k in CORE}
    for key, x in neighbors.items():
        p = sg.projected(x.pop("geometry"))
        x["basis"] = (
            "benchmark"
            if key in [sg.IDS[q] for q in CORE]
            else "same private block" if x["same_owner"] else "different recorded group"
        )
        x["edges"] = {
            sg.IDS[k]: dict(
                gap_m=p.distance(current[k]),
                common_m=p.boundary.intersection(current[k].boundary).length,
            )
            for k in CORE
            if sg.IDS[k] != key and p.distance(PLOTS[k]) <= 5
        }
    layouts = comparison(work)
    assert len(layouts) == 28 and len(neighbors) == 15
    assert layouts["base-north-east"]["cat_hits"] == layouts["base-north-east"]["return_hits"] == 0
    access = route.read(ROOT / "docs/snowrecon_access.json")
    rows = route.read(ROOT / "docs/snowrecon_us/owner-blocks/layouts.json")["rows"]
    variants = {}
    for row in rows:
        lots = row["parcel"].split(" + ")
        if not set(lots).intersection(sg.IDS.values()):
            continue
        assert set(lots) <= set(sg.IDS.values())
        key = row["snowrecon_id"]
        variants[key] = dict(
            lots=lots,
            owner_type=SITE["owner_type"]["result"],
            getting_there={
                label: access["plots"][key][2 * i + 1] / 10
                for label, i in zip(
                    ("airstrip", "public", "airline", "major", "town", "city_50k", "city_100k"),
                    (0, 1, 3, 5, 6, 9, 10),
                )
            },
        )
    result = dict(
        checked_on=DATE,
        benchmark=ID,
        scope="Published tiers unchanged. See licensed instruments for rights.",
        road_draft="sweet_grass_roads.md",
        owner_type=SITE["owner_type"]["result"],
        same_owner=True,
        method=METHOD,
        boundary={
            k: [{a: b for a, b in strip.items() if a != "geometry"} for strip in v["strips"]]
            for k, v in D["lots"].items()
        },
        preferred=road_ranking(layouts)[0],
        neighbors=neighbors,
        variants=variants,
        source=route.read(work / "source.json"),
        lidar_bytes=int((work / "bytes").read_text()),
        sources=sources,
        roads_page=ROADS,
        route=route_segments(data),
        easements=easements(work, data),
        title=close_title(work, data),
        layouts=layouts,
    )
    route.save(OUT, result)
    # Canonical supplement for downstream verdicts without overwriting older pinned diligence.
    index = {}
    for key, variant in variants.items():
        index[key] = dict(
            source=str(OUT.relative_to(ROOT)),
            checked_on=DATE,
            **variant,
            neighbors=dict(status="checked", direct_neighbors=len(neighbors) - 3, scope="benchmark"),
            sale_status="unknown",
            resort_check=result["title"]["resort_check"]
        )
    route.save(DD / "sweet-grass-close.json", index)
    print(result["easements"], [k for k, v in variants.items() if not v["getting_there"]])
    claims = route.read(CLAIMS)
    key = "+".join(sorted(sg.IDS.values()))
    assert not any(set(k.split("+")).intersection(sg.IDS.values()) for k in claims if k != key)
    claims[key] = dict(
        lane="SWEET-GRASS-CLOSE",
        source=str(OUT.relative_to(ROOT)),
        id=FULL,
        status=layouts["-".join(sg.IDS)]["status"],
    )
    CLAIMS.write_text(json.dumps(claims, indent=2, ensure_ascii=False) + "\n")


if __name__ == "__main__":
    if sys.argv[2] == "acquire":
        W.mkdir(exist_ok=True)
        neighbors(W)
        acquire(W)
        fetch(W)
    if sys.argv[2] == "terrain":
        terrain(W)
    if sys.argv[2] == "publish":
        publish(W)
