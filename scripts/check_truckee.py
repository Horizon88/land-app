"""Allow only the Truckee/Elko public measurements and replay Nevada decisions."""

from collections import Counter
import json
import math
import re

import snowrecon_truckee as t
import snowrecon_sierra_evidence as evidence
from snowrecon_inputs import payload
from snowrecon_rich import distinct_pass_sites

TIERS = {"pass", "near", "discretion", "unverified"}
COUNTS = {"records", "private_proxy", "pairs", "routed"}
REASONS = {"public", "tribal", "road_relief", "supported_or_unknown", "short_return"}
REASONS.update("candidate_" + tier for tier in TIERS | {"fail"})


def require(ok):
    if not ok:
        raise ValueError("Unexpected Truckee public data")


def number(x):
    return type(x) in (int, float) and math.isfinite(x)


def counts(d, allowed):
    require(
        isinstance(d, dict) and set(d) <= allowed and all(type(n) is int and n >= 0 for n in d.values())
    )


def windows(fits, report, rows):
    totals = {"distinct_pass_sites", "passes", "new_pass_sites", "ambiguous_or_changed", "verified_members"}
    require(set(report) == totals | {"zones", "tiers", "source_sha256", "winter_access"})
    counts({k: report[k] for k in totals}, totals)
    require(report["winter_access"] == "unknown")
    sources = {"CA.zip", "NV.zip", "lifts.geojson", "tl_2025_us_aiannh.zip"}
    sources.update(f"tl_2025_{code}_roads.zip" for code in t.FIPS.values())
    require(set(report["source_sha256"]) == sources)
    require(all(re.fullmatch("[0-9a-f]{64}", v) for v in report["source_sha256"].values()))
    counts(report["tiers"], TIERS)
    require(report["tiers"] == dict(Counter(v["tier"] for v in rows)))
    require(report["passes"] == sum(r["passed"] for r in rows))
    require(report["distinct_pass_sites"] == distinct_pass_sites(rows))
    require(report["new_pass_sites"] == distinct_pass_sites([r for r in rows if not r["mapped_lifts"]]))
    require(set(fits) == set(t.WINDOWS) == set(report["zones"]))
    for name, bounds in t.WINDOWS.items():
        fit = fits[name]
        require(set(fit) == {"bounds", "lat", "lon", "n", "r2", "floor_m", "se_m"})
        require(fit["bounds"] == list(bounds) and all(number(x) for k, x in fit.items() if k != "bounds"))
        zone = report["zones"][name]
        require(set(zone) == {"tiers", "counts", "distinct_pass_sites"})
        selected = [r for r in rows if r["zone"] == name]
        counts(zone["tiers"], TIERS)
        require(zone["tiers"] == dict(Counter(r["tier"] for r in selected)))
        require(
            type(zone["distinct_pass_sites"]) is int
            and zone["distinct_pass_sites"] == distinct_pass_sites(selected)
        )
        require(
            set(zone["counts"]) <= ({"Elko"} if name.startswith("Elko") else {"Sierra", "Placer", "Nevada"})
        )
        for stats in zone["counts"].values():
            counts(stats, COUNTS | REASONS)
            require(COUNTS <= set(stats))


def public_terrain(v):
    measures = set(
        "public_vert_above_floor_m public_ski_ac_above_floor public_steep_max_run_m public_return_m public_return_from_above_floor_m cat_m tracked_m".split()
    )
    require(
        set(v)
        == measures
        | {"tier", "passed", "osv_status", "radius_m", "units", "excluded_wilderness", "wilderness_m"}
    )
    require(
        v["tier"] == "base-usfs"
        and v["passed"] is False
        and v["osv_status"] == "unknown"
        and v["radius_m"] == 3000
    )
    require(
        v["units"] in (["Humboldt National Forest"], ["Toiyabe National Forest"])
        and v["excluded_wilderness"] == []
    )
    require(v["wilderness_m"] is None or number(v["wilderness_m"]))
    require(all(number(v[k]) for k in measures))


def neighbor(r):
    measures = set(
        "shared_m vert_above_snowline_m ski_ac_above_floor n se_m private_days floor_m lat lon m2 drop road_m return_15_25_m".split()
    )
    require(all(number(r.get(k)) for k in measures))
    require(r.get("county") in {"Elko", "Washoe", "Carson City"})
    require(re.fullmatch(r"[0-9]{5,12}[A-Z]{0,2}", r["apn"]))
    require(type(r["steep_sustained"]) is bool and type(r["lift"]) is bool)
    for mode in ("cat", "tracked"):
        route = r[mode]
        require(type(route["feasible"]) is bool)
        require(
            set(route) == ({"feasible", "km", "round_trip_m_per_km"} if route["feasible"] else {"feasible"})
        )
        require(all(number(n) for k, n in route.items() if k != "feasible"))
    replay = evidence.decision(r)
    require(
        set(r) == measures | {"county", "apn", "steep_sustained", "lift", "cat", "tracked"} | set(replay)
    )
    require(all(r[k] == v for k, v in replay.items()))


def privacy(folder):
    require(
        {p.name for p in folder.iterdir()}
        == {"fits.json", "report.json", "plots.json", "evidence.json", "deck.js", "fits.md", "README.md"}
    )

    def read(name):
        return json.loads((folder / (name + ".json")).read_bytes())

    plots = read("plots")
    require(set(plots) == {"rows", "_inputs"})
    rows = payload(t.PRODUCT, plots)["rows"]
    t.validate(rows)
    windows(read("fits"), read("report"), rows)
    data = read("evidence")
    bases = {r["snowrecon_id"]: r for r in evidence.bases()}
    require(set(data) == set(bases))
    for key, b in bases.items():
        v = dict(data[key])
        public_terrain(v.pop("base_usfs"))
        counts(v.pop("excluded"), {"public", "tribal", "ambiguous", "overlap_or_incomplete"})
        neighbors = v.pop("also_in")
        require(isinstance(neighbors, list))
        for r in neighbors:
            neighbor(r)
        require(
            v
            == dict(
                zone=b["area"].split(" · ")[0],
                parcel=b["parcel"],
                active_field="private_days",
                private_days=b["private_days"],
                threshold_days=t.CFG["capacity_target_days"],
                resort_control=b.get("resort_control", False),
                **evidence.decision(b),
            )
        )
    print("Checked Truckee and north Elko", len(rows), "plots and", len(data), "Nevada controls")
