"""Offline reconciliation of the native survey, parcel audits and Plot Swipe packet."""

import re
from collections import Counter

import shapely as sh
import snowrecon_backlog_106 as run
from snowrecon_backlog_106 import ROOT, b, bst, c, fringe, growth, inputs, require

SHA = re.compile("[0-9a-f]{64}")


def check_lift(lift, geom):
    if lift["reason"] != "fits":
        require(
            lift["reason"]
            in {
                "no_pair",
                "clearance",
                "short",
                "long",
                "gain",
                "avg",
                "pitch",
                "cross",
            }
            and "metrics" not in lift,
            "failed attempt",
        )
        return
    m = lift["metrics"]
    t = growth.lift
    require(
        m["dem"] == "DEM1A"
        and m["tbar_ok"]
        and t.TBAR_MIN_LEN <= m["tbar_len_m"] <= t.TBAR_MAX_LEN
        and m["tbar_gain_m"] >= t.TBAR_MIN_GAIN
        and t.TBAR_MIN_AVG <= m["tbar_avg_deg"] <= t.TBAR_MAX_AVG
        and m["tbar_max_deg"] <= t.TBAR_MAX_PITCH
        and m["tbar_cross_deg"] <= t.TBAR_MAX_CROSS,
        "lift limits",
    )
    crs = b.core.local_crs(geom)
    poly = b.core.to_metres(geom, crs)
    line = b.core.to_metres(sh.LineString([p[:2] for p in lift["line"]]), crs)
    require(
        poly.covers(line)
        and poly.boundary.distance(line) >= t.CLEARANCE - 1e-6
        and abs(line.length - m["tbar_len_m"]) <= 0.00501
        and abs(lift["line"][1][2] - lift["line"][0][2] - m["tbar_gain_m"]) <= 0.00501,
        "lift profile",
    )


def check_trial(row, s, v, available):
    r = row["review"]
    gate = r["gate"]
    require(s["id"] == row["seed"] and row["fingerprint"] == v["fingerprint"], "source")
    missing = (set(v["keys"]) | set(v["missing"])) - available
    if gate == "dem1a_pending":
        keys = set(r["missing"])
        require(
            keys
            and missing <= keys
            and keys.isdisjoint(available)
            and all(run.KEY.fullmatch(k) for k in keys),
            "missing list",
        )
        return
    require(
        not missing
        and r["town"] == s["town"]
        and r["outline"] == v["fingerprint"]
        and r["lots"] == len(s["base"]) + len(v["added"]),
        "native footprint",
    )
    require(
        gate in {*bst.GATES, "no_reduction", "improved", "audit_hold", "not_uphill"},
        "stop gate",
    )
    if "lift" in row:
        geom = sh.union_all(
            [sh.geometry.shape(p["geometry"]) for p in s["base"] + v["added"]]
        )
        check_lift(row["lift"], geom)
    if gate not in {"no_reduction", "improved"}:
        require("needs" not in r, "stopped trial")
        return
    fits = row["lift"]["reason"] == "fits"
    require(
        r["tbar"] == fits
        and r["cat"]
        and row["cat"]
        and row["audit"] in inputs.PASSING,
        "construction",
    )
    require(
        r["floor_src"] == "G02-22"
        and r["floor"] == "pass"
        and r["road_m"] <= 1000
        and SHA.fullmatch(r["dem1a_sha256"]),
        "access, snow or terrain",
    )
    require(
        (gate == "improved")
        == growth.improves(s, {"needs": r["needs"], "miss": r.get("miss")}),
        "decision reduction",
    )
    if not r.get("miss"):
        natural = inputs.natural_pass(r)
        require(
            r["needs"] == fringe.resume.needs(natural, fits, None, s["registry"]),
            "minimal decisions",
        )
        failure = inputs.terrain_failure(
            dict(
                r,
                terrain_basis="dem1a",
                return_mode="natural" if natural else "graded",
                return_msr=r,
                steep_msr={"median": r["steep"]},
            )
        )
        require(not failure, "terrain")


def check_site(site, row, s, v, used, hashes):
    key = row["fingerprint"]
    r = row["review"]
    require(
        site["id"] == "R109-" + key[:12]
        and site["seed"] == s["id"]
        and site["fingerprint"] == key
        and r["gate"] == "improved"
        and site["tier"] == "conditional"
        and site["needs"] == r["needs"]
        and growth.improves(s, site),
        "winner",
    )
    require(
        site["town"] == s["town"]
        and (site["lane"] == "verify-doyu")
        == s["registry"]
        == any(n == s["town"] for _, n in b.japan.LISTED),
        "registry",
    )
    require(
        site["kokuyu_pct"] == site["hoan_pct"] == 0
        and site["permit"] in {"standard", "light"}
        and site["ha"] >= 3
        and site["cat_max_deg"] <= 25
        and site["road_m"] == site["access"]["distance_m"] <= 1000
        and (site["road_src"] == "osm" or b.scan.public_rdcl(site["access"])),
        "land and access",
    )
    require(
        site["cell"] == b.climate.mesh_code(*site["low"][::-1])
        and site["snow"]["G02-22"]["verdict"] == "pass"
        and site["dem"] == r["dem1a_sha256"],
        "snow and terrain",
    )
    require(
        [site["relief"], site["median"], site["p25"], site["steep"], *site["graded"]]
        == [
            r[k]
            for k in ("relief_1a", "median", "p25", "steep", "graded_3m", "graded_5m")
        ],
        "vertical",
    )
    m = site["map"]
    require(
        site["natural"] == inputs.natural_pass(r)
        and site["flag"] != r["tbar"]
        and m["cat"] == row["cat"]
        and m["tbar"] == row["lift"].get("line"),
        "routes",
    )
    audit = site["audit"]
    require(
        audit["status"] in inputs.PASSING
        and audit["sha256"] == s["sha256"]
        and not audit["errors"]
        and not audit["fixes"],
        "audit",
    )
    lots = m["parcels"]
    parts = s["base"] + v["added"]
    refs = bst.parcel_keys(site["town"], lots)
    shapes = [sh.geometry.shape(p["geometry"]) for p in lots]
    union = sh.union_all(shapes)
    ids = {c.digest(g) for g in shapes}
    require(
        c.digest(union) == key
        and union.equals(sh.geometry.shape(m["base"]))
        and [fringe.resume.preview.audit.digest(g) for g in shapes] == audit["hashes"]
        and len(refs) == len(ids) == len(parts) == len(lots) == audit["parcels"]
        and not (refs & used or ids & hashes),
        "lot audit",
    )
    for p, q in zip(lots, parts):
        require(
            p
            == {
                "所在": q["所在"],
                "地番": q["地番"],
                "geometry": q["geometry"],
                "area_m2": round(q["area_m2"], 2),
            },
            "whole lots",
        )
    used.update(refs)
    hashes.update(ids)


def check(d, prior):
    cohort = run.pending(prior)
    lookup = {v["fingerprint"]: (s, v) for s, v in cohort}
    manifest = d["manifest"]
    native = b.read(growth.SOURCES)["native"]
    require(
        3 <= len(manifest) <= d["limit"] <= run.CAP
        and not native.keys() & manifest.keys()
        and d["preflight"] == run.controls(cohort)
        and set(d["preflight"]) <= manifest.keys(),
        "preflight or cap",
    )
    require(
        0 <= d["peak_bytes"] <= run.SCRATCH_LIMIT
        and 0 <= d["cache_bytes"] <= len(manifest) * 1_000_000,
        "disk",
    )
    for k, h in manifest.items():
        require(run.KEY.fullmatch(k) and (h == "404" or SHA.fullmatch(h)), "tile pin")
        if h != "404":
            path = growth.native_path(k)
            if path.is_file() and path.stat().st_size:
                require(
                    growth.digest(path) == h
                    or (run.CACHE / (h + ".png")).is_file()
                    and growth.digest(run.CACHE / (h + ".png")) == h,
                    "tile bytes",
                )
    available = set(native) | {k for k, h in manifest.items() if h != "404"}
    rows = d["rows"]
    require(
        len(rows) == len(lookup) == 140
        and [r["fingerprint"] for r in rows] == run.schedule(cohort, d["margin_cm"]),
        "cohort or priority",
    )
    for row in rows:
        check_trial(row, *lookup[row["fingerprint"]], available)
    require(d["summary"] == run.summarize(rows, prior), "seed limits")
    chosen = {s["best"] for s in d["summary"].values()}
    expected = [
        r
        for r in rows
        if r["fingerprint"] in chosen and r["review"]["gate"] == "improved"
    ]
    by_id = {r["fingerprint"]: r for r in expected}
    require(
        len(expected) == len(d["sites"])
        and set(by_id) == {s["fingerprint"] for s in d["sites"]},
        "lookup selection",
    )
    used, hashes = set(), set()
    for site in d["sites"]:
        k = site["fingerprint"]
        check_site(site, by_id[k], *lookup[k], used, hashes)
    require(
        (ROOT / inputs.BACKLOG_106_PACKET).read_text() == run.packet(d["sites"]),
        "handoff",
    )
    print(
        len(rows),
        "Run 109 trials",
        Counter(r["review"]["gate"] for r in rows),
        len(manifest),
        "new keys",
        len(used),
        "lookup lots",
    )


def replay_selected(d):
    """Optional local replay. A clean CI checkout needs no live service or cache."""
    from unittest.mock import patch

    pins = b.read(growth.SOURCES)["native"]
    extra = {k: h for k, h in d["manifest"].items() if h != "404"}
    budget = run.Budget({**pins, **extra}, 0, None)
    for k, h in extra.items():
        content = run.CACHE / (h + ".png")
        if content.exists():
            budget.paths[k] = content
    with run.guarded(), patch.object(b.lidar, "load", budget.load):
        for site in d["sites"]:
            geom = sh.geometry.shape(site["map"]["base"])
            crs = b.core.local_crs(geom)
            road = site["access"]["point"]
            evidence = {}
            metrics = b.lidar.verify(
                geom, graded=b.graded_return, graded_within=geom, evidence=evidence
            )
            require(
                metrics["dem1a_sha256"] == site["dem"]
                and metrics["coverage_ratio"] == 1
                and [
                    metrics["relief_1a"],
                    metrics["return_msr"]["median"],
                    metrics["return_msr"]["p25"],
                    metrics["steep_msr"]["median"],
                    metrics["graded_3m"],
                    metrics["graded_5m"],
                ]
                == [
                    site["relief"],
                    site["median"],
                    site["p25"],
                    site["steep"],
                    *site["graded"],
                ],
                "native replay",
            )
            lift = bst.lift_line(
                b.core.to_metres(geom, crs),
                evidence["grid"],
                evidence["dst"],
                crs,
                road,
                fixed_base=site["station"],
            )
            require(bool(lift) == (not site["flag"]), "lift replay")
            if lift:
                trial = next(
                    r for r in d["rows"] if r["fingerprint"] == site["fingerprint"]
                )
                require(
                    lift[0] == trial["lift"]["metrics"]
                    and sh.equals_exact(
                        lift[1], sh.LineString(site["map"]["tbar"]), 1e-10
                    ),
                    "fit replay",
                )
            print(site["id"], "local DEM1A and lift replay OK")


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--native",
        action="store_true",
        help="replay lookup measurements from pinned local DEM1A tiles",
    )
    args = parser.parse_args()
    report = inputs.cached_payload(inputs.BACKLOG_106)
    check(report, inputs.cached_payload(inputs.LIFT_GROWTH))
    if args.native:
        replay_selected(report)
