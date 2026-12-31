"""Lot-level advisory flags. Read-only joins to #411 and the reviewed alternatives."""

from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from datetime import date
from pathlib import Path
from statistics import median
import time
import requests
import shapely as sh
import snowrecon_singles_dd as d
from snowrecon_singles_dd import h, top, t, read

BASE = "ea8baab71208edeccc30004a067e3a426ecd0e87"
OUT = Path("docs/snowrecon_us/lot-flags")
MS = "https://services.arcgis.com/P3ePLMYs2RVChkJx/arcgis/rest/services/MSBFP2/FeatureServer/0"
CA = "/etc/ssl/cert.pem"
THRESHOLD = 3
ABSOLUTE = {"total": 1_000_000, "buildings": 500_000}
HA = 0.40468564224
TODAY = date.today().isoformat()
EXCLUDE = {
    "MT-4794AFC2C63919B1",
    d.ELKO,
    "WEC-41017-1710000000103",
    "OBW-OR-7806973CAEF2CAD3",
}


def scope():
    rows = {
        r["id"]: r
        for r in top.pinned(top.RULE, "data/snowrecon_us_rule6.json")["sites"]
    }
    parents = [
        k for k, r in rows.items() if r["aligned"] == "reportable_with_stated_unknowns"
    ] + top.IDS
    assert len(set(parents)) == len(parents) == 27
    options = defaultdict(dict)
    for k in parents:
        if k not in EXCLUDE:
            options[k]["original"] = rows[k]["lots"]
    for folder in (h.OUT, d.OUT):
        for k, r in top.pinned(BASE, str(folder / "inputs.json")).items():
            if k.startswith(d.ELKO) or k in EXCLUDE:
                continue
            assert options[k].get("alternative", r["lots"]) == r["lots"]
            options[k]["alternative"] = r["lots"]
    return {
        k: dict(state=rows[k]["state"], county=rows[k]["county"], layouts=v)
        for k, v in options.items()
    }


def sources(st, co):
    if st == "MT":
        return (
            t.DNRC,
            "PARCELID",
            "OBJECTID",
            "PropType",
            "TotalValue",
            "TotalAcres",
            ["TotalBuildingValue", "COUNTYCD"],
        )
    if st == "UT":
        return (
            h.RICH_LAYER.replace("_Rich_", "_" + co + "_"),
            "PARCEL_ID",
            "OBJECTID",
            "PROP_CLASS",
            "TOTAL_MKT_VALUE",
            "PARCEL_ACRES",
            ["LAND_MKT_VALUE", "BLDG_SQFT"],
        )
    url, key, _, oid = top.dw.IDAHO[co]
    if co == "Bonner":
        return url, key, oid, "propclsdescr", "lastasmvalue", "lglacres", []
    return url, key, oid, None, None, None, []


def get(url, **params):
    h.guard()
    for delay in (0, 1, 3):
        time.sleep(delay)
        h.guard()
        try:
            r = requests.get(url, params=params, timeout=35)
            r.raise_for_status()
            obj = r.json()
            if "error" in obj:
                raise ValueError("ArcGIS " + str(obj["error"]["code"]))
            return obj
        except (requests.RequestException, ValueError):
            if delay == 3:
                raise


def query(url, fields, where, spatial=False, **kwargs):
    return get(
        url + "/query",
        where=where,
        outFields=",".join(fields),
        f="geojson" if spatial else "json",
        returnGeometry=str(spatial).lower(),
        outSR=4326,
        **kwargs,
    )


def quote(v):
    return "'" + v.replace("'", "''") + "'" if isinstance(v, str) else str(v)


def parcels(st, co, lots):
    url, key, oid, cls, val, ac, extra = sources(st, co)
    fields = [f for f in [key, cls, val, ac, *extra] if f]
    data = query(
        url, fields, key + " IN (" + ",".join(map(quote, sorted(lots))) + ")", True
    )
    assert not data.get("exceededTransferLimit")
    return data["features"]


def groups():
    out = defaultdict(set)
    for r in scope().values():
        for lots in r["layouts"].values():
            out[r["state"], r["county"]].update(lots)
    return out


def footprints(g):
    poly = sh.make_valid(sh.geometry.shape(g))
    data = query(
        MS,
        ["OBJECTID"],
        "1=1",
        True,
        geometryType="esriGeometryEnvelope",
        inSR=4326,
        spatialRel="esriSpatialRelIntersects",
        **{"geometry": ",".join(map(str, poly.bounds))},
    )
    if data.get("exceededTransferLimit") or data.get("properties", {}).get(
        "exceededTransferLimit"
    ):
        raise ValueError("truncated footprint query")
    clipped = [
        sh.make_valid(sh.geometry.shape(x["geometry"])).intersection(poly)
        for x in data["features"]
    ]
    return top.area(sh.union_all(clipped)) if clipped else 0


def buildings(root):
    def one(item):
        k, g = item
        out = root / (k + ".area")
        if not out.exists():
            try:
                t.save(out, dict(m2=footprints(g)))
            except (ValueError, requests.RequestException) as exc:
                print(k, str(exc)[:140], flush=True)

    jobs = [
        (str(f["properties"][sources(*g)[1]]), f["geometry"])
        for g in groups()
        for f in read(root / g[1])
    ]
    with ThreadPoolExecutor(5) as pool:
        list(pool.map(one, jobs))


def per_ha(value, acres):
    if value is None or acres is None or float(acres) <= 0 or float(value) < 0:
        return None
    return float(value) / (float(acres) * HA)


def cohort(st, co, kind, code):
    url, key, oid, cls, val, ac, _ = sources(st, co)
    where = cls + "=" + quote(kind)
    if st == "MT":
        where += " AND COUNTYCD=" + quote(code)
    n = get(url + "/query", where=where, returnCountOnly="true", f="json")["count"]
    rows = {}
    while len(rows) < n:
        page = query(
            url,
            [oid, cls, val, ac],
            where,
            resultOffset=len(rows),
            resultRecordCount=2000,
            orderByFields=oid + " ASC",
        )
        if not page["features"]:
            raise ValueError("partial class response")
        for feature in page["features"]:
            a = feature["attributes"]
            assert a[cls] == kind and a[oid] not in rows
            rows[a[oid]] = per_ha(a[val], a[ac])
    assert len(rows) == n
    valid = [v for v in rows.values() if v is not None]
    return dict(
        where=where,
        rows=n,
        eligible=len(valid),
        median_per_ha=median(valid) if valid else None,
    )


def cohorts(root):
    def one(g):
        st, co = g
        path = root / (co + ".medians")
        if path.exists():
            return
        cls = sources(st, co)[3]
        if not cls:
            return
        kinds = {
            (f["properties"][cls], f["properties"].get("COUNTYCD"))
            for f in read(root / co)
        }
        data = {}
        for kind, code in sorted(kinds):
            try:
                data[kind] = cohort(st, co, kind, code)
                print(co, data[kind], flush=True)
            except (ValueError, requests.RequestException) as exc:
                raise RuntimeError("Incomplete county sample: " + co) from exc
        t.save(path, data)

    with ThreadPoolExecutor(5) as pool:
        list(pool.map(one, groups()))


CACHE = "UT-CACHE-17-009-0001--17-009-0002"
GATES = "https://www.cachecounty.gov/road/gate-closures.html"


def retry():
    result = {}
    for county, url, delays in [
        ("Rich", h.SOURCES["Rich"], [0]),
        ("Elko", d.ELKO_VIEWER, [0, 1, 3]),
    ]:
        attempts = []
        for delay in delays:
            h.guard()
            time.sleep(delay)
            try:
                with requests.get(url, verify=CA, timeout=20, stream=True) as resp:
                    resp.raise_for_status()
                    attempts.append("HTTP " + str(resp.status_code))
                    break
            except requests.RequestException as e:
                attempts.append(str(e))
        alt = h.RICH_LAYER if county == "Rich" else top.parcel(dict(state="NV"))[0]
        ids = (
            d.PAIR_LOTS + ["12-04-000-0001"]
            if county == "Rich"
            else ["7080092", "7080117"]
        )
        key = "PARCEL_ID" if county == "Rich" else "APN"
        where = key + " IN (" + ",".join(map(quote, ids)) + ")"
        if county == "Elko":
            where += " AND County='Elko'"
        data = query(alt, [key], where)
        assert sorted(x["attributes"][key] for x in data["features"]) == sorted(ids)
        fields = get(alt, f="json")["fields"]
        identity_fields = [f["name"] for f in fields if "owner" in f["name"].lower()]
        assert not identity_fields and not attempts[-1].startswith(
            "HTTP 2"
        ), "Re-evaluate available ownership evidence"
        result[county] = dict(
            viewer=url,
            system_ca=CA,
            attempts=attempts,
            backoff_seconds=delays[: len(attempts)],
            state_layer=alt,
            matched=ids,
            ownership="ownership_unverified",
            owner_type="unknown",
            owners_count=None,
            state_result="no common ownership key",
        )
    return result


def winter(root):
    prior = read(d.OUT / (CACHE + ".json"))["access"]
    g = next(
        f["geometry"]
        for f in read(root / "Cache")
        if f["properties"]["PARCEL_ID"] == "17-009-0002"
    )
    work = root / "roads"
    work.mkdir(exist_ok=True)
    h.guard()
    h.roads.route((work, CACHE, "UT", g))
    path = read(work / (CACHE + ".path"))
    w, _ = h.approach(root, CACHE)
    assert abs(w["total_m"] - prior["total_m"]) < 1e-6
    for i, seg in enumerate(w["segments"]):
        assert (
            abs(
                sum(x["length_m"] for x in prior["crossings"] if x["segment"] == i)
                - seg["length_m"]
            )
            < 1e-6
        )
    for x in prior["crossings"]:
        x["winter"] = "unknown"
    prior.pop("terminal", None)
    t.save(root / (CACHE + ".chain"), prior)
    a = h.winter(root, CACHE)
    resp = requests.get(GATES, timeout=20)
    resp.raise_for_status()
    return a


PLOW = (
    "https://gis.cachecounty.gov/arcgis/rest/services/ClassBRoads/Snow_Plow/MapServer/"
)


def plow(root):
    local = read(root / "roads" / (CACHE + ".path"))["segments"][0]
    line = sh.LineString(local["line"])
    results = []
    for i in (1, 2):
        data = query(
            PLOW + str(i),
            ["objectid"],
            "1=1",
            True,
            geometryType="esriGeometryEnvelope",
            geometry=",".join(map(str, line.buffer(0.001).bounds)),
            inSR=4326,
            spatialRel="esriSpatialRelIntersects",
        )
        assert not data.get("exceededTransferLimit")
        results.append(data)
    t.save(root / "plow", results)


def winter_delta(root):
    from shapely.ops import transform

    fwd, _ = h.roads.a.proj(32612)
    path = read(root / "roads" / (CACHE + ".path"))
    local, terminal = path["segments"]
    a = read(root / "winter")
    assert terminal["source"] == "UDOT" and a["terminal"]["route"] == "0165PM"
    road = transform(fwd, sh.LineString(local["line"]))
    # The two published route layers repeat the same geometry. Count layer 1 only.
    intervals = []
    routes = read(root / "plow")
    assert routes[0]["features"] == routes[1]["features"]
    for f in routes[0]["features"]:
        route = transform(fwd, sh.geometry.shape(f["geometry"]))
        for part in sh.get_parts(road.intersection(route.buffer(12))):
            if part.length < 50:
                continue
            start, end = [road.project(sh.Point(part.coords[i])) for i in (0, -1)]
            intervals.append((f["properties"]["objectid"], start, end))
    assert len(intervals) == 1
    oid, start, end = intervals[0]
    info = query(PLOW + "1", ["objectid", "plow_type"], "objectid=" + str(oid))[
        "features"
    ][0]["attributes"]
    assert info["plow_type"] == "LARGE TRUCK"
    assert 0 < start < end < local["length_m"]
    return dict(
        checked=TODAY,
        lot="17-009-0002",
        from_lot_m=start,
        to_m=end,
        county_m=end - start,
        county_source=PLOW + "1",
        county_record=info,
        county_gate_source=GATES,
        method="Single continuous alignment of at least 50 m within 12 m. Short crossings excluded.",
        gap_m=local["length_m"] - end,
        udot_m=terminal["length_m"],
        udot=a["terminal"],
        total_m=a["total_m"],
        unknown_m=start + local["length_m"] - end,
        legal="unknown",
    )


def county_draft():
    draft = d.county_draft("cache_roads.md")
    x = read(OUT / "retries.json")["Cache"]
    marker = "../snowrecon_us/singles-dd/" + CACHE + ".json)"
    assert draft.count(marker) == 1
    return draft.replace(
        marker,
        marker
        + f" Please confirm the last plowed point on county route record {x['county_record']['objectid']}, the first {x['from_lot_m']} m from the lot and the {x['gap_m']} m gap before UDOT. [Evidence](../snowrecon_us/lot-flags/retries.json)",
    )


def valuation(value, acres, benchmark, building=None):
    density = per_ha(value, acres)
    ratio = (
        density / benchmark
        if density is not None and benchmark and benchmark > 0
        else None
    )
    triggers = []
    if value is not None and value >= ABSOLUTE["total"]:
        triggers.append("total")
    if building is not None and building >= ABSOLUTE["buildings"]:
        triggers.append("buildings")
    if ratio is not None and ratio >= THRESHOLD:
        triggers.append("density")
    return dict(
        triggers=triggers,
        value=value,
        acres=acres,
        per_ha=density,
        ratio=ratio,
        high_assessed_value=(
            True if triggers else False if ratio is not None else "not_available (field missing)"
        ),
    )


def flags(a, area):
    positive = [
        f
        for f in ("TotalBuildingValue", "BLDG_SQFT")
        if float(a.get(f) or 0) > 0
    ]
    if area > 0:
        positive.append("Microsoft footprint")
    return dict(
        built_on="present" if positive else "none",
        positive_fields=positive,
        footprint_m2=area,
        improvements={
            k: a[k] for k in ("TotalBuildingValue", "BLDG_SQFT") if k in a
        },
    )


def caption(lot, r):
    built = "No mapped building evidence"
    if r["built_on"] == "present":
        built = "Built-on flag · " + ", ".join(r["positive_fields"])
    parts = []
    if r["value"] is not None:
        parts.append(f"total ${r['value']:,}")
    amount = r["improvements"].get("TotalBuildingValue")
    if amount is not None:
        parts.append(f"buildings ${amount:,}")
    if r["triggers"]:
        parts.append("High value (" + ", ".join(r["triggers"]) + ")")
    parts.append("Value comparison not size-adjusted" if r["ratio"] is not None else "Value comparison unavailable")
    value = " · ".join(parts)
    return f"{lot} · {built} · {r['footprint_m2']} m² mapped · {value}."


def publish(root):
    h.guard()
    OUT.mkdir(parents=True, exist_ok=True)
    retries = read(root / "retry")
    retries["Cache"] = winter_delta(root)
    # Stop for a fresh review before carrying changed service responses onto cards.
    assert "CERTIFICATE_VERIFY_FAILED" in retries["Rich"]["attempts"][-1]
    assert all("403 Client Error" in s for s in retries["Elko"]["attempts"])
    retries["checked"] = TODAY
    t.save(OUT / "retries.json", retries)
    records = {}
    for (st, co), lots in groups().items():
        url, key, oid, cls, val, ac, extra = sources(st, co)
        medians = read(root / (co + ".medians")) if cls else {}
        for f in read(root / co):
            a = f["properties"]
            lot = str(a[key])
            assert lot in lots and lot not in records
            kind = a.get(cls)
            sample = medians.get(kind, {})
            area = read(root / (lot + ".area"))["m2"]
            records[lot] = dict(
                county=co,
                state=st,
                source=url,
                parcel_field=key,
                class_field=cls,
                value_field=val,
                acres_field=ac,
                land_use=kind,
                **sample,
                **flags(a, area),
                **valuation(a.get(val), a.get(ac), sample.get("median_per_ha"), a.get("TotalBuildingValue")),
            )
    assert len(records) == sum(map(len, groups().values()))
    t.save(
        OUT / "lots.json",
        dict(checked=TODAY, threshold=THRESHOLD, absolute_usd=ABSOLUTE, footprints=MS, lots=records),
    )
    cards = {}
    for k, row in scope().items():
        lines = []
        for layout, lots in row["layouts"].items():
            lines.append(
                "Original lots" if layout == "original" else "Alternative lots"
            )
            lines.extend(caption(l, records[l]) for l in lots)
        if k == CACHE:
            a = retries["Cache"]
            lines.append(
                f"Cache winter recheck · {a['county_m']} m on county plow record {a['county_record']['objectid']} plus {a['udot_m']} m on UDOT. {a['unknown_m']} m remain unverified, including a {a['gap_m']} m gap. Legal access unknown."
            )
        if row["county"] == "Rich":
            lines.append(
                "County TLS verification failed. State records do not establish common ownership."
            )
        cards[k] = dict(
            lines=lines,
            layouts=row["layouts"],
            retry=k == CACHE or row["county"] == "Rich",
        )
    cards[d.ELKO] = dict(
        retry=True,
        lines=[
            "Elko 7080092 and 7080117 · county viewer returned HTTP 403 after retries. State parcels matched. Ownership remains unverified."
        ],
    )
    t.save(OUT / "cards.json", cards)
    print(
        len(cards) - 1,
        len(records),
        sum(r["built_on"] == "present" for r in records.values()),
        sum(r["high_assessed_value"] is True for r in records.values()),
    )
    print([k for k, r in records.items() if r["high_assessed_value"] is True])


if __name__ == "__main__":
    import sys

    if sys.argv[1] == "--draft":
        print(county_draft())
    else:
        root = Path(sys.argv[1]).resolve()
        h.guard()
        root.mkdir(exist_ok=True, parents=True)
        t.save(root / "retry", retry())
        for g, lots in groups().items():
            features = parcels(*g, lots)
            assert len(features) == len(lots)
            t.save(root / g[1], features)
        t.save(root / "winter", winter(root))
        plow(root)
        cohorts(root)
        buildings(root)
        publish(root)
