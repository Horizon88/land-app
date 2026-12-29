"""Recompute order and budgets offline, check assembly evidence and packet."""

import hashlib
import re
from collections import Counter
import shapely as sh
import snowrecon_ashibetsu_g02_22 as a
from snowrecon_ashibetsu_g02_22 import inputs, require, b, bst, c, resume, plan


def check_plan(d):
    source = a.census()
    rows = d["order"]
    require(
        Counter(x["town"] for x in rows) == d["census"] and len(rows) == len(source),
        "census",
    )
    for x in rows:
        original = source[x["code"]]
        require(original.items() <= x.items(), "priority source")
        original.update(relief_5a=x["relief_5a"], dem=x["dem"])
    greedy, baseline, windows = a.schedule(source)
    require(
        sum(r["selected"] for r in baseline) == d["baseline"] < d["measured"], "yield"
    )
    keys = set()
    selected = []
    for row, expected in zip(rows, greedy):
        require(expected.items() <= row.items(), "greedy order")
        code = row["code"]
        require(row["keys"] == [list(k) for k in sorted(windows[code])], "halo keys")
        require(row["gate"] == ("measured" if row["selected"] else "limit"), "limit")
        if row["selected"]:
            selected.append(code)
            keys.update(windows[code])
    require(
        len(selected) == d["measured"]
        and len(keys) == d["planned"] <= d["tiles"] <= a.CAPS[1],
        "tile cap",
    )
    require(
        {f"17/{x}/{y}" for x, y in keys} <= set(d["native"])
        and len(d["native"]) <= d["tiles"],
        "native keys",
    )
    require(
        d["missing_z17"] == sorted(k for k, v in d["native"].items() if v == "404"),
        "missing tiles",
    )
    for table, z in [(d["native"], 17), (d["road_tiles"], 16)]:
        require(
            all(
                re.fullmatch(rf"{z}/[0-9]+/[0-9]+", k)
                and re.fullmatch(r"[0-9a-f]{64}|404", v)
                for k, v in table.items()
            ),
            "tile evidence",
        )
    require(d["peak_bytes"] <= 400 * a.MB and d["cache_bytes"] <= 300 * a.MB, "cache")
    require(0 <= d["slots"] <= a.CAPS[0], "MSR cap")
    return selected


def sites(d, trials):
    used, hashes = a.claimed() if d["sites"] else (set(), set())
    found = {r["outline"]: r for r in trials if r["gate"] == "find"}
    require(d["sites"] == sorted(d["sites"], key=resume.rank_key), "rank")
    for site in d["sites"]:
        t = d["towns"][site["town"]]
        row = found.pop(site["fingerprint"])
        require(
            t["registry"] and site["lane"] == "verify-doyu" and not site["miss"],
            "registry",
        )
        require(
            site["needs"]
            == resume.needs(site["natural"], not site["flag"], None, True),
            "needs",
        )
        require(
            site["snow"][a.SOURCE]["verdict"] == "pass"
            and site["ha"] >= 3
            and site["relief"] >= 150,
            "base",
        )
        require(
            site["road_m"] == site["access"]["distance_m"] <= 1000
            and site["cat_max_deg"] <= 25,
            "access",
        )
        require(
            row["coverage_ratio"] == 1
            and row["dem1a_sha256"] == site["dem"]
            and site["steep"] < 100,
            "DEM1A",
        )
        require(
            site["natural"] == inputs.natural_pass(row)
            and (site["natural"] or min(site["graded"]) >= 150),
            "return",
        )
        require(
            site["kokuyu_pct"] == site["hoan_pct"] == 0
            and site["permit"] in ("light", "standard"),
            "land",
        )
        audit = site["audit"]
        require(
            audit["sha256"] == t["xml"]
            and audit["status"] in inputs.PASSING
            and not audit["errors"]
            and not audit["fixes"],
            "audit",
        )
        lots = site["map"]["parcels"]
        refs = bst.parcel_keys(site["town"], lots)
        shapes = [sh.geometry.shape(p["geometry"]) for p in lots]
        ids = [c.digest(g) for g in shapes]
        require(
            len(refs) == len(set(ids)) == audit["parcels"]
            and ids == audit["hashes"]
            and c.digest(sh.union_all(shapes)) == row["outline"],
            "whole parcels",
        )
        require(not used & refs and not hashes.intersection(ids), "shared lot")
        used.update(refs)
        hashes.update(ids)
    require(
        not found
        and a.packet(d["sites"]) == (inputs.ROOT / inputs.ASHIBETSU_PACKET).read_text(),
        "packet",
    )


def check(d):
    selected = check_plan(d)
    require(d["status"] in {"archive_pending", "complete"}, "status")
    pending = d["status"] == "archive_pending"
    if pending:
        require(not d["sites"] and not d["slots"], "pending results")
    trials = []
    for name, t in d["towns"].items():
        if pending:
            require(
                not t["trials"] and "xml" not in t and "inventory" not in t,
                "pending lots",
            )
        key = "expected_xml" if pending else "xml"
        require(t["registry"] and t[key] in resume.preview.audit.MANIFEST, "archive")
        require(t["funnel"] == a.summarize(t), "funnel")
        require(t["codes"] == [r["code"] for r in t["cells"]], "survey sequence")
        for cell in t["cells"]:
            native = cell["native"]
            keys = plan.keys(plan.halo(cell["code"]))
            if all(d["native"][f"17/{x}/{y}"] == "404" for x, y in keys):
                digest = hashlib.sha256()
                for x, y in sorted(keys, key=lambda pair: pair[::-1]):
                    digest.update(f"17/{x}/{y}:404".encode())
                require(
                    native["sha256"] == digest.hexdigest()
                    and native["ratio"] == 0
                    and native["gate"] == "no data"
                    and native["relief_m"] is None
                    and native["voids"]["count"] == 1
                    and "bounds" not in native["voids"],
                    "void survey",
                )
            require(
                0 <= native["ratio"] <= 1
                and re.fullmatch("[a-f0-9]{64}", native["sha256"]),
                "survey evidence",
            )
        trials.extend(t["trials"])
    require(
        selected
        == [x for n in a.TOWNS if n in d["towns"] for x in d["towns"][n]["codes"]],
        "missing survey",
    )
    require(
        all(r["gate"] not in ("verified", "passed", "discretion") for r in trials),
        "promotion",
    )
    sites(d, trials)
    print(
        "Ashibetsu",
        d["status"],
        d["census"],
        "measured",
        d["measured"],
        "baseline",
        d["baseline"],
        "tiles",
        d["tiles"],
        "slots",
        d["slots"],
        a.funnel(trials),
    )


if __name__ == "__main__":
    check(inputs.cached_payload(inputs.ASHIBETSU))
