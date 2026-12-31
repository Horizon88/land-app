"""Cache 669 public comparisons and one bounded retry of two Idaho batches."""

import csv
import io
import json
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import date
from pathlib import Path
from unittest.mock import patch

import snowrecon_easement_labels as ce
import snowrecon_us70 as m
from snowrecon_us70 import W, n, read, save, sh, transform, u, ut

OUT = m.OUT.parent / "us72"
D = read(m.OUT / "index.json")
ROOT = next(r for r in D["utah"] if r["rank"] == 669)
LOTS = sorted({i for j in ROOT["holds"] for i in j.split("+")})
COUNTY = u.dd.SOURCES["Cache"]
HOST = COUNTY.split("BaseMap")[0]
SUB = HOST + "Planning/Subdivisions/MapServer/0"
LIR = ut.lf.sources("UT", "Cache")[0]
CODES = ("SUBSECTION", "CLASSIFICATION", "NTEE_CD", "ACTIVITY", "FOUNDATION")
BLOCKED = m.EXCLUDED


def init():
    W.mkdir(exist_ok=True)
    OUT.mkdir(exist_ok=True)
    m.init()


def operating():
    path = next((Path.home() / ".cache/snowrecon/openskimap").glob("78b31b*.geojson"))
    assert (
        m.hashlib.sha256(path.read_bytes()).hexdigest()
        == D["sources"]["osm"]["ski_areas"]
    )
    names = set()
    with path.open("rb") as f:
        for line in f:
            if line.startswith(b'{"geometry"'):
                v = json.loads(line.strip().rstrip(b","))["properties"]
                if v["status"] == "operating" and v.get("name"):
                    names.add(n.ob.normalize(v["name"]))
    return names - {None, ""}


def extract(state):
    response = u.get(ut.IRS.replace("_ut.", f"_{state.lower()}."))
    return list(
        csv.DictReader(io.StringIO(response.content.decode("latin1")))
    ), response.headers.get("Last-Modified")


def postal(v):
    return ut.tuple_key(v["STREET"], v["CITY"] + " " + v["STATE"], v["ZIP"])


def category(v, names):
    return (
        "ski_or_club"
        if (v["SUBSECTION"].zfill(2) == "07" and v["NTEE_CD"].startswith("N"))
        or (v["NAME"] and n.ob.normalize(v["NAME"]) in names)
        else "non_club_exempt"
    )


def ownership(blocks):
    if not blocks or not all(blocks):
        return "ownership_unverified"
    return "same_owner" if len(set(blocks)) == 1 else "multi_owner_assemblage"


def verdict(common, trigger, plat, linked, accepted=False):
    if trigger or (plat and linked):
        return BLOCKED
    if common != "same_owner":
        return common
    return (
        "clear"
        if accepted
        else "unresolved • confirm whether mapped distance is sufficient without an official permit polygon"
    )


def cache():
    names = operating()
    q = u.get(
        COUNTY,
        where="tax_id IN ("
        + ",".join(map(repr, LOTS + [j.replace("-", "") for j in LOTS]))
        + ")",
        outFields="tax_id,owner_name,owner_address1,owner_address2,owner_city_state_zip,zone_primary,building_sqr_feet,building_market_value",
        returnGeometry="false",
        f="json",
    ).json()
    assert not q.get("exceededTransferLimit")
    records = {}
    for f in q["features"]:
        v = f["attributes"]
        j = next(
            i
            for i in LOTS
            if i.replace("-", "") == v["tax_id"].strip().replace("-", "")
        )
        assert j not in records
        loc = v["owner_city_state_zip"].rsplit(None, 1)
        unit = ut.tuple_key(
            " ".join(filter(None, [v["owner_address1"], v["owner_address2"]])), *loc
        )
        assert unit and v["owner_name"]
        records[j] = (
            n.ob.normalize(v["owner_name"]),
            unit,
            v["zone_primary"],
            bool(v["building_sqr_feet"] or v["building_market_value"]),
        )
    assert set(records) == set(LOTS)
    units = {r[1] for r in records.values()}
    rows, modified = extract("UT")
    matches = [v for v in rows if postal(v) in units]
    for state in sorted({r["STATE"] for r in matches} - {"UT"}):
        extra, _ = extract(state)
        matches.extend(
            v
            for v in extra
            if postal(v) in units and v["EIN"] not in {r["EIN"] for r in matches}
        )
    assert matches
    rows = u.clean_request(
        LIR,
        where=ut.clause(LOTS),
        outFields="PARCEL_ID,HOUSE_CNT,BLDG_SQFT,SUBDIV_NAME,TOTAL_MKT_VALUE",
        outSR=4326,
        f="geojson",
    )["features"]
    assert len(rows) == len(LOTS)
    geo = {
        f["properties"]["PARCEL_ID"]: sh.make_valid(sh.geometry.shape(f["geometry"]))
        for f in rows
    }
    assert sorted(geo) == LOTS
    union = sh.union_all(list(geo.values()))
    subs = u.clean_request(
        SUB,
        where="1=1",
        geometryType="esriGeometryEnvelope",
        inSR=4326,
        geometry=",".join(map(str, union.bounds)),
        spatialRel="esriSpatialRelIntersects",
        outFields="objectid",
        outSR=4326,
        f="geojson",
    )["features"]
    polygons = [sh.make_valid(sh.geometry.shape(f["geometry"])) for f in subs]
    labels = {}
    lots = {}
    for f in rows:
        v = f["properties"]
        j = v["PARCEL_ID"]
        old = ROOT["contacts"][j]
        name, unit, zone, built = records[j]
        assert (
            name
            and zone == "FR40"
            and name not in {"unknown", "redacted", "withheld", "private"}
        )
        hits = [r for r in matches if postal(r) == unit]
        assert hits
        overlap = sum(p.intersection(geo[j]).area > 0 for p in polygons)
        value = v["TOTAL_MKT_VALUE"]
        lots[j] = {
            "block": labels.setdefault(name, len(labels) + 1),
            "kind": old["kind"],
            "zone": zone,
            "county_subdivisions": overlap,
            "plat": bool(v["SUBDIV_NAME"] or old["has_plat"] or overlap),
            "link": old["plat_match"],
            "operating_gap_m": old["operating"]["gap_m"],
            "trigger": name in names
            or old["operating"]["trigger"]
            or any(old["county_screen"]["county"].values())
            or any(category(r, names) == "ski_or_club" for r in hits),
            "county_built": built,
            "state_built": bool(v["HOUSE_CNT"] or v["BLDG_SQFT"]),
            "market": value,
            "high_value": value >= 1000000,
            "cuts": old["cuts"],
        }
    save(W / "geometry", {k: sh.geometry.mapping(g) for k, g in geo.items()})
    holds = {}
    for j in ROOT["holds"]:
        v = ROOT["layouts"][j]
        parts = [lots[i] for i in j.split("+")]
        common = ownership([x["block"] for x in parts])
        result = verdict(
            common,
            any(x["trigger"] for x in parts),
            any(x["plat"] for x in parts),
            any(x["link"] for x in parts),
        )
        fit = m.nw.snow(sh.union_all([geo[i] for i in j.split("+")]))
        assert (
            fit == v["fit"]
            and not v["missing"]
            and all(v["clear"][k] for k in ["cat", "return"])
        )
        holds[j] = dict(
            ownership=common,
            result=result,
            **{
                k: v[k]
                for k in [
                    "fit",
                    "days",
                    "return_m",
                    "road_m",
                    "vertical_m",
                    "steep_pct",
                    "steep_max_run_m",
                    "exposure",
                    "travel_km",
                    "clear",
                    "lines",
                ]
            },
        )
    best = min(
        (
            k
            for k, v in holds.items()
            if v["ownership"] == "same_owner" and v["result"] != BLOCKED
        ),
        key=lambda j: (j.count("+"), -holds[j]["return_m"], -holds[j]["days"]),
    )
    report = {
        "parent": ROOT["id"],
        "lots": lots,
        "holds": holds,
        "best": best,
        "irs": {
            "count": len(matches),
            "modified": modified,
            "codes": [
                dict({k: r[k] for k in CODES}, classification=category(r, names))
                for r in matches
            ],
        },
        "sources": [COUNTY, LIR, SUB, ut.IRS],
        "official_permit": "unknown",
        "mapped_distance_accepted": False,
    }
    save(OUT / "cache.json", report)
    print(report["irs"], best, len(labels), lots[LOTS[0]], flush=True)


def pair():
    key = read(OUT / "cache.json")["best"]
    g = sh.union_all(
        [sh.geometry.shape(read(W / "geometry")[j]) for j in key.split("+")]
    )
    return {
        "id": key,
        "lots": key.split("+"),
        "county": "Cache",
        "state": "UT",
        "geometry": sh.geometry.mapping(g),
    }


def diligence():
    row = pair()
    with (
        patch.object(ut, "best", pair),
        patch.object(ut, "ID", row["id"]),
        patch.object(ut, "LOTS", row["lots"]),
    ):
        ut.sales()
        u.disk_sample()
        # The title helper accepts a single geometry. Its query footprint is the exact pair union.
        with (
            patch.object(ut, "best", lambda: dict(row, lots=[row["id"]])),
            patch.object(ut, "LOTS", [row["id"]]),
        ):
            ut.title()
        ut.minerals()
        ut.access()


def retry(c):
    prior = D["counties"][c]
    path = W / (c + ".retry")
    if path.exists():
        return
    assert prior["failures"] == [{"batch": 0, "error": "ReadTimeout"}]
    line = sh.from_wkb((W / (c + ".edge")).read_bytes())
    assert abs(line.length - prior["edge_m"]) < 0.001
    batch = next(iter(m.edge.batches(line.simplify(0.25), 1800)))
    report = {
        "host": prior["url"],
        "attempts": 2,
        "batch": 0,
        "backoff_s": 5,
        "status": "pending_retry",
    }
    time.sleep(report["backoff_s"])
    save(path, report)
    try:
        ids = (
            m.post(
                prior["url"],
                geometry=json.dumps(
                    {"paths": batch, "spatialReference": {"wkid": 5070}},
                    separators=(",", ":"),
                ),
                geometryType="esriGeometryPolyline",
                inSR=5070,
                spatialRel="esriSpatialRelIntersects",
                distance=5.26,
                units="esriSRUnit_Meter",
                returnIdsOnly="true",
            )["objectIds"]
            or []
        )
        save(W / (c + ".ids"), {"ids": sorted(set(ids))})
        report.update(status="returned", count=len(set(ids)))
    except m.SOURCE_ERRORS as ex:
        report["error"] = m.reason(ex)
    save(path, report)
    print(c, report, flush=True)


def batches():
    assert (OUT / "cache.json").exists()
    with patch.object(
        m,
        "counties",
        lambda: {k: g for k, g in original().items() if k in ["Blaine", "Valley"]},
    ):
        m.paths()
    with ThreadPoolExecutor(2) as pool:
        list(pool.map(retry, ["Blaine", "Valley"]))


original = m.counties


def exempt_index(irs, names):
    result = {kind: (set(), set()) for kind in ("ski_or_club", "non_club_exempt")}
    for row in irs:
        records, units = result[category(row, names)]
        record = n.ob.normalize(row["NAME"])
        unit = postal(row)
        if record:
            records.add(record)
        if unit:
            units.add(unit)
    return result


def matches(index, people, unit):
    records, units = index
    return bool(records.intersection(people)) or unit in units


def idcheck():
    if read(W / "Valley.retry")["status"] != "returned":
        return
    names = operating()
    irs, modified = extract("ID")
    index = exempt_index(irs, names)
    url = m.source("Valley")[0]
    fields = "PARCEL_ID,County,PUBLIC_STD,OWNER1,OWNER2,VAL_TOTAL,VAL_IMPVTS,MAIL_ADD1,MAIL_ADD2,MAIL_CITY,MAIL_STATE,MAIL_ZIP"

    def identity(v):
        people = tuple(z for k in ["OWNER1", "OWNER2"] if (z := n.ob.normalize(v[k])))
        addr = ut.tuple_key(
            " ".join(filter(None, [v["MAIL_ADD1"], v["MAIL_ADD2"]])),
            " ".join(filter(None, [v["MAIL_CITY"], v["MAIL_STATE"]])),
            v["MAIL_ZIP"],
        )
        return people, addr

    controls = m.post(
        url,
        where="County='Valley' AND ("
        + " OR ".join(
            f"UPPER({k}) LIKE '%{t}%'"
            for k in ["OWNER1", "OWNER2"]
            for t in ["TAMARACK", "BRUNDAGE", "SKI AREA", "SKI CLUB", "SKI RESORT"]
        )
        + ")",
        outFields=fields,
        returnGeometry="false",
    )["features"]
    ref = [identity(f["attributes"]) for f in controls]
    refs = {j for t, _ in ref for j in t}
    units = {a for _, a in ref if a}
    ids = read(W / "Valley.ids")["ids"]
    labels = {}
    ledger = {}
    mask = m.idmask()
    safe = []
    counts = m.Counter()
    for offset in range(0, len(ids), 100):
        part = ids[offset : offset + 100]
        data = m.post(
            url,
            f="geojson",
            objectIds=",".join(map(str, part)),
            outFields=fields,
            outSR=4326,
            geometryPrecision=9,
        )
        assert len(data["features"]) == len(part)
        for f in data["features"]:
            v = f["properties"]
            if v["County"] != "Valley":
                counts["other county"] += 1
                continue
            k = (v["PARCEL_ID"] or "").strip()
            if not f["geometry"] or not m.adapter.valid(k):
                counts["invalid"] += 1
                continue
            p = sh.make_valid(transform(m.edge.xy, sh.geometry.shape(f["geometry"])))
            if not p.intersection(mask).area:
                counts["outside mask"] += 1
                continue
            t, unit = identity(v)
            if v["PUBLIC_STD"] or m.adapter.PUBLIC.search(" ".join(t)):
                counts["public"] += 1
                continue
            key = labels.setdefault(t, len(labels) + 1) if t else None
            item = {
                "pid": k,
                "block": key,
                "kind": u.dd.classify(t[0].upper()) if t else "unverified",
                "market": v["VAL_TOTAL"],
                "improved": bool(v["VAL_IMPVTS"]),
                "geometry": f["geometry"],
            }
            safe.append(item)
            flags = {
                "operating_name": bool(set(t) & names),
                "record_match": bool(set(t) & refs),
                "unit_match": unit in units,
                "irs_match": matches(index["ski_or_club"], t, unit),
                "exempt_owner_review": matches(index["non_club_exempt"], t, unit),
                "comparable": bool(t and unit),
            }
            if k in ledger:
                for name, hit in flags.items():
                    flags[name] = hit or ledger[k][name]
            ledger[k] = flags
    polys = m.defaultdict(list)
    for v in safe:
        polys[v["pid"]].append(sh.make_valid(sh.geometry.shape(v["geometry"])))
    op = m.operating({j: sh.union_all(ps) for j, ps in polys.items()})
    for k, v in ledger.items():
        v["excluded"] = op[k]["trigger"] or any(
            v[i] for i in ["operating_name", "record_match", "unit_match", "irs_match"]
        )
        v["operating"] = op[k]
    save(
        W / "flags",
        {
            "records": ledger,
            "controls": len(ref),
            "modified": modified,
            "omissions": counts,
        },
    )
    save(W / "Valley.safe", {"rows": safe, "counts": counts})
    print(len(safe), len(ref), counts, flush=True)
    m.dedupe()
    m.id_candidates()
    land = read(W / "Valley.land")
    for k, v in land.items():
        if ledger[k]["excluded"]:
            v["prior_status"] = v["status"]
            v["status"] = BLOCKED
    save(W / "Valley.land", land)
    m.triage()
    print(m.Counter(r["status"] for r in read(W / "Valley.tri").values()), flush=True)


def getjson(url, **kw):
    return u.get(url, **kw).json()


def plow():
    with (
        patch.object(ut.lf, "get", getjson),
        patch.object(ut.lf, "CACHE", pair()["id"]),
    ):
        if not (W / "plow").exists():
            ut.lf.plow(W)
        save(W / "winter", read(W / "access"))
        # The earlier helper hard-codes its historical parcel. Retain only the route measurements.
        winter = ut.lf.winter_delta(W)
        winter.pop("lot")
        save(W / "verified", winter)


def values():
    if not (W / "values").exists():
        save(
            W / "values",
            list(
                ut.attrs(
                    LIR,
                    [
                        "PARCEL_ID",
                        "PROP_CLASS",
                        "PARCEL_ACRES",
                        "TOTAL_MKT_VALUE",
                        "LAND_MKT_VALUE",
                    ],
                    ut.clause(LOTS),
                )
            ),
        )
    report = read(OUT / "cache.json")
    baseline = read(ut.lf.OUT / "lots.json")
    cohort = baseline["lots"][report["best"].split("+")[0]]
    for row in read(W / "values"):
        assert row["PROP_CLASS"] == cohort["land_use"]
        d = report["lots"][row["PARCEL_ID"]]
        assert row["TOTAL_MKT_VALUE"] == d["market"]
        d["valuation"] = ut.lf.valuation(
            d["market"],
            row["PARCEL_ACRES"],
            cohort["median_per_ha"],
            d["market"] - row["LAND_MKT_VALUE"],
        )
        d["high_value"] = d["valuation"]["high_assessed_value"]
    report["benchmark"] = {
        k: cohort[k] for k in ["land_use", "median_per_ha", "eligible"]
    }
    report["benchmark"]["date"] = baseline["checked"]
    save(OUT / "cache.json", report)


def handoff():
    row = pair()
    key = row["id"]
    g = sh.geometry.shape(row["geometry"])
    data = n.access.build(
        Path.home() / ".cache/snowrecon/story/access",
        [("audit", [[key, None, None, row["geometry"]]])],
    )
    travel = n.travel(data, key)
    title = read(W / "title")
    layers = read(W / "ce")
    layers["pad"].update(ce.pinned_pad("UT", g))
    assert all(r["pct"] is not None for r in layers.values())
    access = read(W / "access")
    fields = read(W / "verified")
    access["county_and_terminal"] = fields
    access["before_county_unknown_m"] = access.pop("unknown_m")
    access["unknown_m"] = fields["unknown_m"]
    access["basis"] = (
        "Crossings retain original segment evidence. County alignment refines the aggregate winter distance only. Legal rights unverified."
    )
    snapshot = read(OUT / "cache.json")
    item = {
        "lots": row["lots"],
        "kind": snapshot["lots"][row["lots"][0]]["kind"],
        "records": 1,
        "checked": date.today().isoformat(),
        "title": title,
        "minerals": read(W / "minerals"),
        "glo": ut.patents(title["survey"]["sections"]),
        "deeds": "unknown • verify patent reservations, deeds and unrecorded exchange conditions with title evidence",
        "easements": ce.label(layers, True),
        "access": access,
        "for_sale": "unknown",
        "sale_next_step": "Confirm current parcel listings and availability.",
        "sale": read(W / "sale"),
        "travel_km": travel,
        "rule10": snapshot["holds"][key]["result"],
    }
    save(OUT / "handoff.json", item)
    print(travel, fields["unknown_m"], flush=True)


def publish():
    # This is a pinned evidence release. A change to the live findings requires fresh wording.

    retries = {c: read(W / (c + ".retry")) for c in ["Blaine", "Valley"]}
    if retries["Blaine"]["status"] == "returned":
        raise RuntimeError(
            "Blaine coverage changed. Review the new batch before publishing."
        )
    if retries["Valley"]["status"] == "returned":
        data = read(W / "flags")
        ledger = read(W / "Valley.land")
        tri = read(W / "Valley.tri")
        assert set(tri) == {k for k, v in ledger.items() if v["status"] == "candidate"}
        for j, v in ledger.items():
            v.pop("geom", None)
            v["screen"] = data["records"][j]
            if "contact_m" in v:
                v["edge_m"] = v.pop("contact_m")
            if "outside_m2" in v:
                v["outside_m2"] = max(0, v["outside_m2"])
            if v["market"] is not None:
                v["high_total"] = v["market"] >= 1000000
            if j in tri:
                v["triage"] = tri[j]
        ranked = sorted(
            (v["span_m"], j) for j, v in tri.items() if v["status"] == "triaged"
        )
        if ranked:
            raise RuntimeError(
                "New return candidates require block and lidar evaluation"
            )
        save(
            OUT / "valley.json",
            dict(sorted(ledger.items(), key=lambda p: p[1]["status"] == BLOCKED)),
        )
        retries["Valley"].update(
            exempt_owner_review=sum(
                v["screen"]["exempt_owner_review"] for v in ledger.values()
            ),
            controls=data["controls"],
            irs_modified=data["modified"],
            omissions=data["omissions"],
            outcomes=m.Counter(v["status"] for v in ledger.values()),
            triage=m.Counter(v["status"] for v in tri.values()),
            max_relief_m=max(v.get("relief_m", 0) for v in tri.values()),
            blocks=len(ranked),
        )
    save(OUT / "retry.json", retries)
    cache = read(OUT / "cache.json")
    h = read(OUT / "handoff.json")
    access = h["access"]["county_and_terminal"]
    assert len(cache["holds"]) == 8 and all(
        v["ownership"] == "same_owner" and v["result"].startswith("unresolved")
        for v in cache["holds"].values()
    )
    assert all(
        v["state_built"]
        and not v["county_built"]
        and not v["high_value"]
        and not v["plat"]
        and v["zone"] == "FR40"
        for v in cache["lots"].values()
    )
    (summary,) = cache["irs"]["codes"]
    assert (
        summary["classification"] == "non_club_exempt"
        and h["easements"]["easement_label"] == "none_mapped"
    )
    for v in cache["holds"].values():
        v["lines"] = (
            "../us70/" + v["lines"].split("/")[-2] + "/" + v["lines"].split("/")[-1]
        )
    save(OUT / "cache.json", cache)
    lines = [
        "Cache 669 · Eight alternatives on hold",
        f"Rule 10 · One common recorded block. IRS {summary['SUBSECTION']} / {summary['NTEE_CD']} is non-club exempt. No subdivision or operating overlap found in the checked layers. FR40 zoning alone does not establish a resort link.",
        "Unresolved · No official permit polygon. Confirm whether mapped distance is sufficient before considering any alternative. No promotion.",
        "Flags · Improvements conflict (state yes / county no). No high-value flag on these eight lots. Verify structures and affiliation.",
        f"Preferred pair · {cache['best']} · no mapped conservation easement · winter maintenance unknown for {access['unknown_m']} m. Legal access, deed restrictions and availability unknown.",
    ]
    for j, v in cache["holds"].items():
        gap = min(cache["lots"][i]["operating_gap_m"] for i in j.split("+"))
        lines.append(
            f"{j} · same owner · Rule 10 unresolved · operating terrain {gap} m away · return {v['return_m']} m · above floor {v['vertical_m']} m · {v['days']} days · exposure {v['exposure']['avalanche_exposure']['area_m2']} m²"
        )
    t = h["travel_km"]
    lines.append(
        "Pair · Getting there (km) · "
        + " · ".join(
            f"{label} {t[k]}"
            for k, label in zip(
                ["strip", "public", "airline", "major", "town", "city50k", "city100k"],
                [
                    "airstrip",
                    "public airport",
                    "airline airport",
                    "major airport",
                    "town",
                    "50k",
                    "100k",
                ],
            )
        )
    )
    save(OUT / "cards.json", {ROOT["id"]: {"tab": "utah", "lines": lines}})
    save(OUT / (ROOT["id"] + ".json"), {"cache": cache, "handoff": h})
    u.disk_sample()
    free = [
        int(line.split()[3]) * 1024
        for line in (W / "disk").read_text().splitlines()
        if line.startswith("/")
    ]
    save(
        OUT / "meter.json",
        {
            "bytes": int((W / "bytes").read_text()),
            "minimum_free": min(free),
            "free_bytes": free,
        },
    )


if __name__ == "__main__":
    init()
    cache()
    diligence()
    plow()
    values()
    handoff()
    batches()
    m.footprints()
    idcheck()
    publish()
