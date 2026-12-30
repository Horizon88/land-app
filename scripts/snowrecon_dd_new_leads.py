"""Evidence only for the six new western leads and two #324 replays."""

from concurrent.futures import ThreadPoolExecutor
from datetime import date
from functools import lru_cache
from pathlib import Path
from unittest.mock import patch
import json, os, shutil, subprocess
import fiona, requests, shapely as sh
from shapely.ops import transform
from pyproj import Transformer
import snowrecon_winter_access as winter
from snowrecon_winter_access_3 import indexed_match
from snowrecon_owner_blocks_west import OUT as BLOCKS, ROOT, read, save, URLS, KEYS, request, attach_pass_checks
import snowrecon_dd_west as west
from snowrecon_dd_west import (
    UDOT,
    SITLA,
    SEARCH,
    LINES,
    NCED,
    SOPA,
    NEPA,
    all_counties,
    cite,
    get,
    query,
    classify,
    register,
    page,
)

WORK = Path(os.environ["DD_NEW_WORK"]) if "DD_NEW_WORK" in os.environ else Path("/tmp/dd-new-leads")
OUT = ROOT / "data/snowrecon_us_due_diligence"
DISPLAY = ROOT / "docs/snowrecon_us/dd-new-leads.json"
BASE = "870000d20bf5f4ebf160d1d7293bba8b2850fa31"
MT = "01a6ba376b3d7d18de3d97986f068f9a1b41fd16"
PENDING = "ca5e0f6865ab3b59e6be7a2f5efc979c61cbbfba"
TODAY = date.today().isoformat()
GIT = "https://github.com/Horizon88/land-app/blob/"
PAD41 = "https://services.arcgis.com/v01gqwM5QqNysAAi/arcgis/rest/services/Manager_Name_PADUS/FeatureServer/0"


def guard():
    space = shutil.disk_usage(ROOT).free
    used = sum(f.stat().st_size for f in WORK.rglob("*") if f.is_file())
    if space < 5 * 2**30 or used > 300 * 2**20:
        raise RuntimeError("disk guard")
    return space, used


def pinned(commit, file):
    return json.loads(subprocess.check_output(["git", "show", commit + ":" + file], cwd=ROOT))


@lru_cache(None)
def sites():
    rows = []
    for st in ["id", "ut", "wa"]:
        for r in read(BLOCKS / st / "layouts.json")["rows"]:
            if not r["known_site_variant"]:
                rows.append(r)
    rows.sort(key=lambda r: r["tier"] not in ("pass", "discretion"))
    for deck in ["swan-bigbelt", "mtidwy-assemblies"]:
        rows.extend(
            r
            for r in read(ROOT / "docs/snowrecon_us" / deck / "index.json")["rows"]
            if r["snowrecon_id"] in ("MT-4F0A2806DDCABB41", "ASM-MT-BC680900DA48F490")
        )
    return [
        dict(
            r,
            id=r["snowrecon_id"],
            state=r["area"][-2:],
            county=r["area"][:-4],
            parcels=[s.strip() for s in r["parcel"].split("+")],
        )
        for r in rows
    ]


def frame(r):
    f = Transformer.from_crs(4326, 5070, always_xy=True).transform
    inv = Transformer.from_crs(5070, 4326, always_xy=True).transform
    return transform(f, sh.geometry.shape(r["geometry"])), f, inv


def listings():
    with patch.object(west, "sites", sites), patch.object(west, "BASE", BASE):
        return west.listings()


def conservation(r):
    p, fwd, inv = frame(r)
    q = dict(
        where="Category='Easement'",
        geometry=",".join(map(str, sh.geometry.shape(r["geometry"]).bounds)),
        geometryType="esriGeometryEnvelope",
        inSR=4326,
        outSR=4326,
        outFields="EHoldTyp,Des_Tp",
        returnGeometry="true",
        f="geojson",
    )
    endpoint = PAD41 + "/query"
    try:
        features = query(endpoint, q)["features"]
        hits = []
        for feature in features:
            g = sh.make_valid(transform(fwd, sh.geometry.shape(feature["geometry"]))).intersection(p)
            if not g.area:
                continue
            group = feature["properties"].get("EHoldTyp")
            hits.append(
                dict(
                    holder_class=(
                        group
                        if group in ("NGO", "FED", "STAT", "LOC", "TRIB", "PVT", "JNT")
                        else "unknown"
                    ),
                    type="PAD-US easement",
                    overlap_m2=g.area,
                    geometry=sh.geometry.mapping(transform(inv, g)),
                )
            )
        return dict(source=cite(endpoint, q, hits=len(features)), features=hits)
    except (KeyError, requests.RequestException, ValueError, TypeError):
        return dict(source=cite(endpoint, q, "PAD-US service unavailable or incomplete"), features=[])


def evidence_pages(state, county):
    forests = {
        "ID": ["r01/ipnf", "r01/nezperce-clearwater", "r04/payette"],
        "UT": ["r04/uwcnf"],
        "WA": ["r06/giffordpinchot", "r06/mbs"],
    }
    state_land = {
        "ID": "https://www.idl.idaho.gov/land/endowment-lands/land-exchanges/",
        "UT": "https://trustlands.utah.gov/land-exchanges/",
        "WA": "https://www.dnr.wa.gov/land-transactions",
    }
    sources = [register(state, county)]
    for u in [SOPA, NEPA, state_land[state]] + [
        "https://www.fs.usda.gov/" + s + "/projects" for s in forests[state]
    ]:
        text, err = page(u)
        sources.append(
            cite(
                u,
                dict(county=county, terms=["land exchange", "land acquisition"]),
                err or "Index only. Parcel-level notices unresolved.",
                county_and_term_on_page=(
                    bool(
                        county.lower() in text
                        and any(t in text for t in ["land exchange", "land acquisition"])
                    )
                    if not err
                    else None
                ),
            )
        )
    return sources


def prepare():
    guard()
    jobs = {"sales": (listings, ()), "nced": (page_check, (NCED,))}
    for r in sites():
        key = r["id"]
        jobs[key + ".pad"] = (conservation, (r,))
        if r["state"] == "MT":
            continue
        jobs[r["county"] + ".pages"] = (evidence_pages, (r["state"], r["county"]))
        for k, u in LINES.items():
            jobs[key + "." + k] = (west.spatial, (r, k, u))
        if r["state"] == "UT":
            for k in ["Dingell", "Recreation"]:
                jobs[key + "." + k] = (
                    west.spatial,
                    (
                        r,
                        k,
                        SITLA + k + ("/FeatureServer/0" if k == "Dingell" else "/MapServer/0"),
                        10000,
                    ),
                )

    def run(item):
        name, (fn, args) = item
        if not (WORK / name).exists():
            save(WORK / name, fn(*args))

    with patch.object(west, "frame", frame), ThreadPoolExecutor(8) as pool:
        list(pool.map(run, jobs.items()))


def page_check(url):
    text, reason = page(url)
    download = "https://www.usgs.gov/programs/gap-analysis-project/science/pad-us-data-download"
    if download in text:
        return cite(
            url,
            "Public conservation easement download",
            directs_to=download,
            role="NCED directs downloads to PAD-US",
        )
    return cite(
        url,
        "Public conservation easement download",
        reason or "No independent parcel overlay verified from download page",
    )


PIERCE = "https://services.arcgis.com/Vf718JZV3goJ8GJT/arcgis/rest/services/Roads/FeatureServer/0"


def winter_path(r):
    sources = []
    paths = []
    state = r["state"]
    p, bounds, fwd, inv = winter.frame(r)
    names = {"ID": ["ITD reporting"], "UT": ["UDOT"], "WA": ["WSDOT"]}[state].copy()
    if r["county"] == "King":
        names.append("King sanding")
    elif r["county"] == "Pierce":
        names.append("Pierce plow")
    else:
        args = dict(q=r["county"] + ' County snow plow AND type:"Feature Service"', f="json", num=100)
        try:
            sources.append(cite(SEARCH, args, hits=query(SEARCH, args)["total"], role="catalog only"))
        except (requests.RequestException, ValueError, KeyError):
            sources.append(cite(SEARCH, args, "county catalog unavailable"))
    network = None
    for name in names:
        source, lines = winter.source(name, bounds)
        if source["status"] != "checked":
            source.update(status="not_checked", reason="service unavailable or incomplete")
        sources.append(source)
        if not lines or source["role"] != "maintenance":
            continue
        try:
            if network is None:
                network, logs = winter.roads(bounds, fwd)
                sources.extend(logs)
            match = winter.match
            with patch.object(
                winter,
                "match",
                lambda rows, features, classes: indexed_match(
                    rows, features, winter.CLASSES[:3] if name == "Pierce plow" else classes, match
                ),
            ):
                paths.append(
                    winter.approach(
                        network,
                        p,
                        [transform(fwd, sh.geometry.shape(line)) for line in lines],
                        source,
                        inv,
                    )
                )
        except (requests.RequestException, ValueError, IndexError, fiona.errors.DriverError):
            source.update(status="not_checked", reason="network unavailable")
    for s in sources:
        s["date"] = TODAY
    best = min(
        paths,
        key=lambda x: (
            x["nearest_published_plowed_m"]
            if x["nearest_published_plowed_m"] is not None
            else float("inf")
        ),
        default={},
    )
    checked = best.get("nearest_published_plowed_m") is not None
    return dict(
        status="checked" if checked else "not_checked",
        reason=(
            None
            if checked
            else "No matched published plow segment. Reporting and sanding alone do not verify service."
        ),
        value=best.get("access_winter_status", "unknown"),
        nearest_published_plowed_m=best.get("nearest_published_plowed_m"),
        path=best,
        sources=sources,
    )


def winters():
    extra = {
        "UDOT": (UDOT, "routepriority IN ('1','2','3')", "routepriority"),
        "Pierce plow": (PIERCE, "SnowPlowRoads IN ('Primary','Secondary')", "SnowPlowRoads"),
    }
    with patch.object(winter, "WORK", WORK), patch.object(winter, "guard", guard), patch.object(
        winter, "counties", all_counties
    ), patch.dict(winter.LAYERS, extra), patch.object(winter, "SERVICE", winter.SERVICE | set(extra)):
        for r in sites()[:6]:
            dest = WORK / (r["id"] + ".winter")
            if not dest.exists():
                save(dest, winter_path(r))
            print(r["id"], read(dest)["value"], read(dest)["nearest_published_plowed_m"], flush=True)


def pad40():
    catalog = "https://www.sciencebase.gov/catalog/item/652d4f80d34e44db0e2ee45c"
    data = get(catalog, dict(format="json"), timeout=30).json()
    for st in ["ID", "UT", "WA", "MT"]:
        rows = [r for r in sites() if r["state"] == st]
        if all((WORK / (r["id"] + ".pad40")).exists() for r in rows):
            continue
        archive = next(x for x in data["files"] if x["name"] == f"PADUS4_0_State_{st}_GDB.zip")
        url = archive["downloadUri"]
        local = winter.a.mt.CACHE / "payette" / archive["name"]
        temp = WORK / archive["name"]
        layer = "PADUS4_0Easement_State_" + st
        try:
            if not local.exists():
                local = temp
                with requests.get(url, stream=True, timeout=60) as response, local.open("wb") as out:
                    response.raise_for_status()
                    for part in response.iter_content(2**20):
                        guard()
                        out.write(part)
            if local.stat().st_size != archive["size"]:
                raise ValueError("incomplete file")
            with fiona.open(
                "/vsizip/" + str(local) + "/PADUS4_0_State" + st + ".gdb",
                layer=layer,
                include_fields=["EHoldTyp", "NCED_UID"],
            ) as ds:
                fwd = Transformer.from_crs(4326, ds.crs, always_xy=True).transform
                inv = Transformer.from_crs(ds.crs, 4326, always_xy=True).transform
                for r in rows:
                    p = transform(fwd, sh.geometry.shape(r["geometry"]))
                    hits = []
                    for x in ds.filter(bbox=p.bounds):
                        cut = sh.make_valid(sh.geometry.shape(x.geometry)).intersection(p)
                        if not cut.area:
                            continue
                        holder = x.properties["EHoldTyp"]
                        hits.append(
                            dict(
                                type="PAD-US 4.0 easement",
                                holder_class=(
                                    holder
                                    if holder in ("FED", "NGO", "LOC", "STAT", "PVT", "TRIB", "JNT")
                                    else "unknown"
                                ),
                                nced_linked=bool(x.properties["NCED_UID"]),
                                geometry=sh.geometry.mapping(transform(inv, cut)),
                                overlap_m2=cut.area,
                            )
                        )
                    save(
                        WORK / (r["id"] + ".pad40"),
                        dict(
                            source=cite(url, dict(layer=layer, bbox=p.bounds, crs=str(ds.crs))),
                            features=hits,
                        ),
                    )
        except (requests.RequestException, ValueError, fiona.errors.DriverError):
            for r in rows:
                save(
                    WORK / (r["id"] + ".pad40"),
                    dict(source=cite(url, layer, "archive unavailable"), features=[]),
                )
        finally:
            temp.unlink(missing_ok=True)


def ownership(r, sensitive):
    state = r["state"]
    if state == "WA":
        return dict(
            status="not_checked",
            reason="Current Parcels has no ownership field",
            value="unknown",
            owners_count=None,
            block_basis="contiguity",
            sources=[cite(URLS["WA"], dict(f="json", check="field list"))],
        )
    k = "ID-Shoshone" if state == "ID" else "UT-Rich"
    pid = KEYS.get(k, "PARCEL_ID")
    fields = ["OWNER", "Owner_Full"] if state == "ID" else ["OWN_TYPE"]
    where = pid + " IN (" + ",".join("'" + i + "'" for i in r["lots"]) + ")"
    args = dict(where=where, outFields=",".join([pid, *fields]), f="json", returnGeometry="false")
    url = URLS[k]
    try:
        rows = [x["attributes"] for x in request(url, **args)["features"]]
        if sorted(a[pid] for a in rows) != sorted(r["lots"]):
            raise ValueError()
        c = cite(url + "/query", args)
        if state == "UT":
            private = all(str(a["OWN_TYPE"]).casefold() == "private" for a in rows)
            return dict(
                status="checked",
                value="unknown",
                owners_count=None,
                source_class="private" if private else "unknown",
                class_field="OWN_TYPE",
                rule="UGRC class only. Entity type unavailable.",
                sources=[c],
            )
        groups = {tuple(" ".join(str(a.get(f) or "").upper().split()) for f in fields) for a in rows}
        sensitive.update(n for g in groups for n in g if n)
        if any(not any(g) for g in groups):
            raise ValueError()
        values = {classify(" ".join(g)) for g in groups}
        return dict(
            status="checked",
            value=next(iter(values)) if len(values) == 1 else "unknown",
            owners_count=len(groups),
            rule="In-memory normalized exact groups and entity keywords. County layer lacks a class field.",
            sources=[c],
        )
    except (RuntimeError, KeyError, ValueError):
        return dict(
            status="not_checked",
            reason="Incomplete cadastral response",
            value="unknown",
            owners_count=None,
            sources=[cite(url + "/query", args, "incomplete response")],
        )


def coverage(r, overlays):
    p, fwd, _ = frame(r)
    sources = [x["source"] for x in overlays]
    geometries = [
        transform(fwd, sh.geometry.shape(x["geometry"])) for item in overlays for x in item["features"]
    ]
    if not any(s["status"] == "checked" for s in sources):
        return dict(
            status="not_checked",
            value=None,
            sources=sources,
            reason="No polygon service returned a complete response",
        )
    area = sh.union_all(geometries).intersection(p).area
    return dict(
        status="checked",
        value=100 * area / p.area,
        area_m2=area,
        site_m2=p.area,
        crs="EPSG:5070",
        sources=sources,
        scope="Union of checked PAD-US easements including linked NCED records. Separate NCED coverage unverified.",
    )


ITEMS = [
    "winter_access",
    "owner_type",
    "easements",
    "land_exchange_or_deed_limits",
    "sale_status",
    "summary",
]


def dossier(r, sensitive):
    key = r["id"]
    pad = [read(WORK / (key + "." + x)) for x in ["pad40", "pad"]]
    pct = coverage(r, pad)
    if r["state"] == "MT":
        file = "data/snowrecon_us_due_diligence/" + key + ".json"
        mt = pinned(MT, file)
        assert set(mt["parcels"]) == set(r["parcels"])
        return dict(mt, copied_from=MT, lidar="confirmed", easement_pct=pct, polygons=pad)
    winter_record = read(WORK / (key + ".winter"))
    own = ownership(r, sensitive)
    layers = [read(WORK / (key + "." + x)) for x in LINES]
    easements = dict(
        status="not_checked",
        reason="NCED directs downloads to PAD-US. Recorded rights and USFS crossings remain unresolved. Centerlines do not prove access.",
        sources=[read(WORK / "nced")] + [x["source"] for x in layers],
        intersections=[v for x in layers for v in x.get("features", [])],
    )
    notices = read(WORK / (r["county"] + ".pages"))
    nearby = (
        [read(WORK / (key + "." + x)) for x in ["Dingell", "Recreation"]] if r["state"] == "UT" else []
    )
    limits = dict(
        status="not_checked",
        reason="Active parcel exchanges and recording require agency and recorder review",
        deed_restrictions="not_available_public (county recorder search required)",
        sources=notices + [s["source"] for s in nearby],
        nearby=[hit for s in nearby for hit in s.get("features", [])],
    )
    sales = read(WORK / "sales")[key]
    if any(x["point_hits"] or x["token_hits"] for x in sales):
        raise ValueError("listing candidate needs review")
    sale = dict(status="checked", value="no_listing_found", sources=sales)
    warning = r["tier"] == "steep terrain review"
    if warning:
        assert r["cat_clear"] and r["return_clear"]
    line = (
        "Steep terrain review · cat route and return avoid sustained >35° cells. Steep upper slopes present. "
        if warning
        else ""
    ) + "Verify winter approach, title, easement terms, permits and availability."
    snapshot = pinned(
        BASE, "docs/snowrecon_us/owner-blocks/west/" + r["state"].lower() + "/layouts.json"
    )
    original = next(v for v in snapshot["rows"] if v["snowrecon_id"] == key)
    revisit = original["lidar_class"] != r["lidar_class"]
    if revisit:
        line = "Revisit land checks · lidar classification changed. " + line
    summary = dict(
        status="checked",
        line=line,
        revisit=revisit,
        sources=[
            cite(
                GIT
                + BASE
                + "/docs/snowrecon_us/owner-blocks/west/"
                + r["state"].lower()
                + "/layouts.json",
                key,
            )
        ],
    )
    return dict(
        id=key,
        area=r["area"],
        parcels=r["parcels"],
        lidar=r["lidar_class"],
        steep_review=warning,
        winter_access=winter_record,
        owner_type=own,
        easements=easements,
        land_exchange_or_deed_limits=limits,
        sale_status=sale,
        summary=summary,
        easement_pct=pct,
        polygons=pad,
    )


def card(x):
    pct = x["easement_pct"]["value"]
    coverage_line = (
        "Mapped easement coverage · "
        + (f"{pct:.4f}% of site" if pct is not None else "unknown")
        + " · PAD-US 4.0 and 4.1. Coverage may be incomplete."
    )
    if x.get("copied_from"):
        return [coverage_line]
    access = x["winter_access"]
    owner = x["owner_type"]
    distance = access["nearest_published_plowed_m"]
    kind = owner["value"].replace("_", " ")
    if owner.get("source_class") == "private":
        kind = "private · entity type unknown"
    parties = (
        str(owner["owners_count"]) + " recorded group"
        if owner["owners_count"]
        else "common ownership unknown"
    )
    return [
        "Winter road · "
        + access["value"].replace("_", " ")
        + (
            f" · {distance/1000:.2f} km to published service. Local approach unverified."
            if distance is not None
            else " · no verified plow connection"
        ),
        "Recorded owner type · " + kind + " · " + parties,
        coverage_line + " Recorded rights and crossings unverified.",
        "Land exchange and deed restrictions · unknown. County recorder search required.",
        "Sale status · no listing found in repository. Availability unknown.",
        x["summary"]["line"],
    ]


def publish():
    sensitive = set()
    outputs = {}
    cards = {}
    confirmed = {
        v["measured_id"]: v
        for v in pinned(PENDING, "data/snowrecon_us_lidar_pending_mt.json")["sites"].values()
        if v["lidar_check"]["status"] == "confirmed"
    }
    for r in sites():
        x = dossier(r, sensitive)
        if r["state"] == "MT":
            assert sorted(confirmed[x["id"]]["measured_lots"]) == sorted(x["parcels"])
        else:
            for key in ITEMS:
                x[key]["checked_on"] = TODAY
        x["easement_pct"]["checked_on"] = TODAY
        outputs[x["id"]] = x
        cards[x["id"]] = dict(date=TODAY, lines=card(x), lidar=x["lidar"])
    free, used = guard()
    index = dict(
        free_bytes=free,
        scratch_bytes=used,
        dem_bytes=0,
        source_325=BASE,
        source_324=PENDING,
        source_320=MT,
        rows=[
            dict(id=k, items={name: x[name]["status"] for name in ITEMS + ["easement_pct"]})
            for k, x in outputs.items()
        ],
    )
    west.privacy(sensitive, [outputs, cards, index])
    for key, x in outputs.items():
        save(OUT / (key + ".json"), x)
    save(OUT / "new-leads.json", index)
    save(DISPLAY, cards)
    handoff = BLOCKS / "handoff_dd.json"
    data = read(handoff)
    attach_pass_checks(data["sites"])
    west.privacy(sensitive, data)
    save(handoff, data)


if __name__ == "__main__":
    WORK.mkdir(parents=True, exist_ok=True)
    prepare()
    pad40()
    winters()
    publish()
