"""Offline Run 116 reconciliation. No feature branch or network needed."""

import argparse
import json
import re

import numpy as np
import shapely as sh

import snowrecon_sapporo_fewlot_ops as run
from check_snowrecon_candidate_ops import check_route
from snowrecon_sapporo_fewlot_ops import inputs, require, ops, core


def check_case(item, features, targets, variant):
    m = item["metrics"]
    require(
        item["lane"] == m["lane"] == "pending_moj" and "moj2026_audit" in m["needs"],
        "audit hold",
    )
    require(len(set(item["lots"])) == item["lot_count"] <= 5, "lot count")
    pieces = [f for f in features if bool(f["properties"].get("variant")) == variant]
    props = [f["properties"] for f in pieces]
    parts = [
        sh.geometry.shape(f["geometry"])
        for f in pieces
        if f["properties"]["layer"] in ("base", "added")
    ]
    require([run.c.digest(g) for g in parts] == item["lots"], "AMX lot drift")
    g = sh.union_all(parts)
    require(
        abs(core.to_metres(g, core.local_crs(g)).area / 10000 - m["ha"]) < 1e-6, "area"
    )
    require(
        m["coverage_ratio"] == 1
        and m["relief_1a"] >= 150
        and m["steep"] < 100
        and m["road_m"] <= 1000
        and m["cat"]
        and m["floor"] == "pass"
        and m["floor_src"] == "G02-22",
        "gates",
    )
    natural = inputs.natural_pass(m)
    require(
        natural or min(m["graded_3m"], m["graded_5m"]) == m["graded"] >= 150, "return"
    )
    require(
        m["tbar"] == variant
        and m["needs"]
        == run.fringe.resume.needs(natural, variant, None, False) + ["moj2026_audit"],
        "minimal needs",
    )
    pitch = item["pitch"]
    for name in ("graded", "natural"):
        check_route(props, name, pitch[name])
    require(
        abs(pitch["m0_m"] - pitch["return_15_25_m"]) <= 0.5
        and abs(pitch["m0_m"] - pitch["replayed_single_3m"]) <= 0.5,
        "reference return",
    )
    l = item["lift"]
    profile = ops.lift.profile_metrics(
        l["length"], np.array(l["profile"]), np.array(l["sides"]), l["clear"]
    )
    require(
        all(l[k] == v for k, v in profile.items()) and bool(l["reason"]) != variant,
        "diagnostic",
    )
    (line,) = [
        sh.geometry.shape(f["geometry"])
        for f in pieces
        if f["properties"]["layer"] == "liftFit"
    ]
    require(
        line.hausdorff_distance(sh.LineString(l["line"])) < 1e-8
        and (not variant or g.covers(line)),
        "alignment",
    )
    cat = item["cat"]
    path = [
        f["geometry"]["coordinates"]
        for f in pieces
        if f["properties"].get("kind") == "trace"
    ]
    require(all(a[1] == b[0] for a, b in zip(path, path[1:])), "cat discontinuity")
    trace = core.to_metres(
        sh.LineString([x[0] for x in path] + [path[-1][1]]), core.local_crs(g)
    )
    table = ops.grade_table(
        np.r_[0, np.cumsum(np.linalg.norm(np.diff(trace.coords, axis=0), axis=1))],
        np.array(cat["heights"]),
    )
    for key in ("steps", "grades", "share_le25", "metres_by_band", "km"):
        require(np.allclose(table[key], cat[key]), "cat " + key)
    require(
        abs(table["steepest_30"]["degrees"] - cat["steepest_30"]["degrees"]) < 1e-6
        and table["review"] == cat["review"]
        and abs(table["km"] - m["cat_km"]) < 0.001,
        "cat trace",
    )
    a = item["access"]
    require(
        a["winter"] == run.book.winter(a["osm"])
        and abs(a["straight_m"] - m["road_m"]) < 0.01,
        "access",
    )
    require(
        set(item["view"]) == set(targets) and g.covers(sh.Point(item["observer"][:2])),
        "observer",
    )
    for f in pieces:
        if f["properties"]["layer"] != "ray":
            continue
        key = f["properties"]["target"]
        require(
            f["geometry"]["coordinates"]
            == [item["observer"][:2], targets[key]["point"][:2]],
            "sight line",
        )
        ray = item["view"][key]["dsm"]
        require(
            ray["clear"] == ("block" not in ray)
            and (ray["margin"] >= 4.99995 if ray["clear"] else ray["margin"] <= 5),
            "canopy",
        )
    return g


def validate(d):
    require(
        d["source"] == run.SOURCE
        and d["pins"] == run.PINS
        and d["lot_policy"]["pitch_max_lots"] == 9,
        "source",
    )
    require(tuple(r["hash"] for r in d["rows"]) == inputs.SAPPORO_HASHES, "lead census")
    require(
        len(d["manifest"]) <= 1500
        and d["peak_bytes"] <= run.LIMIT
        and d["amx_bytes"] <= 200_000_000,
        "disk",
    )
    require(
        d["header"] == 206
        and len(set(d["controls"])) == 3
        and all(d["manifest"][k] != "404" for k in d["controls"]),
        "preflight",
    )
    require(
        d["dsm"] == run.book.PIN and d["assumptions"] == run.capacity.rank.ASSUMPTIONS,
        "model drift",
    )
    for field in ("ranges", "amx", "manifest", "coarse", "rdcl"):
        require(
            all(
                h in (None, "404", "missing") or re.fullmatch("[0-9a-f]{64}", h)
                for h in d[field].values()
            ),
            "tile manifest",
        )
    for r in d["rows"]:
        features = json.loads(
            (run.OUT.with_suffix("") / (r["hash"] + ".geojson")).read_bytes()
        )["features"]
        check_case(r, features, d["targets"], False)
        require(len(r["trials"]) <= 30, "growth cap")
        choices = []
        for trial in r["trials"]:
            require(
                1 <= len(trial["added"]) <= 2
                and len(trial["added"]) + r["lot_count"] <= 5
                and trial["ha"] <= r["metrics"]["ha"] * 1.5,
                "growth limits",
            )
            if trial.get("gate") == "ok" and run.improves(r["metrics"], trial["needs"]):
                choices.append(trial)
        v = r["variant"]
        require(bool(choices) == bool(v), "fit selection")
        if v:
            best = min(
                choices,
                key=lambda t: (len(t["added"]), len(t["needs"]), t["ha"], t["added"]),
            )
            require(
                v["lots"] == r["lots"] + best["added"]
                and v["metrics"]["needs"] == best["needs"],
                "winner",
            )
            check_case(v, features, d["targets"], True)
        w = r["capacity"]
        for k in ("T0", "T1"):
            t = w[k]
            require(
                (t["days"] is None) == bool(t["reason"])
                and t["lasts"]
                == (None if t["days"] is None else t["days"] >= w["storm_days"]),
                "capacity",
            )
        require(
            abs(w["T0"]["ha"] - r["metrics"]["ha"]) < 1e-7
            and w["T1"]["ha"] <= w["T0"]["ha"] * 1.5,
            "tier area",
        )


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--source", action="store_true")
    d = inputs.cached_payload(inputs.SAPPORO_FEWLOT_OPS)
    validate(d)
    if parser.parse_args().source:
        _, prior = run.source()
        for row, seed in zip(d["rows"], prior["finds"]):
            require(
                row["lots"] == seed["lots"]
                and all(
                    row["metrics"][k] == seed[k]
                    for k in (
                        "dem1a_sha256",
                        "median",
                        "p25",
                        "relief_1a",
                        "steep",
                        "graded",
                        "road_m",
                        "needs",
                        "tbar",
                    )
                ),
                "Run 115",
            )
    print(
        len(d["rows"]),
        "leads",
        sum(len(r["trials"]) for r in d["rows"]),
        "trials",
        sum(bool(r["variant"]) for r in d["rows"]),
        "improved, pending MOJ",
    )
