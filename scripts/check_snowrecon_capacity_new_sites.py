"""Offline invariants for the Run 103 sensitivity report."""

import json
from pathlib import Path

from snowrecon_capacity_new_sites import (
    MOJ,
    cap,
    digest,
    inputs,
    offline,
    rank,
    require,
    sh,
    sources,
)


def validate(report):
    original = sources()
    require(report["sites"].keys() == original.keys(), "site census")
    require(report["assumptions"] == rank.ASSUMPTIONS, "V2 assumptions")
    pins = {Path(p["url"]).name: p["sha256"] for p in json.loads((inputs.ROOT / MOJ).read_bytes())}
    lifts = json.loads((inputs.ROOT / inputs.DECISION_PROOF).read_bytes())["lifts"]
    areas = dict(cap.deck.lift_areas())
    for pid, site in report["sites"].items():
        ref = original[pid]
        for field in ("town", "lane", "needs", "fingerprint"):
            require(site[field] == ref[field], pid + " " + field)
        require(site["source"] == ref["product"], "source")
        require(site["sha256"] == pins[site["archive"]], "archive pin")
        rows = site["tiers"]
        require(len(rows) == (1 if site["archive_pending"] else 4), "tier count")
        base = {digest(sh.geometry.shape(p["geometry"])) for p in ref["map"]["parcels"]}
        previous = base
        ledger = {h: role for h, role, _ in rows[-1]["lots"]}
        for tier, row in enumerate(rows):
            previous = cap.validate_record(row, tier, previous, base, ledger)
            if not tier or (tier < 3 and ref["lane"] == "verify-doyu"):
                require(previous == base, "base or registry hold")
            if previous != base:
                require(row["check"] in ("return-check pending (DEM1A)", "DEM1A replay"), "return label")
                if row["check"].startswith("return"):
                    require(row.get("reason"), "missing reason")
                if row["check"] == "DEM1A replay":
                    require(
                        row["native_sha256"] and row["msr"]["steep_msr"]["median"] < 100, "native proof"
                    )
                    if ref["natural"]:
                        require(cap.b.lidar.natural_pass(row["msr"]["return_msr"]), "native return")
            require(row["km"] == cap.deck.proximity(row["center"], lifts, areas), "lift distances")
            require(row["storm_days"] == rows[0]["storm_days"], "storm interval")
            require((row["capacity_days"] is None) == ("capacity_pending" in row), "unknown estimate")
        if "capacity_days" in ref:
            require(rows[0]["capacity_days"] == ref["capacity_days"], "stamped capacity")
        if "view_targets" in ref:
            require(rows[0]["view_targets"] == ref["view_targets"], "stamped view")


def main():
    with offline():
        report = inputs.cached_payload(inputs.CAPACITY_NEW_SITES)
        validate(report)
    print("Run 103 checked", len(report["sites"]), "sites, nested tiers, reach, views and V2 estimates")


if __name__ == "__main__":
    main()
