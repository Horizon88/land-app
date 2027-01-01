"""Compare historical gates on exact audited footprints. Read-only inputs."""

import json
from collections import Counter, defaultdict
from unittest.mock import patch

import snowrecon_bitterroot80 as c
from snowrecon_bitterroot80 import W, b, edge, gate, m, read, save, sh, transform

PIN = "8b5eae4feccb5676c208076ea9bf92a5b7fe8e91"
D = c.DOC.parent / "floor86"
ROOT = D.parents[2]
STATES = ("ID", "OR", "WA", "WY")
URL = b.n.w.URLS["WA"]
FIELD = "ORIG_PARCEL_ID"


def audit():
    return json.loads(c.pinned(PIN, "docs/snowrecon_us/audit82/audit.json"))


def select(data):
    return {
        k: v for k, v in data.items() if v.get("replay_status") and v["state"] in STATES
    }


def query(**kw):
    with patch.object(m.u, "disk_sample", b.rb.disk):
        r = m.post(
            URL,
            outFields="ORIG_PARCEL_ID,COUNTY_NM",
            f="geojson",
            outSR=4326,
            geometryPrecision=9,
            **kw,
        )
    assert not r.get("properties", {}).get("exceededTransferLimit")
    for f in r["features"]:
        v = f["properties"]
        yield v[FIELD], v["COUNTY_NM"], sh.make_valid(sh.geometry.shape(f["geometry"]))


def parcels():
    data = audit()
    flags = select(data)
    assert len(flags) == 123 and all(v["source"] == URL for v in flags.values())
    ids = {i for v in flags.values() for i in v["lots"]}
    more = {
        i
        for v in data.values()
        if v["state"] == "WA" and v.get("source") == URL and 384 not in v["ranks"]
        for i in v["lots"]
    }
    geo = defaultdict(list)
    for batch in [sorted(ids), *c.a.chunks(sorted(more - ids), 35)]:
        for i, county, p in query(
            where=FIELD + " IN (" + ",".join(map(repr, batch)) + ")"
        ):
            geo[i, county].append(p)
    counts = Counter(i for i, county in geo)
    out = {
        i: {"county": county, "geometry": sh.geometry.mapping(sh.union_all(p))}
        for (i, county), p in geo.items()
        if counts[i] == 1
    }
    print(len(out), len(more), ids - out.keys(), len(more - out.keys()))
    save(W / "parcels", out)
    for v in flags.values():
        g = sh.union_all([sh.geometry.shape(out[i]["geometry"]) for i in v["lots"]])
        f = gate.site_fit(g)
        assert all(v["fit"][k] == f[k] for k in v["fit"])
    print("verified", len(flags))


def contacts(i, v):
    import re

    p = transform(edge.xy, sh.geometry.shape(v["geometry"]))
    result = []
    for j, county, g in query(
        geometry=",".join(map(str, transform(edge.ll, p.buffer(6)).bounds)),
        geometryType="esriGeometryEnvelope",
        inSR=4326,
        spatialRel="esriSpatialRelIntersects",
    ):
        if j == i and county == v["county"]:
            continue
        q = transform(edge.xy, g)
        if q.distance(p) > 5:
            continue
        intersection = p.intersection(q)
        length = p.boundary.intersection(q.boundary).length
        result.append(
            {
                "lot": j if re.fullmatch("[A-Za-z0-9. -]+", j or "") else None,
                "county": county,
                "edge_m": length,
                "overlap_m2": intersection.area,
                "gap_m": q.distance(p),
                "edge": length > 0,
            }
        )
    return {"county": v["county"], "neighbours": result}


def rings():
    import re
    from concurrent.futures import ThreadPoolExecutor

    geo = read(W / "parcels")
    wanted = {}
    for v in audit().values():
        if v["state"] != "WA" or excluded(v):
            continue
        code = {"Lewis": "41", "Pierce": "53"}.get(v.get("county"))
        tag = (
            re.match(r"(?:PNW|SC|WEC)-53(\d\d\d)-", v["names"][0])
            if v["names"]
            else None
        )
        if tag:
            code = str(int(tag[1]))
        if code:
            for i in v["lots"]:
                wanted[i] = code
    for batch in c.a.chunks(sorted(wanted), 30):
        for i, county, p in query(
            where=FIELD + " IN (" + ",".join(map(repr, batch)) + ")"
        ):
            if county == wanted[i]:
                if i in geo:
                    p = sh.union_all([p, sh.geometry.shape(geo[i]["geometry"])])
                geo[i] = {"county": county, "geometry": sh.geometry.mapping(p)}
    save(W / "all", geo)
    print("unmatched", len(wanted.keys() - geo.keys()))

    def one(i):
        dest = W / ("ring-" + i)
        if not dest.exists():
            try:
                save(dest, contacts(i, geo[i]))
            except (OSError, ValueError, AssertionError) as e:
                print(i, type(e).__name__)
                return None
        return read(dest)

    with ThreadPoolExecutor(3) as ex:
        out = {i: v for i, v in zip(geo, ex.map(one, geo)) if v is not None}
    print(len(out))
    save(D / "adjacency.json", out)


KING = "https://services.arcgis.com/Ej0PsM5Aw677QF1W/arcgis/rest/services/PARCEL_ADDRESS_PUB_AREA_3069/FeatureServer/0"


def county():
    from snowrecon_ut63 import tuple_key

    ledger = read(D / "adjacency.json")
    ids = {i for i, v in ledger.items() if v["county"] == "33"}
    ids.update(
        x["lot"]
        for i, v in ledger.items()
        if v["county"] == "33"
        for x in v["neighbours"]
        if x["lot"] and x["county"] == "33"
    )
    tokens = defaultdict(set)
    info = {}
    for batch in c.a.chunks(sorted(ids), 40):
        with patch.object(m.u, "disk_sample", b.rb.disk):
            res = m.post(
                KING,
                where="PIN IN (" + ",".join(map(repr, batch)) + ")",
                outFields="PIN,KCTP_ATTN,KCTP_ADDR,KCTP_CTYST,KCTP_ZIP,APPRLNDVAL,APPR_IMPR",
                returnGeometry="false",
            )
        for f in res["features"]:
            v = f["attributes"]
            i = v["PIN"]
            who = edge.ob.normalize(v["KCTP_ATTN"] or "")
            unit = tuple_key(v["KCTP_ADDR"], v["KCTP_CTYST"], v["KCTP_ZIP"])
            if who and unit:
                tokens[i].add((who, unit))
            info[i] = {
                "improved": v["APPR_IMPR"] > 0 if v["APPR_IMPR"] is not None else None,
                "high_value": v["APPRLNDVAL"] + v["APPR_IMPR"] >= 1e6
                if None not in (v["APPRLNDVAL"], v["APPR_IMPR"])
                else None,
            }
    print("king", len(ids), len(info), len(tokens))
    save(
        D / "county.json",
        {
            "url": KING,
            "requested": len(ids),
            "returned": len(info),
            "comparable": len(tokens),
            "lots": {
                i: dict(
                    info.get(i, {}),
                    tax_contact_only=len(tokens[i]) == 1,
                    matching_edges=[
                        x["lot"]
                        for x in ledger[i]["neighbours"]
                        if x["edge"]
                        and len(tokens[i]) == 1
                        and tokens[i] == tokens.get(x["lot"])
                    ],
                )
                for i in sorted(ledger)
                if i in ids
            },
        },
    )


def index():
    geo = read(W / "all")
    jobs = {}
    for k, v in audit().items():
        if (
            v["state"] == "WA"
            and v.get("county") in ("Lewis", "Pierce")
            and v.get("comparison")
        ):
            jobs[k] = b.n.row(
                k,
                sh.union_all(
                    [sh.geometry.shape(geo[i]["geometry"]) for i in v["lots"]]
                ),
            )
    save(W / "jobs", jobs)
    c.west.metadata()
    for k in jobs:
        print(k, read(W / (k + ".json")))


def connected(lots, ledger, matches=None):
    # Only positive shared edge length counts. A common corner cannot join a block.
    seen = {lots[0]}
    for _ in lots:
        seen.update(
            {
                x["lot"]
                for i in seen
                for x in ledger[i]["neighbours"]
                if x["edge_m"] > 0
                and x["lot"] in lots
                and x["county"] == ledger[x["lot"]]["county"]
                and (matches is None or x["lot"] in matches[i]["matching_edges"])
            }
        )
    return seen == set(lots)


def excluded(v):
    if 384 in v["ranks"] or 459 in v["ranks"] or "204905-6400" in v["lots"]:
        return "operating terrain"
    if 157 in v["ranks"] or 2 in v["ranks"] and v["state"] == "ID":
        return "Edmund batch"
    if "RP38N14E270010A" in v["lots"]:
        return "operating land review"
    if v.get("scope", "").startswith("#592"):
        return "#592 discretion_final"
    if v.get("county") == "Sweet Grass":
        return "Montana control misfiled as WA in audit"
    if v["state"] in ("WY", "OR"):
        return v["scope"]
    return None


def gaps():
    ring = read(D / "adjacency.json")
    king = read(D / "county.json")["lots"]
    prior = read(D.parent / "id74/sites.json")
    boundary = read(ROOT / "data/snowrecon_us_neighbour_lidar_boundary.json")["sites"]
    other = read(ROOT / "data/snowrecon_us_id_counties_follow.json")["sites"]
    live = read(D / "idaho.json")
    ledger = {}
    for k, v in audit().items():
        if v["state"] not in STATES:
            continue
        gaps = [i for i, t in v["cells"].items() if t.startswith("gap")]
        x = ledger[k] = {
            "state": v["state"],
            "gaps": gaps,
            "source": v["refs"][0],
            "deferred": excluded(v),
            "evidence": {},
        }
        if x["deferred"]:
            continue
        ids = v["lots"]
        if v["state"] == "WA":
            if set(ids) <= ring.keys():
                x["evidence"]["R1"] = {
                    "source": "adjacency.json",
                    "edge_connected": connected(ids, ring),
                }
                x["ownership"] = "ownership_unverified"
                if set(ids) <= king.keys():
                    x["tax_contact_edge_chain"] = connected(ids, ring, king) and all(
                        king[i]["tax_contact_only"] for i in ids
                    )
                    for field in ("high_value", "improved"):
                        values = [king[i].get(field) for i in ids]
                        x[field] = (
                            True if any(values) else None if None in values else False
                        )
            continue
        if prior["layouts"].get(k, {}).get("fit"):
            x["evidence"]["S4"] = {
                "source": "id74/sites.json",
                "fit": prior["layouts"][k]["fit"],
            }
        if k in prior["measured"]:
            r = prior["measured"][k]
            assert not r["missing"] and r["native"]
            x["evidence"]["R6"] = {
                "source": "id74/sites.json",
                "required": r["required"],
                "missing": r["missing"],
                "return_m": r["return_m"],
                "decision": r["decision"],
            }
            x["evidence"]["R4"] = {
                t: r[t] for t in ("steep_pct", "steep_max_run_m", "exposure")
            }
        for name in v["names"]:
            if name in boundary and {
                j["root"].split(":")[-1] for j in boundary[name]["adjoining"]
            } == set(ids):
                x["evidence"]["R1"] = {
                    "source": "data/snowrecon_us_neighbour_lidar_boundary.json",
                    "site": name,
                    "contacts": len(boundary[name]["adjoining"]),
                }
            elif (
                name in other
                and other[name].get("adjoining")
                and {j.split(":")[-1] for j in other[name]["lots"]} == set(ids)
            ):
                x["evidence"]["R1"] = {
                    "source": "data/snowrecon_us_id_counties_follow.json",
                    "site": name,
                    "contacts": len(other[name]["adjoining"]),
                }
        if k in live and live[k]["status"] == "checked":
            x["evidence"]["R1"] = {
                "source": "idaho.json",
                "contacts": sum(map(len, live[k]["contacts"].values())),
            }
            x["same_record"] = live[k]["same_record"]
    for x in ledger.values():
        x["remaining"] = [g for g in x["gaps"] if g not in x["evidence"]]
    print(
        Counter(
            (x["state"], g)
            for x in ledger.values()
            for g in x["gaps"]
            if g in x["evidence"]
        )
    )
    save(D / "gaps.json", ledger)


def controls():
    d = audit()
    cache = json.loads(
        c.pinned("7761b48ceb8b122b09599b4c3644a5e4618153ed", "data/ut81/review.json")
    )["data"]
    s = read(D.parent / "id83/screen.json")["Idaho"]["rows"]
    cal = read(W.parent / "control/out/calibration.json")
    save(D / "calibration.json", cal)
    return [
        {
            "label": "Idaho County",
            "lots": list(s),
            "land": s["RP38N14E270010A"]["land"],
            "source": "#604",
        },
        {
            "label": "Cache",
            "lots": list(cache["cache"]["lots"]),
            "land": gate.EXCLUDED,
            "source": "7761b48c",
        },
        {
            "label": "Weber 57",
            "lots": d["230120211+231280034"]["lots"],
            "land": gate.EXCLUDED,
            "source": "7761b48c",
        },
        {
            "label": "Powder Mountain",
            "lots": cache["excluded"]["Powder Mountain neighbours"],
            "land": gate.EXCLUDED,
            "source": "7761b48c",
        },
        {
            "label": "Madison",
            "lots": d["25042535101010000+25042536101010000"]["lots"],
            "land": gate.EXCLUDED,
            "source": "#600",
        },
        {
            "label": "Yellowstone Club",
            "lots": cal["ranking"][-1]["lots"],
            "land": cal["ranking"][-1]["land"],
            "source": "calibration.json",
        },
    ]


def idaho():
    result = {}
    for k, v in audit().items():
        if (
            v["state"] != "ID"
            or not v.get("comparison")
            or excluded(v)
            or v.get("county") not in ("Boundary", "Bonner")
        ):
            continue
        county = v["county"]
        url, field = m.source(county)

        def fetch(county=county, url=url, **kw):
            with patch.object(m.u, "disk_sample", b.rb.disk):
                r = m.post(
                    url,
                    f="geojson",
                    outFields=m.adapter.fields(county),
                    outSR=4326,
                    geometryPrecision=9,
                    **kw,
                )
            if r.get("properties", {}).get("exceededTransferLimit"):
                raise ValueError("truncated")
            records = defaultdict(list)
            for f in r["features"]:
                rec, token = m.adapter.sanitize(county, f)
                records[rec["pid"]].append(
                    (token, sh.make_valid(sh.geometry.shape(f["geometry"])))
                )
            return {
                i: (
                    parts[0][0] if len({t for t, g in parts}) == 1 else None,
                    sh.union_all([g for t, g in parts]),
                )
                for i, parts in records.items()
            }

        entry = result[k] = {"source": url, "contacts": {}}
        try:
            roots = fetch(where=field + " IN (" + ",".join(map(repr, v["lots"])) + ")")
            if set(roots) != set(v["lots"]):
                raise ValueError("unresolved")
            entry["same_record"] = (
                all(t for t, p in roots.values())
                and len({t for t, p in roots.values()}) == 1
            )
            for i, (t, p) in roots.items():
                near = fetch(
                    geometryType="esriGeometryEnvelope",
                    geometry=",".join(map(str, p.buffer(0.00012).bounds)),
                    inSR=4326,
                    spatialRel="esriSpatialRelIntersects",
                )
                if i not in near:
                    raise ValueError("root missing")
                entry["contacts"][i] = [
                    {
                        "lot": j or None,
                        "same_record": bool(t and t == other),
                        "edge_m": transform(
                            edge.xy, p.boundary.intersection(g.boundary)
                        ).length,
                        "gap_m": transform(edge.xy, p).distance(transform(edge.xy, g)),
                    }
                    for j, (other, g) in near.items()
                    if j != i
                    and transform(edge.xy, p).distance(transform(edge.xy, g)) <= 5
                ]
            entry["status"] = "checked"
        except (OSError, ValueError, KeyError) as exc:
            entry.update(status="ownership_unverified", reason=type(exc).__name__)
        print(k, entry["status"])
        save(D / "idaho.json", result)


def fit(g):
    f = gate.site_fit(g)
    return {k: f[k] for k in ("n", "r2", "floor_m", "stations", "status")}


def inputs(r):
    g = r["gates"]
    row = {
        "road_m": r["road_m"],
        "steep_sustained": r["steep_max_run_m"] >= gate.rt.terrain.SUSTAINED_M,
        "return_15_25_m": r["return_m"],
        "transport": bool(g["transport"]["value"]),
        "vert_above_floor_m": r["vertical_m"],
        "ski_ac_above_floor": g["floor"]["ski_ac"],
        "models": {gate.us.CFG["active"]: {"days_without_refill": r["days"]}},
    }
    if "vertical" in g:
        row["drop"] = g["vertical"]["value"]
    assert gate.us.evaluate(row)["gates"] == g
    return row


def terrain(row, x):
    e = gate.us.evaluate(row)
    if gate.steep_discretion(row, x["cat_clear"], x["return_clear"]):
        return "discretion_with_steep_review"
    if (
        x["cat_clear"]
        and x["return_clear"]
        and {k for k, v in e["gates"].items() if not v["pass"]} == {"steep"}
    ):
        return "steep terrain review"
    return e["tier"]


def compare(x, old, own):
    raw = inputs(x)
    before = terrain(raw, x)
    status = gate.floor_status(own)
    if status != "qualified":
        return {"before": before, "after": status, "classification": "to_" + status}
    revised = max(
        0,
        min(
            raw.get("drop", float("inf")),
            x["vertical_m"] + old["floor_m"] - own["floor_m"],
        ),
    )
    changed = dict(raw, vert_above_floor_m=revised)
    after = terrain(changed, x)
    clear = {"pass", "steep terrain review"}
    label = "unchanged"
    if before in clear and after not in clear:
        label = "pass_to_fail"
    elif before not in clear and after in clear:
        label = "fail_to_pass_candidate"
    elif after == "discretion_with_steep_review" and before != after:
        label = "to_M1_discretion"
    return {
        "before": before,
        "after": after,
        "classification": label,
        "old_vertical_m": x["vertical_m"],
        "vertical_m": revised,
        "margin_m": revised - 150,
        "old_gates": x["gates"],
        "new_gates": gate.us.evaluate(changed)["gates"],
    }


def replay():
    data = audit()
    flags = select(data)
    history = {
        (r["lots"], r["floor_m"]): r["result"]
        for r in read(ROOT / "data/snowrecon_us_block_meagher/retries.json")
        if r["result"]["status"] == "measured"
    }
    base = read(D.parent / "wa-west/fits.json")["snoqualmie-w"]
    old = fit(sh.Point(*reversed(base["center"])))
    assert all(old[k] == base[k] for k in ("n", "r2", "floor_m"))
    geo = read(W / "parcels")
    out = {}
    for k, v in flags.items():
        assert not excluded(v) and v["earlier_floor_m"] == old["floor_m"]
        x = history[k, v["earlier_floor_m"]]
        g = sh.union_all([sh.geometry.shape(geo[i]["geometry"]) for i in v["lots"]])
        own = fit(g)
        assert all(own[i] == val for i, val in v["fit"].items())
        out[k] = dict(
            lots=v["lots"],
            source=v["historic_ref"],
            state=v["state"],
            published=v.get("comparison"),
            travel=v["travel"],
            old=old,
            own=own,
            return_m=x["return_m"],
            steep_max_run_m=x["steep_max_run_m"],
            cat_clear=x["cat_clear"],
            return_clear=x["return_clear"],
            days=x["days"],
            road_m=x["road_m"],
            **compare(x, old, own),
        )
    save(D / "compare.json", out)


def publish():
    import hashlib

    import numpy as np

    rows = read(D / "compare.json")
    allrows = audit()
    assert set(rows) == set(select(allrows))
    native = {}
    for k, job in read(W / "jobs").items():
        info = read(W / (k + ".info"))
        checks = read(W / (k + ".identity"))
        z, t = c.a.m.raster(W / k)
        assert hashlib.sha256(z.tobytes()).hexdigest() == info["sha256"]
        _, p, _ = gate.rt.project(job)
        need = c.a.m.nw.a.geometry_mask([p.buffer(5)], z.shape, t, invert=True)
        assert np.count_nonzero(need & ~np.isfinite(z)) == info["missing"] > 0
        assert all(q["different"] == 0 and q["resolution_m"] == 1 for q in checks)
        native[k] = dict(
            info,
            identity=checks,
            required=int(need.sum()),
            status="pending_lidar",
            travel=allrows[k]["travel"],
        )
    labels = [
        "unchanged",
        "fail_to_pass_candidate",
        "pass_to_fail",
        "to_floor_near_miss",
        "to_no_R0_floor",
        "to_M1_discretion",
    ]
    table = {
        st: {
            label: sum(
                v["state"] == st and v["classification"] == label for v in rows.values()
            )
            for label in labels
        }
        for st in STATES
    }
    attention = {
        k: v
        for k, v in rows.items()
        if v["published"] and v["classification"] == "pass_to_fail"
    }
    queue = sorted(
        [
            k
            for k, v in rows.items()
            if v["classification"] in ("fail_to_pass_candidate", "to_M1_discretion")
        ],
        key=lambda k: abs(rows[k]["margin_m"]),
    )
    assert not queue
    disk = [
        int(n)
        for file in [
            W / "disk",
            W.parent / "control/cal/disk",
            W.parent / "control/cal/coarse/disk",
        ]
        for n in file.read_text().splitlines()
    ]
    meter = int((W / "bytes").read_text()) + int(
        (W.parent / "control/bytes").read_text()
    )
    assert min(disk) >= 5 * 2**30 and meter <= 2**31
    save(
        D / "summary.json",
        {
            "pin": PIN,
            "module": c.PIN,
            "sha256": c.SHA,
            "source": URL,
            "flags": sum(bool(v.get("replay_status")) for v in allrows.values()),
            "states": table,
            "attention": attention,
            "queue": queue,
            "native": native,
            "bytes": meter,
            "free_bytes": disk,
            "controls": controls(),
        },
    )


if __name__ == "__main__":
    import sys

    D.mkdir(exist_ok=True)
    if sys.argv[1] == "controls":
        c.DOC = W / "out"
        c.controls()
    else:
        c.init()
        {
            fn.__name__: fn
            for fn in (
                parcels,
                rings,
                county,
                index,
                c.native,
                idaho,
                replay,
                gaps,
                publish,
            )
        }[sys.argv[1]]()
