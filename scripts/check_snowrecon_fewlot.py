"""Offline check of the few-lot graph, ordered census and hand-off evidence."""

import re
import snowrecon_fewlot as run
from snowrecon_fewlot import inputs, b, sh, c, require
from check_snowrecon_cache_complete import view_check


def verify_site(s, row, prior):
    ps = s["map"]["parcels"]
    audit = s["audit"]
    require(s["lot_count"] == len(ps) == row["lot_count"] <= 3, "pitch size")
    require(
        s["town"] == row["town"]
        and sorted(c.digest(sh.geometry.shape(p["geometry"])) for p in ps) == row["lots"],
        "site lots",
    )
    town = prior["towns"][s["town"]]
    require(town["registry"] == (s["lane"] == "verify-doyu"), "lane")
    require(
        audit["status"] in inputs.PASSING
        and not audit["fixes"]
        and not audit["errors"]
        and audit["sha256"] == town["sha256"]
        and audit["parcels"] == len(ps),
        "audit",
    )
    require(
        s["hoan_pct"] == s["kokuyu_pct"] == 0
        and s["snow"]["G02-22"]["verdict"] == "pass"
        and s["cat_max_deg"] <= 25
        and s["steep"] < 100
        and s["road_m"] <= 1000
        and row["cat"],
        "gates",
    )
    require(
        row["coverage_ratio"] == 1
        and s["view"] == row["view"]
        and bool(s["miss"]) == (row["gate"] == "discretion"),
        "site evidence",
    )
    require(
        row["tbar"] == (not s["flag"]) and s["map"]["cat"] and (s["flag"] or s["map"]["tbar"]), "lift"
    )
    require(
        s["needs"] == run.fringe.resume.needs(s["natural"], not s["flag"], s["miss"], town["registry"]),
        "needs",
    )
    require(s["dem"] == row["dem1a_sha256"] and s["permit"] in ("standard", "light"), "basis")
    require([c.digest(sh.geometry.shape(p["geometry"])) for p in ps] == audit["hashes"], "parcel audit")


def validate(d):
    prior = inputs.cached_payload(inputs.VIEW_FIRST)
    clear = {r["fingerprint"] for r in prior["rows"] if r["gate"] == "dem1a_pending"}
    parents, banned = run.scope(prior, clear)
    require(
        d["sources"] == {k: list(v) for k, v in run.PINS.items()} and d["parents"] == sorted(parents),
        "scope",
    )
    require(
        d["archives"] == {n: v["sha256"] for n, v in prior["towns"].items()}
        and len(d["archives"]) == 13,
        "archives",
    )
    parcels = d["parcels"]
    edges = d["edges"]
    require(edges.keys() == parcels.keys() and not banned.intersection(parcels), "excluded")
    require(set(parcels) == {i for src in parents.values() for i in src["lots"]}, "parent coverage")
    geoms = {}
    for k, p in parcels.items():
        require(
            set(p) == {"geometry", "所在", "地番", "parent"} and p["所在"] and p["地番"], "lot fields"
        )
        g = sh.geometry.shape(p["geometry"])
        require(k == c.digest(g) and k in parents[p["parent"]]["lots"], "whole lot")
        geoms[k] = g
        require(
            edges[k] == sorted(set(edges[k]))
            and all(i != k and k in edges[i] and parcels[i]["parent"] == p["parent"] for i in edges[k]),
            "edges",
        )
    rows = d["rows"]
    require(rows == sorted(rows, key=run.priority) and run.counts(rows) == d["census"], "ordered census")
    expected = {}
    for group in run.connected(parcels, edges):
        g = sh.union_all([geoms[k] for k in group])
        area = b.core.to_metres(g, b.core.local_crs(g)).area
        if area >= 30000:
            expected[group] = area / 10000
    require(
        {tuple(r["lots"]) for r in rows if r["lot_count"] <= 3} == expected.keys()
        and len(rows) == len({tuple(r["lots"]) for r in rows}),
        "enumeration",
    )
    cores = [tuple(r["lots"]) for r in rows if r["lot_count"] == 3 and run.best(r) >= 130]
    if any(r["gate"] in ("find", "discretion") and r["lot_count"] <= 3 for r in rows):
        cores = []
    for k in (4, 5):
        cores = run.grow(cores, edges)
        require(cores == sorted(tuple(r["lots"]) for r in rows if r["lot_count"] == k), "backup scope")
    winners = {}
    used = set()
    for r in rows:
        group = tuple(r["lots"])
        require(len(group) == r["lot_count"] and 1 <= len(group) <= 5, "size")
        source = parents[r["parent"]]
        require(
            all(parcels[k]["parent"] == r["parent"] for k in group)
            and all(source[k] == r[k] for k in ("town", "margin_cm", "km"))
            and r["clear"] == source.get("view", source)["clear"],
            "priority",
        )
        if len(group) <= 3:
            require(abs(expected[group] - r["ha"]) < 1e-8, "area")
        gate = (
            "coarse_void"
            if r["coarse_m"] is None
            else (
                "coarse_relief"
                if r["coarse_m"] < 150
                else "coarse_road" if r["near_m"] is None or r["near_m"] > 1500 else None
            )
        )
        if gate:
            require(r["gate"] == gate and "slots" not in r, "prefilter")
            continue
        require(
            r["outline"] == c.digest(sh.union_all([geoms[i] for i in group])) and 0 <= r["slots"] <= 3,
            "tested footprint",
        )
        if r["gate"] == "pending":
            require("missing" in r, "pending")
            continue
        require(
            r["slots"] > 0
            and r["gate"]
            in set(run.bst.GATES)
            | {
                "geometry",
                "blocked",
                "shared_lot",
                "audit_hold",
                "find",
                "discretion",
                "repeat",
                "not_uphill",
            },
            "verdict",
        )
        if "coverage_ratio" in r:
            view_check(r["view"], set(prior["targets"]))
            require(
                0 <= r["coverage_ratio"] <= 1 and re.fullmatch("[a-f0-9]{64}", r["dem1a_sha256"]),
                "surface",
            )
        if "median" in r:
            require(r["coverage_ratio"] == 1 and 0 <= r["p25"] <= r["median"] and "masks" in r, "return")
        if r["gate"] in ("find", "discretion"):
            require(not used.intersection(group), "shared")
            used.update(group)
            winners[r["outline"]] = r
    require(
        d["slots"] == sum(r.get("slots", 0) for r in rows) <= run.SLOTS
        and len(d["manifest"]) <= run.CAP
        and 0 <= d["peak_bytes"] <= run.view.LIMIT,
        "budget",
    )
    for key, pin in d["manifest"].items():
        require(
            re.fullmatch(r"17/\d+/\d+", key)
            and (
                pin == dict(status=404, sha256=None, bytes=0)
                or (
                    pin["status"] == 200
                    and pin["bytes"] > 0
                    and re.fullmatch("[a-f0-9]{64}", pin["sha256"])
                )
            ),
            "tile",
        )
    for k, pin in d["coarse"].items():
        require(
            re.fullmatch(r"1[45]-\d+-\d+\.png", k)
            and (pin == "missing" or re.fullmatch("[a-f0-9]{64}", pin)),
            "coarse pin",
        )
    require(
        d["sites"] == sorted(d["sites"], key=run.rank)
        and sorted(winners) == sorted(s["fingerprint"] for s in d["sites"]),
        "rank",
    )
    for s in d["sites"]:
        verify_site(s, winners[s["fingerprint"]], prior)


def main():
    d = inputs.cached_payload(inputs.FEWLOT)
    validate(d)
    require((inputs.ROOT / inputs.FEWLOT_PACKET).read_text() == run.packet(d["sites"]), "CSV")
    print("Run 112 checked", d["census"], len(d["sites"]), "audited finds")


if __name__ == "__main__":
    main()
