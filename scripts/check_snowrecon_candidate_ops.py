"""Validate Run 107 without a terrain cache or access to feature branches."""

from collections import Counter
import json
import math

import numpy as np
import shapely as sh

import snowrecon_candidate_ops as ops
from snowrecon_candidate_ops import inputs, require, rl


def check_route(features, name, summary):
    strips = [p for p in features if p.get("route") == name]
    if summary is None:
        require(not strips, "unexpected route")
        return
    require(strips, "missing pitch strips")
    longest = span = 0
    bands = np.zeros(5)
    for p in strips:
        require(0 <= p["band"] < 5 and 0 < p["length"] <= 10 and p["drop"] >= 0, "pitch segment")
        bands[p["band"]] += p["drop"]
        span = span + p["drop"] if p["band"] == 2 else 0
        longest = max(longest, span)
    require(
        abs(bands.sum() - summary["vertical"]) < 0.05
        and abs(longest - summary["longest"]) < 0.05
        and np.allclose(100 * bands / bands.sum(), summary["percent"], atol=0.06),
        "strip totals",
    )


def check_site(site, row, cap, fc):
    require(
        site["source"] == row["product"]
        and site["town"] == row["town"]
        and site["fingerprint"] == row["fingerprint"] == cap["fingerprint"],
        "source",
    )
    require(site["tiers"] == cap["tiers"][:3] and site["archive"] == cap["sha256"], "capacity")
    require(site["snow"] == row["snow"] and site["access"]["winter"] == "unverified", "weather")
    require(
        site["cat_feasible"] is True and site["share_le25"] == 1 and site["cat_max_deg"] <= 25,
        "original feasibility",
    )
    if row["product"] != inputs.WHOLELOT:
        require(
            all(
                site[k] == row[k]
                for k in (
                    "needs",
                    "lane",
                    "miss",
                    "natural",
                    "median",
                    "p25",
                    "graded",
                    "cat_km",
                    "cat_max_deg",
                    "share_le25",
                )
            ),
            "recorded gates",
        )
        require(site["lift"]["recorded"] == row["reason"], "lift verdict")
    else:
        require(
            site["median"] == row["values"]["median"]
            and site["p25"] == row["values"]["p25"]
            and site["miss"] == row["misses"][0]
            and site["lift"]["recorded"] == "fits",
            "base 33",
        )
    features = fc["features"]
    props = [f["properties"] for f in features]
    require(
        {p["layer"] for p in props} == {"parcel", "returnPitch", "liftFit", "liftGap", "cat"}
        and all(p["source"] == site["surface"] for p in props),
        "layer labels",
    )
    lots = [f for f in features if f["properties"]["layer"] == "parcel"]
    hashes = sorted(rl.digest(sh.geometry.shape(f["geometry"])) for f in lots)
    require(
        hashes == sorted(row["audit"]["hashes"]) == site["lots"]
        and all(f["properties"]["hash"] == rl.digest(sh.geometry.shape(f["geometry"])) for f in lots),
        "parcel drift",
    )
    base = sh.geometry.shape(
        row["geometry"] if row["product"] == inputs.WHOLELOT else row["map"]["base"]
    )
    require(
        site["base_keys"] == ops.view.keys(base) and site["expected"] == ops.expected(row),
        "base surface",
    )
    r = site["routes"]
    for name in ("graded", "natural"):
        check_route(props, name, r[name])
    (patch,) = [p for p in props if p.get("route") == "M0"]
    require(patch["span_m"] == r["m0_m"], "M0 map")
    l = site["lift"]
    require(
        Counter(why or "fits" for a, b, why in l["pairs"]) == l["counts"]
        and all(0 <= a < len(l["endpoints"]) and 0 <= b < len(l["endpoints"]) for a, b, _ in l["pairs"]),
        "lift profiles",
    )
    require((l["recorded"] == "clearance") == bool(l["gap"]), "gap")
    if l["gap"]:
        require(l["gap"]["archive"] == site["archive"], "gap archive")
        require(
            {p["fingerprint"] for p in props if p.get("kind") == "adjacent"}
            == {x["fingerprint"] for x in l["gap"]["lots"]},
            "gap lots",
        )
    c = site["cat"]
    trace = [f for f in features if f["properties"].get("kind") == "trace"]
    path = [f["geometry"]["coordinates"][0] for f in trace] + [trace[-1]["geometry"]["coordinates"][1]]
    require(
        all(f["geometry"]["coordinates"] == path[i : i + 2] for i, f in enumerate(trace)),
        "cat continuity",
    )
    if row["product"] != inputs.WHOLELOT:
        require(path == row["map"]["cat"], "cat route drift")
    crs = ops.core.local_crs(base)
    window = ops.bst.cat_window(path[0], path[-1], crs)
    require(site["window_keys"] == ops.view.keys(window), "cat window")
    keys = set(site["base_keys"] + site["window_keys"])
    require(
        set(site["pins"]) <= keys and site["missing"] == sorted(keys - site["pins"].keys()),
        "missing tile list",
    )
    if site["status"] == "reproduced":
        require(
            not site["missing"]
            and site["actual"] == site["expected"]
            and site["surface"] == site["basis"] == c["basis"] == "DEM1A",
            "native surface",
        )
        require(
            abs(r["m0_m"] - r["replayed_single_3m"]) <= 0.5
            and abs(r["m0_m"] - r["return_15_25_m"]) <= 0.5,
            "M0 equality",
        )
        require(l["recorded"] == l["search"] == (l["line"]["reason"] or "fits"), "lift replay")
    else:
        require(
            site["status"] == "dem1a_pending"
            and site["missing"]
            and site["surface"] == "DEM5A display"
            and r["replayed_single_3m"] is None
            and site["basis"] != "DEM1A"
            and c["basis"] != "DEM1A",
            "backup",
        )
    local = ops.core.to_metres(sh.LineString(path), crs)
    chain = np.r_[0, np.cumsum(np.linalg.norm(np.diff(np.array(local.coords), axis=0), axis=1))]
    rec = ops.grade_table(chain, np.array(c["heights"]))
    require(
        c["review"] is rec["review"]
        and all(
            np.allclose(c[k], v, rtol=1e-8, atol=1e-7)
            for k, v in rec.items()
            if k not in ("steepest_30", "review")
        )
        and all(
            math.isclose(c["steepest_30"][k], v, rel_tol=1e-8, abs_tol=1e-7)
            for k, v in rec["steepest_30"].items()
        )
        and c["grades"] == [f["properties"]["degrees"] for f in trace],
        "cat grades",
    )
    lap = site["lap"]
    low = ops.core.to_metres(sh.Point(site["low"]), crs)
    vertical = site["median"] if site["natural"] else min(site["graded"])
    require(
        lap["vertical"] == vertical
        and lap["first_km"] == site["cat_km"]
        and abs(c["km"] - lap["first_km"]) < 0.001
        and math.isclose(lap["approach_km"], local.project(low) / 1000, abs_tol=1e-8)
        and math.isclose(lap["offset_m"], low.distance(local))
        and math.isclose(lap["repeat_km"] + lap["approach_km"], c["km"])
        and math.isclose(lap["km_per_100m"], 100 * lap["repeat_km"] / vertical),
        "lap",
    )


def main():
    d = inputs.cached_payload(inputs.CANDIDATE_OPS)
    require(list(d["sites"]) == list(ops.IDS) and d["references"] == ops.PINS, "scope")
    require(0 <= d["peak_bytes"] <= ops.LIMIT, "scratch")
    require(
        {p.name for p in ops.OUT.with_suffix("").iterdir()} == {pid + ".geojson" for pid in ops.IDS},
        "file list",
    )
    sources = ops.capacity.sources()
    caps = inputs.cached_payload(inputs.CAPACITY_NEW_SITES)["sites"]
    for pid, site in d["sites"].items():
        fc = json.loads((ops.OUT.with_suffix("") / (pid + ".geojson")).read_text())
        check_site(site, sources[pid], caps[pid], fc)
    print("Run 107", dict(Counter(s["surface"] for s in d["sites"].values())), "seven dossiers verified")


if __name__ == "__main__":
    main()
