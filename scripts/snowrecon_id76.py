"""Idaho continuation. Keep the shared gate and historical results immutable."""

import sys
from unittest.mock import patch

import snowrecon_id74 as a
from snowrecon_id74 import W, gate, m, read, save, sh

BASE = a.OUT
OUT = BASE.with_name("id76")
PARENT = "FSE-291-ID-49468D04D3066FF9"
KEY = "UTM11-Benewah"
Q = read(BASE / "queue.json")
TWELVE = {j for j, v in Q["layouts"].items() if v["status"] == "pending_lidar"}


def pinned_module():
    digest = m.hashlib.sha256(a.Path(gate.__file__).read_bytes()).hexdigest()
    if digest != "bc53aeec0ceebaff3893b3a8eca3356c0932519ee18177d28df14e5b1343f39e":
        raise RuntimeError(
            "Replay from the Idaho 20.76 commit with SEARCH-GATE-2 at " + a.PIN
        )
    return digest


def controls():
    W.mkdir(parents=True, exist_ok=True)
    with patch.object(a.cal, "W", W / "cal"), patch.object(a, "OUT", OUT):
        a.controls()


def history(additions=()):
    block = read(a.DATA / "snowrecon_us_exposure/finish.json")["blocks"][PARENT]
    known = set(block["layouts"])
    for row in read(a.DATA / "snowrecon_us_id_counties_follow.json")[
        "rechecks"
    ].values():
        known.add("+".join(sorted(i.split(":")[-1] for i in row["lots"])))
    known.update(
        j
        for j, v in read(BASE / "sites.json")["earlier"].items()
        if "measured_return_m" in v
    )
    known.update(read(BASE / "sites.json")["measured"])
    assert len(TWELVE) == 12 and not known.intersection(TWELVE)
    assert not known.intersection(additions)
    return {
        "id": PARENT,
        "neighbours": len(set(block["ledger"]) - set(block["roots"])),
        "extensions": len(block["layouts"]) - 1,
        "parent": block["parent"],
        "best": block["best"],
        "outcome": block["outcome"],
    }


def recover(c, i):
    key = "coarse" + i
    url, fields = m.source(c)
    pid = fields.split(",")[0]
    if not (W / (key + ".neighbors")).exists():
        rows = m.post(
            url,
            where=f"{pid}='{i}'",
            outFields=pid,
            f="geojson",
            outSR=4326,
            geometryPrecision=9,
        )["features"]
        p = sh.union_all(
            [sh.make_valid(sh.geometry.shape(r["geometry"])) for r in rows]
        )
        assert p.area
        save(W / (key + ".parent"), sh.geometry.mapping(p))
        a.neighborhood((key, {"county": c, "lots": [i]}))
    return read(W / (key + ".neighbors"))


def roots(only):
    history()
    ledger = []
    for f in read(BASE / "corridors.geojson")["features"]:
        p = f["properties"]
        lots = []
        for l in p["land"]["lots"]:
            if "neighbours" not in l or (only and l["county"] != "Benewah"):
                continue
            i = l["parcel"]
            d = recover(l["county"], i)
            assert d["groups"] == l["neighbours"]["groups"]
            lots.append(dict(l, neighbours={k: v for k, v in d.items() if k != "geo"}))
        if lots:
            ledger.append(dict(f, properties=dict(p, land={"lots": lots})))
    save(OUT / "corridors.geojson", {"type": "FeatureCollection", "features": ledger})
    with patch.object(a, "OUT", OUT):
        a.queued()


def setup():
    if not (W / "assembled").exists():
        roots(True)
    q = read(OUT / "queue.json")
    assert {
        j for j, v in q["layouts"].items() if v["status"] == "pending_lidar"
    } == TWELVE
    ids = {i for j in TWELVE for i in j.split("+")}
    save(
        W / "geo",
        {i: v["private"] for i, v in read(W / "Benewah.queue").items() if i in ids},
    )
    save(W / "assembled", q)
    save(W / "picks", {KEY: sorted(TWELVE)})
    save(
        W / "widths",
        {i: {k: v["width_m"] for k, v in q["cuts"][i]["cuts"].items()} for i in ids},
    )
    save(W / "distances", {KEY + "/" + j: q["layouts"][j]["travel"] for j in TWELVE})
    a.catalogs()
    native(KEY)


def native(key):
    source = read(a.DATA / "snowrecon_us_benewah_lidar.json")["source"]
    products = [u for u in read(W / (key + ".json")) if u in source["products"]]
    assert len(products) == 2
    save(W / (key + ".json"), products)
    original = m.prev.e.reproject
    checks = []

    def identity(raw, z, **kw):
        original(raw, z, **kw)
        t = kw["dst_transform"]
        if t.a != 1:
            return
        src = kw["src_transform"]
        assert abs(src.a - 1) < 0.001 and abs(src.e + 1) < 0.001
        x, y = round(src.c - t.c), round(t.f - src.f)
        h, w = raw.shape
        l, b = max(x, 0), max(y, 0)
        r, d = min(x + w, z.shape[1]), min(y + h, z.shape[0])
        before = raw[b - y : d - y, l - x : r - x]
        after = z[b:d, l:r]
        assert before.size and m.np.array_equal(before, after, equal_nan=True)

        def digest(arr):
            return m.hashlib.sha256(arr.tobytes()).hexdigest()

        checks.append(
            {
                "cells": before.size,
                "finite": int(m.np.isfinite(before).sum()),
                "native": digest(before),
                "mosaic": digest(after),
            }
        )
        save(W / (key + ".pixels"), checks)

    with patch.object(m.prev.e, "reproject", identity):
        a.lidar(key)


def affiliations(q):
    import re

    import snowrecon_us72 as old

    names = old.operating()
    records, stamp = old.extract("ID")
    lookup = old.exempt_index(records, names)
    ids = sorted(read(W / "geo"))
    expr = " IN (" + ",".join("'" + i + "'" for i in ids) + ")"

    def rows(url, pid, fields):
        return [
            r["attributes"]
            for r in m.post(
                url,
                where=pid + expr,
                outFields=pid + "," + fields,
                returnGeometry="false",
            )["features"]
        ]

    county = rows(
        m.source("Benewah")[0],
        "Parcel",
        "DisplayNam,MailingAdd,AddlAddrLi,MailingCit,MailingC_1,MailingSta,MailingZip,MailingZ_1,DisplayDes,PropClassD,Improvemen,WorkValue_,WorkValue1,WorkValu_1",
    )
    state = rows(
        m.adapter.STATE[0],
        "PARCEL_ID",
        "OWNER1,OWNER2,MAIL_ADD1,MAIL_ADD2,MAIL_CITY,MAIL_STATE,MAIL_ZIP,VAL_IMPVTS,VAL_TOTAL,LGL_DESCR",
    )
    result = {}
    for i in ids:
        c = [r for r in county if r["Parcel"] == i]
        b = [r for r in state if r["PARCEL_ID"] == i]
        people = {
            a.n.ob.normalize(v[f])
            for vs, fs in [(c, ["DisplayNam"]), (b, ["OWNER1", "OWNER2"])]
            for v in vs
            for f in fs
            if v[f]
        }
        units = [
            old.ut.tuple_key(
                " ".join(filter(None, [v["MAIL_ADD1"], v["MAIL_ADD2"]])),
                " ".join(filter(None, [v["MAIL_CITY"], v["MAIL_STATE"]])),
                v["MAIL_ZIP"],
            )
            for v in b
        ]
        units.extend(
            old.ut.tuple_key(
                " ".join(filter(None, [v["MailingAdd"], v["AddlAddrLi"]])),
                " ".join(filter(None, [v["MailingC_1"], v["MailingSta"]])),
                v["MailingZ_1"] or v["MailingZip"],
            )
            for v in c
        )
        hits = [
            kind
            for kind, idx in lookup.items()
            if any(old.matches(idx, people, t) for t in units or [None])
        ]
        legal = any(
            re.search(
                r"\b(SKI|RESORT|SCHWEITZER|TAMARACK|BRUNDAGE|SILVER MOUNTAIN|LOOKOUT PASS|BOGUS BASIN|SUN VALLEY)\b",
                str(text),
                re.IGNORECASE,
            )
            for text in [v["LGL_DESCR"] for v in b]
            + [v[k] for v in c for k in ("DisplayDes", "PropClassD")]
        )
        work = max(
            (
                v[k]
                for v in c
                for k in ("WorkValue_", "WorkValue1", "WorkValu_1")
                if v[k] is not None
            ),
            default=None,
        )
        improved = {str(v["Improvemen"]).strip().lower() for v in c}
        value = max(
            (v["VAL_TOTAL"] for v in b if v["VAL_TOTAL"] is not None), default=None
        )
        op = q["cuts"][i]["operating"]
        result[i] = {
            "county_records": len(c),
            "state_records": len(b),
            "mail_tuple_checked": any(units),
            "irs_categories": hits,
            "operating_name_match": bool(people & names),
            "legal_review": legal if c or b else None,
            "zoning": "unknown",
            "built_on": "improvement value flagged"
            if any(v["VAL_IMPVTS"] for v in b)
            or improved.intersection({"yes", "y", "improved"})
            else "no improvement flag"
            if improved and improved <= {"no", "n", "vacant", "unimproved", "0"}
            else "unknown",
            "county_work_value_max": work,
            "high_work_value": work >= 1000000 if work is not None else None,
            "value": value,
            "high_value": value >= 1000000 if value is not None else None,
            "land": gate.land_status(
                inside=op.get("overlap_m2", 0) > 0,
                near=op["trigger"] or bool(people & names) or legal,
                irs_category="ski_or_club" if "ski_or_club" in hits else None,
            ),
        }
    save(W / "affiliation", {"irs_modified": stamp, "lots": result})


def verify():
    affiliations(read(W / "assembled"))


def follow():
    roots(False)
    q = read(OUT / "queue.json")
    assert set(q["layouts"]) == set(Q["layouts"])
    if not (W / "affiliation").exists():
        affiliations(q)
    rings = {}
    for i in sorted(read(W / "geo")):
        d = recover("Benewah", i)
        rings[i] = {k: v for k, v in d.items() if k != "geo"}
    save(W / "rings", rings)


def extend():
    """Enumerate connected triples whose far lot only touches the middle lot."""
    temp = W / "extensions"
    temp.mkdir(exist_ok=True)
    if not (temp / "bytes").exists():
        (temp / "bytes").symlink_to(W / "bytes")
    if not (temp / "shapes").exists():
        (temp / "shapes").symlink_to(W / "shapes")
    ledger = read(OUT / "corridors.geojson")
    extra = {}
    rings = read(W / "rings")
    for f in ledger["features"]:
        for l in f["properties"]["land"]["lots"]:
            i, c = l["parcel"], l["county"]
            d = recover(c, i)
            groups = {}
            for pair in d["groups"]:
                if len(pair) != 2:
                    continue
                mid = next(j for j in pair if j != i)
                nxt = recover(c, mid)
                rings[mid] = {k: v for k, v in nxt.items() if k != "geo"}
                assert pair in nxt["groups"]
                for ids in nxt["groups"]:
                    if len(ids) != 3 or i not in ids or "+".join(ids) in Q["layouts"]:
                        continue
                    groups["+".join(ids)] = ids
                    d["geo"].update({lot: nxt["geo"][lot] for lot in ids})
            extra[i] = list(groups)
            d["groups"] = list(groups.values())
            save(temp / ("coarse" + i + ".neighbors"), d)
    save(W / "rings", rings)
    save(temp / "corridors.geojson", ledger)
    with patch.object(a, "OUT", temp), patch.object(a, "W", temp):
        a.queued()
    q = read(temp / "queue.json")
    save(OUT / "extensions.json", q)
    print(extra)


def additional():
    more = read(OUT / "extensions.json")
    js = sorted(j for j, v in more["layouts"].items() if v["status"] == "pending_lidar")
    history(js)
    assert not set(js) & TWELVE and len(js) == 6
    key = KEY + "-outer"
    geo = read(W / "geo")
    q = read(W / "assembled")
    q["layouts"].update(more["layouts"])
    widths = read(W / "widths")
    rings = read(W / "rings")
    for i in sorted({i for j in js for i in j.split("+")}):
        if i not in geo:
            geo[i] = read(W / "extensions/Benewah.queue")[i]["private"]
            q["cuts"][i] = more["cuts"][i]
            widths[i] = {k: v["width_m"] for k, v in q["cuts"][i]["cuts"].items()}
            rings[i] = {k: v for k, v in recover("Benewah", i).items() if k != "geo"}
    # The same middle parcel can occur in multiple county envelopes. Use the
    # exact stored mosaic geometry for the final fit including its centroid.
    for j in js:
        shape = sh.union_all([sh.from_wkb(bytes.fromhex(geo[i])) for i in j.split("+")])
        fit = gate.site_fit(a.transform(m.edge.ll, shape))
        prior = q["layouts"][j]["fit"]
        for name, value in fit.items():
            if name in ("lat", "lon"):
                assert abs(value - prior[name]) < 1e-10
            else:
                assert value == prior[name]
        q["layouts"][j]["fit"] = fit
    save(OUT / "extensions.json", more)
    save(W / "assembled", q)
    save(W / "geo", geo)
    save(W / "widths", widths)
    save(W / "rings", rings)
    save(W / "picks", {key: js})
    a.catalogs()
    save(W / "picks", {KEY: sorted(TWELVE), key: js})
    save(
        W / "distances",
        dict(
            read(W / "distances"),
            **{key + "/" + j: q["layouts"][j]["travel"] for j in js},
        ),
    )
    if set(geo) != set(read(W / "affiliation")["lots"]):
        affiliations(q)
    native(key)


def counties():
    """Repeat only the two historical availability probes. Never apply that mask to terrain."""
    import snowrecon_us72 as old

    old.batches()
    save(
        OUT / "availability.json",
        {k: read(W / (k + ".retry")) for k in ("Blaine", "Valley")},
    )


def publish():
    from collections import Counter
    from pathlib import Path

    with patch.object(a, "OUT", OUT):
        a.measurements()
    measured = read(W / "measured")
    assert set(measured) == {j for js in read(W / "picks").values() for j in js}
    pixels = {k: read(W / (k + ".pixels")) for k in read(W / "picks")}
    assert all(r["native"] == r["mosaic"] for table in pixels.values() for r in table)
    ledger = read(OUT / "corridors.geojson")
    layouts = {}
    for name in ["queue", "extensions"]:
        q = read(OUT / (name + ".json"))
        for j, v in q["layouts"].items():
            if j in measured:
                v["status"] = measured[j]["decision"]
                assert v["fit"] == measured[j]["fit"]
            if not v.get("travel"):
                geo = read(
                    W / "extensions" / ("coarse" + v["roots"][0] + ".neighbors")
                )["geo"]
                shape = sh.union_all(
                    [sh.from_wkb(bytes.fromhex(geo[i])) for i in j.split("+")]
                )
                trips = a.n.access.build(
                    Path.home() / ".cache/snowrecon/story/access",
                    [
                        (
                            "audit",
                            [
                                [
                                    j,
                                    None,
                                    None,
                                    sh.geometry.mapping(a.transform(m.edge.ll, shape)),
                                ]
                            ],
                        )
                    ],
                )
                v.update(
                    travel=a.n.travel(trips, j),
                    travel_basis="unclipped footprint for boundary review",
                )
            layouts[j] = v
        save(OUT / (name + ".json"), q)
    for f in ledger["features"]:
        p = f["properties"]
        for l in p["land"]["lots"]:
            i = l["parcel"]
            rows = {j: v["status"] for j, v in layouts.items() if i in v["roots"]}
            l.update(layouts=rows, reason="see individual layout outcomes")
        p["land"]["outcomes"] = Counter(
            status
            for status in {
                j: k for l in p["land"]["lots"] for j, k in l["layouts"].items()
            }.values()
        )
    save(OUT / "corridors.geojson", ledger)
    old = read(BASE / "sites.json")
    holds = {
        j: {k: v[k] for k in ("fit", "return_m", "travel", "decision", "county")}
        for j, v in old["measured"].items()
        if v["decision"] == "floor_near_miss"
    }
    near = read(BASE / "floor_near_miss.json")
    near["measured_holds"] = holds
    near["corridor_alternatives"] = {
        j: v["fit"]
        for j, v in layouts.items()
        if v.get("fit", {}).get("status") == "floor_near_miss"
    }
    save(OUT / "floor_near_miss.json", near)
    m.u.disk_sample()
    log = [
        int(line.split()[3]) * 1024
        for line in (W / "disk").read_text().splitlines()
        if line.startswith("/")
    ]
    log += read(OUT / "calibration.json")["free_bytes"]
    used = int((W / "bytes").read_text())
    assert min(log) >= 5 * 2**30 and used <= 2**31
    save(OUT / "meter.json", {"bytes": used, "free_bytes": log})
    save(
        OUT / "sites.json",
        {
            "measured": measured,
            "pixels": pixels,
            "history": history(),
            "queued": sorted(TWELVE),
            "rings": read(W / "rings"),
            "affiliation": read(W / "affiliation"),
            "pins": read(W / "pins"),
            "module": a.PIN,
            "module_sha256": pinned_module(),
            "holds": holds,
            "counts": Counter(v["status"] for v in layouts.values()),
        },
    )


def corridor_gap(f, counties):
    """Record private-length evidence only, without treating a map gap as title."""
    import json
    from collections import defaultdict

    r = f["properties"]
    path = W / (r["batch"] + "-" + str(r["rank"]) + ".gap")
    if path.exists():
        return read(path)
    line = a.transform(m.edge.xy, sh.geometry.shape(f["geometry"]))
    checks = {}
    for c, p in counties.items():
        if not p.intersects(line):
            continue
        url = m.source(c)[0]
        v = checks[c] = {"url": url}
        if (
            c == "Blaine"
            and read(OUT / "availability.json")[c]["status"] == "pending_retry"
        ):
            v["status"] = "pending_retry"
            continue
        try:
            ids = (
                m.post(
                    url,
                    geometry=json.dumps(
                        {
                            "paths": [list(line.coords)],
                            "spatialReference": {"wkid": 5070},
                        }
                    ),
                    geometryType="esriGeometryPolyline",
                    inSR=5070,
                    spatialRel="esriSpatialRelIntersects",
                    returnIdsOnly="true",
                )["objectIds"]
                or []
            )
            v["records"] = len(ids)
            pieces = defaultdict(list)
            for row, _ in m.object_rows(c, sorted(ids)):
                if row["geometry"] and not row["public"]:
                    pieces[row["pid"]].append(
                        sh.make_valid(sh.geometry.shape(row["geometry"]))
                    )
            v["lots"] = []
            for i, parts in sorted(pieces.items()):
                shape = a.transform(m.edge.xy, sh.union_all(parts))
                length = line.intersection(shape).length
                bottom = shape.covers(sh.Point(r["bottom"]))
                status = (
                    "unkeyed"
                    if not i
                    else "block check pending"
                    if bottom or length >= line.length / 2
                    else "below half without base"
                )
                v["lots"].append(
                    {
                        "parcel": i,
                        "length_m": length,
                        "bottom": bottom,
                        "status": status,
                    }
                )
            v["status"] = "checked"
        except m.SOURCE_ERRORS as e:
            v.update(status="pending_retry", reason=m.reason(e))
    save(path, checks)
    return checks


def gaps():
    from concurrent.futures import ThreadPoolExecutor

    counties = {c: a.transform(m.edge.xy, g) for c, g in m.counties().items()}
    d = read(OUT / "terrain.geojson")
    rows = [f for f in d["features"] if f["properties"]["outside_pad_m"]]
    with ThreadPoolExecutor(3) as pool:
        for f, h in zip(rows, pool.map(lambda f: corridor_gap(f, counties), rows)):
            r = f["properties"]
            r["checks"] = h
            r["status"] = (
                "pending_retry"
                if not h or any(v["status"] == "pending_retry" for v in h.values())
                else "block check pending"
                if any(
                    t["status"] == "block check pending"
                    for v in h.values()
                    for t in v["lots"]
                )
                else "no eligible parcel verified"
            )
            print(r["county"], r["rank"], r["status"], flush=True)
    save(OUT / "terrain.geojson", d)
    gap_meter()


def gap_meter():
    m.u.disk_sample()
    log = [
        int(line.split()[3]) * 1024
        for line in (W / "disk").read_text().splitlines()
        if line.startswith("/")
    ]
    assert min(log) >= 5 * 2**30 and int((W / "bytes").read_text()) <= 2**31
    save(
        OUT / "gap-meter.json",
        {"free_bytes": log, "bytes": int((W / "bytes").read_text())},
    )


def split_boundary(url, field, area):
    """As in #572, avoid transferring the very large private polygon."""
    if field != "ADMIN_AGENCY_CODE":
        return original_boundary(url, field, area)
    box = area.envelope.buffer(0.0004)
    rows = m.u.clean_request(
        url,
        f="json",
        where="1=1",
        geometry=",".join(map(str, box.bounds)),
        geometryType="esriGeometryEnvelope",
        inSR=4326,
        returnGeometry="false",
        outFields="OBJECTID,ADMIN_AGENCY_CODE",
    )["features"]
    parts = []
    print("SMA", len(rows), flush=True)
    for row in rows:
        code = row["attributes"][field]
        if code in ("PVT", "PRIVATE", "P"):
            continue
        assert code
        oid = int(row["attributes"]["OBJECTID"])
        cache = W / f"sma-{oid}"
        if not cache.exists():
            features = m.u.clean_request(
                url,
                f="geojson",
                returnZ="false",
                returnM="false",
                where=f"OBJECTID={oid}",
                outFields=field,
                outSR=4326,
            )["features"]
            assert len(features) == 1 and features[0]["properties"][field] == code
            cache.write_bytes(sh.geometry.shape(features[0]["geometry"]).wkb)
        geom = sh.make_valid(
            sh.clip_by_rect(sh.from_wkb(cache.read_bytes()), *box.bounds)
        )
        if code in ("UNK", "UND"):
            save(W / f"undetermined-{oid}.json", sh.geometry.mapping(geom))
            continue
        parts.append((code, a.transform(m.edge.xy, geom)))
    return sh.union_all([g for c, g in parts]), sh.union_all(
        [
            g
            for c, g in parts
            if c
            in ("BLM", "USFS", "FS", "U.S. FOREST SERVICE", "BUREAU OF LAND MANAGEMENT")
        ]
    )


original_boundary = m.boundary


def regional():
    """Attach first-ring comparison ledgers to any new corridor with a candidate."""
    from concurrent.futures import ThreadPoolExecutor

    d = read(OUT / "terrain.geojson")
    jobs = sorted(
        {
            (c, l["parcel"])
            for f in d["features"]
            for c, v in f["properties"].get("checks", {}).items()
            for l in v.get("lots", [])
            if l["status"] == "block check pending"
        }
    )
    ledgers = {}
    with (
        patch.dict(m.adapter.COMPARE, {"Kootenai": "Name"}),
        ThreadPoolExecutor(3) as pool,
    ):
        for (c, i), record in zip(jobs, pool.map(lambda pair: recover(*pair), jobs)):
            ledgers[i] = dict(
                county=c, **{k: v for k, v in record.items() if k != "geo"}
            )
    save(OUT / "regional-blocks.json", ledgers)
    for f in d["features"]:
        p = f["properties"]
        p["land"] = {
            "lots": [
                dict(l, county=c, neighbours=i)
                for c, v in p.get("checks", {}).items()
                for l in v.get("lots", [])
                if (i := l["parcel"]) in ledgers
            ]
        }
    save(W / "corridors.geojson", d)
    for c in {c for c, _ in jobs}:
        cached = W / (c + ".queue")
        if cached.exists() and any(
            v.get("status") == "pending_retry" for v in read(cached).values()
        ):
            cached.unlink()
    with patch.object(a, "OUT", W), patch.object(m, "boundary", split_boundary):
        a.queued()
    q = read(W / "queue.json")
    from pathlib import Path

    geo = {
        i: sh.from_wkb(bytes.fromhex(g))
        for _, key in jobs
        for i, g in read(W / ("coarse" + key + ".neighbors"))["geo"].items()
    }
    unclassified = sh.union_all(
        [
            a.transform(m.edge.xy, sh.geometry.shape(read(p)))
            for p in W.glob("undetermined-*.json")
        ]
    )
    for i, v in q["cuts"].items():
        v["undetermined_m2"] = unclassified.intersection(geo[i]).area
        assert v["undetermined_m2"] == 0
    missing = []
    for j, v in q["layouts"].items():
        if "travel" in v:
            continue
        g = sh.union_all([geo[i] for i in j.split("+")])
        missing.append([j, None, None, sh.geometry.mapping(a.transform(m.edge.ll, g))])
    if missing:
        trips = a.n.access.build(
            Path.home() / ".cache/snowrecon/story/access", [("audit", missing)]
        )
        for j, *_ in missing:
            q["layouts"][j].update(
                travel=a.n.travel(trips, j),
                travel_basis="unclipped footprint for review",
            )
    save(OUT / "regional-layouts.json", q)
    for f in d["features"]:
        r = f["properties"]
        for l in r.pop("land")["lots"]:
            i = l["parcel"]
            options = {
                j: v["status"] for j, v in q["layouts"].items() if i in v["roots"]
            }
            l["status"] = ledgers[i].get(
                "status",
                "see block ledger" if options else "unknown ownership or public",
            )
            l["sets"] = options
            for entry in r["checks"][l["county"]]["lots"]:
                if entry["parcel"] == i:
                    entry.update(status=l["status"], sets=options)
        if r["status"] == "block check pending":
            r["status"] = "see block ledger"
    save(OUT / "terrain.geojson", d)
    near = read(OUT / "floor_near_miss.json")
    near["regional"] = {
        j: v["fit"]
        for j, v in q["layouts"].items()
        if v.get("fit", {}).get("status") == "floor_near_miss"
    }
    save(OUT / "floor_near_miss.json", near)
    gap_meter()


def terrain_review():
    """Deduplicate ranked comparisons. PAD gaps alone cannot establish private land."""
    import numpy as np

    candidates = {}
    for p in sorted(OUT.glob("batch*.json")):
        for f in read(p)["shortlist"]:
            r = f["properties"]
            k = tuple(r["bottom"])
            r["batch"] = p.name
            r["upper"]["floor_provisional"] = True
            if (
                k not in candidates
                or candidates[k]["properties"]["drop_m"] < r["drop_m"]
            ):
                candidates[k] = f
    counties = {k: a.transform(m.edge.xy, p) for k, p in m.counties().items()}
    g, o, _ = m.edge.pad("id")
    fee = sh.STRtree(sh.get_parts(g[o != "PVT"]))
    hits = read(OUT / "availability.json")
    ordered = sorted(candidates.values(), key=lambda f: -f["properties"]["rank_m"])
    for index, f in enumerate(ordered, 1):
        r = f["properties"]
        end = sh.Point(r["bottom"])
        r["county"] = next(k for k, geom in counties.items() if geom.covers(end))
        line = a.transform(m.edge.xy, sh.geometry.shape(f["geometry"]))
        assert np.allclose(line.coords[-1], r["bottom"], rtol=0, atol=0.001)
        public = m.edge.clip(fee, line.envelope.buffer(10))
        gap = line.difference(public).length
        r.update(
            shortlist_position=index,
            length_m=line.length,
            outside_pad_m=gap,
            status="mapped public corridor"
            if not gap
            else "pending_retry"
            if hits.get(r["county"], {}).get("status") == "pending_retry"
            else "parcel check pending",
        )
    save(OUT / "terrain.geojson", {"type": "FeatureCollection", "features": ordered})
    from collections import Counter

    print(Counter(f["properties"]["status"] for f in ordered))


def summary():
    terrain_review()
    prior = read(BASE / "coverage.json")["windows"]
    pending = {(b["x"], b["y"]): b for b in prior if "missing" in b}
    runs = {}
    partial = []
    for p in sorted(OUT.glob("batch*.json")):
        r = read(p)
        # All regional S3 floors are nearest-node proxies, including rejected rows.
        for row in r["screen"]["checks"] + [f["properties"] for f in r["shortlist"]]:
            row["upper"]["floor_provisional"] = True
        save(p, r)
        for b in r["windows"]:
            if b["finite"] < 1400**2:
                partial.append(
                    {
                        "x": b["x"],
                        "y": b["y"],
                        "missing_cells": 1400**2 - b["finite"],
                        "batch": p.name,
                    }
                )
            pending.pop((b["x"], b["y"]))
        runs[p.name] = {
            "count": len(r["windows"]),
            "origins": sum(b["count"] for b in r["windows"]),
            "bottoms": r["screen"]["bottoms"],
            "shortlist": len(r["shortlist"]),
            "bytes": r["bytes"],
            "free": min(r["free_bytes"]),
            "errors": r["errors"],
        }
    save(
        OUT / "index.json",
        {
            "runs": runs,
            "screened": len(prior) - len(pending),
            "partial": partial,
            "remaining": list(pending.values()),
            "total": len(prior),
        },
    )
    print(runs, len(pending))


if __name__ == "__main__":
    pinned_module()
    if sys.argv[1] == "controls":
        controls()
    else:
        assert read(OUT / "calibration.json")["ranking"][-1]["land"] == gate.EXCLUDED
        m.init()
        stages = {
            stage.__name__: stage
            for stage in (
                setup,
                follow,
                extend,
                additional,
                counties,
                verify,
                publish,
                gaps,
                regional,
                summary,
            )
        }
        stages[sys.argv[1]]()
