"""Verify Run 108 from committed evidence, without archives or network access."""

from collections import Counter
import re

import snowrecon_backlog_105 as run
from snowrecon_backlog_105 import inputs, old, require
from check_snowrecon_cache_complete import view_check


def sha(value):
    return isinstance(value, str) and re.fullmatch("[a-f0-9]{64}", value)


def validate(data):
    src = run.pending()
    prior = inputs.cached_payload(inputs.VIEW_FIRST)
    cap = data["cap"]
    require(cap in (4000, 1500) and 0 <= data["peak_bytes"] <= run.LIMIT, "budget")
    queue = run.ordered(src, cap)
    require(len(src) == len(data["rows"]) == 90 and data["order"] == queue, "queue")
    manifest = data["manifest"]
    keys = run.controls(queue, src)
    require(data["preflight"] == keys and len(keys) == 3, "controls")
    require(set(keys) <= manifest.keys() and len(manifest) <= cap, "manifest size")
    for k, t in manifest.items():
        require(
            (t["status"] == 200 and sha(t["sha256"]) and t["bytes"] > 0)
            or t == dict(status=404, sha256=None, bytes=0),
            "native pin " + k,
        )
    require(data["cache_bytes"] == sum(t["bytes"] for t in manifest.values()), "cache accounting")
    for k, h in data["coarse"].items():
        require(re.fullmatch(r"1[45]-\d+-\d+\.png", k) and (h == "missing" or sha(h)), "coarse pin")
    # Run 100's hypothetical cumulative union includes unresolved lots.
    # Rebuild the actual charged prefix, observing archive and town holds.
    charged = set(keys)
    stopped = set()
    absent = {k for k, t in manifest.items() if t["status"] == 404}
    for item in queue[:30] if cap == 1500 else queue:
        r = src[item["code"]]
        if r.get("lot_delta") or r["town"] in stopped:
            continue
        footprint = set(r["missing"])
        if len(charged | footprint) > cap:
            break
        charged.update(footprint)
        if footprint & absent:
            stopped.add(r["town"])
    first = charged.copy()
    for r in data["rows"]:
        requested = data["route_requests"].get(r["fingerprint"])
        if not requested:
            continue
        require(
            r.get("measurement", {}).get("trims")
            and requested == sorted(set(requested))
            and not first.intersection(requested)
            and all(re.fullmatch(r"17/\d+/\d+", k) for k in requested),
            "route request",
        )
        if r["town"] not in stopped and len(charged.union(requested)) <= cap:
            charged.update(requested)
            if absent.intersection(requested):
                stopped.add(r["town"])
    require(data["route_requests"].keys() <= src.keys(), "route scope")
    require(charged == manifest.keys(), "charged prefix")
    known = (charged - absent) | set(prior["native"])
    measured = 0
    for item, r in zip(queue, data["rows"]):
        k = item["code"]
        original = src[k]
        require(
            r["order"] == item["index"]
            and r["fingerprint"] == k
            and all(r[a] == original[a] for a in ("town", "group")),
            "identity",
        )
        require(r["lot_hold"] == bool(original.get("lot_delta")), "archive hold")
        missing = [x for x in original["missing"] if x not in charged]
        void = [x for x in original["missing"] if x in absent]
        require(r["missing"] == missing and r["no_data"] == void, "remaining keys")
        if missing or void:
            require(
                r["gate"] == ("no_dem1a_coverage" if void else "dem1a_pending")
                and not {"view", "measurement", "outline", "extra_missing"}.intersection(r),
                "pending waiver",
            )
            continue
        measured += 1
        require(not r["lot_hold"] and "measurement" in r and "view" in r, "incomplete measurement")
        m = r["measurement"]
        require(sha(m["dem1a_sha256"]) and 0 <= m["coverage_ratio"] <= 1, "measurement pin")
        require(run.sh.geometry.shape(r["outline"]).is_valid, "outline")
        view_check(r["view"], set(prior["targets"]))
        extra = r.get("extra_missing", [])
        require(
            extra == sorted(set(extra))
            and not known.intersection(extra)
            and all(re.fullmatch(r"17/\d+/\d+", v) for v in extra),
            "trim keys",
        )
        gate = m["trims"][-1]["gate"] if m["trims"] else m["gate"]
        if gate == "limit" and extra:
            gate = "dem1a_pending"
        require(
            gate == r["gate"] and gate != "limit" and (gate != "dem1a_pending" or extra), "stop gate"
        )
    require(measured <= data["slots"], "slot count")
    winners = {r["fingerprint"]: r for r in data["rows"] if r["gate"] in ("find", "discretion")}
    require(
        len(winners) == len(data["sites"]) and set(winners) == {s["parent"] for s in data["sites"]},
        "find reconciliation",
    )
    used, hashes = run.view.claimed()
    for site in data["sites"]:
        row = winners[site["parent"]]
        trial = row["measurement"]["trims"][-1]
        town = prior["towns"][row["town"]]
        require(
            site["town"] == row["town"]
            and site["id"] == "R108-" + site["fingerprint"][:12]
            and site["map_link"] == "index.html?plot=" + site["id"] + "#snowrecon-backlog-105",
            "plot identity",
        )
        view_check(site["view"], set(prior["targets"]))
        require(
            site["audit"]["status"] in inputs.PASSING
            and not site["audit"]["errors"]
            and not site["audit"]["fixes"]
            and site["audit"]["sha256"] == town["sha256"],
            "audit",
        )
        lots = site["map"]["parcels"]
        geometries = [run.sh.geometry.shape(p["geometry"]) for p in lots]
        refs = old.bst.parcel_keys(site["town"], lots)
        ids = {run.c.digest(g) for g in geometries}
        require(
            len(ids) == len(refs) == len(lots) == site["audit"]["parcels"]
            and not (refs & used or ids & hashes)
            and ids <= set(src[site["parent"]]["lots"]),
            "lot membership",
        )
        require(
            all(p["所在"] and p["地番"] for p in lots)
            and [run.fringe.resume.preview.audit.digest(g) for g in geometries]
            == site["audit"]["hashes"],
            "archive lots",
        )
        used.update(refs)
        hashes.update(ids)
        union = run.sh.union_all(geometries)
        require(
            run.c.digest(union) == site["fingerprint"] == trial["outline"]
            and union.equals(run.sh.geometry.shape(site["map"]["base"])),
            "plot shape",
        )
        require(
            site["ha"] >= 3
            and site["kokuyu_pct"] == site["hoan_pct"] == 0
            and site["permit"] in ("standard", "light"),
            "land",
        )
        require(
            site["road_m"] == site["access"]["distance_m"] <= 1000
            and (site["road_src"] == "osm" or run.b.scan.public_rdcl(site["access"])),
            "access",
        )
        require(
            trial["cat"]
            and site["cat_max_deg"] <= 25
            and site["map"]["cat"]
            and site["steep"] < 100
            and trial["tbar"] == (not site["flag"]),
            "routes",
        )
        require(
            site["snow"]["G02-22"]["verdict"] == trial["floor"] == "pass"
            and site["cell"] == trial["base_cell"],
            "snow",
        )
        require(
            (site["lane"] == "verify-doyu") == town["registry"]
            and site["needs"]
            == run.fringe.resume.needs(
                site["natural"], not site["flag"], site["miss"], town["registry"]
            ),
            "needs",
        )
        require(
            trial["coverage_ratio"] == 1
            and trial["dem1a_sha256"] == site["dem"]
            and [trial[k] for k in ("relief_1a", "median", "p25", "steep", "graded_3m", "graded_5m")]
            == [site["relief"], site["median"], site["p25"], site["steep"], *site["graded"]],
            "trim",
        )
        require(
            site["flag"] == (site["reason"] != "fits") and (site["flag"] or site["map"]["tbar"]), "lift"
        )
        require(
            abs(run.b.core.to_metres(union, run.b.core.local_crs(union)).area / 10000 - site["ha"])
            < 1e-8,
            "plot area",
        )
        for source, observed in site["snow"].items():
            fit = run.b.read("data/snowrecon_snowline.json")[run.b.climate.region_key(source)][
                "Shiribeshi"
            ]
            require(
                observed["verdict"]
                == run.b.climate.verdict(observed["cm"], fit["mesh_cm_star"], fit["mesh_se_cm"]),
                "snow normal",
            )
        metrics = dict(trial, return_mode="natural" if site["natural"] else "graded")
        discretion = run.fringe.resume.discretion
        decision = discretion.review(
            discretion.terrain(metrics),
            floor="pass",
            other_gates=not town["registry"] and not site["flag"],
        )
        if site["miss"]:
            require(
                site["tier"] == row["gate"] == "discretion"
                and decision == dict(tier="discretion", misses=[site["miss"]]),
                "discretion",
            )
            continue
        require(
            not decision
            and row["gate"] == "find"
            and site["tier"] == "conditional"
            and site["relief"] >= 150
            and site["natural"] == inputs.natural_pass(trial)
            and (site["natural"] or min(site["graded"]) >= 150),
            "return",
        )


def main():
    data = inputs.cached_payload(inputs.BACKLOG_105)
    validate(data)
    require(old.packet(data["sites"]) == (inputs.ROOT / inputs.BACKLOG_105_PACKET).read_text(), "packet")
    print(
        "Run 108",
        len(data["manifest"]),
        "keys",
        Counter(r["gate"] for r in data["rows"]),
        len(data["sites"]),
        "finds",
    )


if __name__ == "__main__":
    main()
