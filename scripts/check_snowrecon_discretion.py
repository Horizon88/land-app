"""Replay cutoff decisions and reconcile the separate, conditional MOJ packet."""

from collections import Counter
import json
import re
import shapely as sh
import snowrecon_hokkaido_wholelot as d


def require(condition, message):
    if not condition:
        raise ValueError(message)


def privacy(text):
    require(not re.search(r"owner|所有者|氏名|登記名義|住所", text, re.I), "private field")


def check_record(r):
    key = r["fingerprint"]
    needs = r["needs"]
    fail = d.misses(r["values"], needs) if "values" in r else None
    require(fail == r.get("misses"), key + " measurement")
    if "gates" not in r:
        require(
            r["tier"] == ("re-measure needed" if fail is None else "held"), key + " missing evidence"
        )
        require("discretion" not in needs, key + " missing gates")
        return
    shape = sh.geometry.shape(r["geometry"])
    require(r["outline"] == d.audit.digest(shape), key + " outline")
    lots = r["lots"]
    require(
        all(set(x) == {"fingerprint", "area_m2", "所在", "地番"} and x["area_m2"] > 0 for x in lots),
        key + " fields",
    )
    require(key == d.b.lot_key(dict(municipality=r["town"], parcels=lots)), key + " lot identity")
    proof = r["audit"]
    require(
        r["count"] == len(lots) == proof["parcels"] and proof["sha256"] in d.audit.MANIFEST, key + " XML"
    )
    require(
        r["gates"]["audit"] == (proof["status"] in d.inputs.PASSING and not proof["fixes"]),
        key + " audit",
    )
    if r["gates"]["audit"]:
        require(
            proof["hashes"] == [p["fingerprint"] for p in lots] and not proof["errors"], key + " matches"
        )
    require(r["gates"]["coverage"] == (r["coverage"] == 1), key + " coverage")
    require(r["gates"]["steep"] == (r["steep"] < d.inputs.STEEP_LIMIT), key + " steep")
    require(r["gates"]["land"] == (r["land_use"] in ("none", "notice")), key + " use")
    require(
        r["gates"]["registry"] is False or all(t != r["town"] for _, t in d.b.japan.LISTED),
        key + " registry",
    )
    require(
        r["km"]
        == d.deck.proximity(
            list(shape.centroid.coords[0]),
            d.b.read(d.inputs.DECISION_PROOF)["lifts"],
            dict(d.deck.lift_areas()),
        ),
        key + " proximity",
    )
    for trial in r["attempts"]:
        if trial["mode"] == "station":
            require(r["station_votes"] >= 12, key + " station")
        code = d.b.climate.mesh_code(*trial["point"][::-1])
        normal = d.snow(code, "Shiribeshi", "v1")
        require(
            trial["snow"] == normal
            and trial["gates"]["snow"] == normal["G02-12"]["verdict"]
            and trial["gates"]["current_snow"] == (normal["G02-22"]["verdict"] == "pass"),
            key + " snow",
        )
        require(
            trial["gates"]["road"] == (trial["road_m"] is not None and trial["road_m"] <= 1000),
            key + " road",
        )
        require(trial["tier"] == d.classify(r["values"], trial["gates"], needs), key + " attempt")
    selected = min(
        r["attempts"], key=lambda a: ("conditional", "discretion", "unverified", "held").index(a["tier"])
    )
    require(all(r[k] == v for k, v in selected.items()), key + " mixed attempts")
    require((r["tier"] == "discretion") == ("discretion" in needs), key + " tier label")
    if r["tier"] == "discretion":
        limits = d.cutoffs(needs)
        differences = [t - r["values"][k] for k, t in limits.items() if r["values"][k] < t]
        require(len(differences) == 1 and 0 < differences[0] <= 5, key + " raw comparison")
        require(len(fail) == 1 and 0 < fail[0]["shortfall"] <= d.MARGIN, key + " shortfall")
    if r["tier"] in ("conditional", "discretion"):
        require(
            r["gates"]["snow"] == "pass"
            and r["gates"]["audit"]
            and all(all(d.audit.key(x)) for x in lots),
            key + " unreleased",
        )


def check(data):
    require(data["_inputs"] == d.stamps(), "stale inputs")
    require(data["inventory"] == d.scan(), "source review drift")
    require(data["status"] == d.PENDING and data["margin"] == d.MARGIN == 5, "margin")
    require(d.b.read(d.hb.CONFIG)["discretion_margin_m"] == d.MARGIN, "shared margin")
    shapes = {k: sh.geometry.shape(g) for k, g in data["map_lots"].items()}
    require(all(d.audit.digest(g) == k for k, g in shapes.items()), "MOJ map hashes")
    usage = data["usage"]
    require(
        data["caps"] == d.CAPS
        and usage["tiles"] <= 600
        and usage["msr"] <= 80
        and all(n <= 40 for n in usage["variants"].values()),
        "budget",
    )
    seen = set()
    rows = data["records"]
    by_outline = {r["outline"]: r for r in rows}
    require(by_outline[d.TRIM33]["values"]["median"] == 149.42245049717116, "base 33")
    require(
        {r["source"] for r in rows if isinstance(r.get("source"), int)} == set(d.LEGACY),
        "legacy inventory",
    )
    for r in rows:
        require(r["fingerprint"] not in seen, "duplicate")
        seen.add(r["fingerprint"])
        check_record(r)
        if r["tier"] in ("discretion", "unverified", "conditional"):
            ids = {x["fingerprint"] for x in r["lots"]}
            require(
                sh.union_all([shapes[k] for k in ids]).equals(sh.geometry.shape(r["geometry"])),
                "lot union",
            )
            require(
                r["neighbors"]
                and ids.isdisjoint(r["neighbors"])
                and set(r["neighbors"]) <= shapes.keys(),
                "neighbors",
            )
            if r["tier"] in ("discretion", "unverified"):
                require(all(r["gates"][k] is True for k in d.GATES if k != "current_snow"), "other hold")
                require(
                    (r["tier"] == "unverified")
                    == (r["gates"]["snow"] != "pass" or not r["gates"]["current_snow"]),
                    "snow hold",
                )
                require(r["gates"]["snow"] != "fail", "failed floor")
        if r.get("parent") and "lots" in r:
            parent = by_outline[r["parent"]]
            before = {p["fingerprint"] for p in parent["lots"]}
            after = {p["fingerprint"] for p in r["lots"]}
            require(before ^ after == {r["lot"]}, "not a one-lot variant")
    require(
        usage["variants"] == dict(Counter(r["parent"] for r in rows if r.get("parent"))), "trial count"
    )
    require(d.CSV.read_bytes() == d.packet(data).encode(), "CSV drift")
    privacy(json.dumps(data, ensure_ascii=False))
    privacy(d.CSV.read_text())
    print("Reconciled", len(rows), "whole-lot measurements", dict(Counter(r["tier"] for r in rows)))
    print("MOJ packet, gate decisions, exact misses, budget, stamps and privacy OK")


if __name__ == "__main__":
    check(json.loads(d.REPORT.read_bytes()))
