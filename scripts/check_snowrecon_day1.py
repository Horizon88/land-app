"""Offline reconciliation of the queue, transfer evidence, forest aggregates and packet."""

import json
import math
from collections import Counter

import snowrecon_day1 as run
import snowrecon_stale as stale
from snowrecon_day1 import inputs, require


def forest_fields(row):
    require(
        set(row)
        == {
            "area_m2",
            "covered_m2",
            "unmapped_m2",
            "a13_m2",
            "protected_m2",
            "classes_m2",
            "type_share",
            "differences",
            "status",
        },
        "forest fields",
    )
    require(
        math.isclose(
            row["area_m2"], row["covered_m2"] + row["unmapped_m2"], abs_tol=0.001
        ),
        "area balance",
    )
    for k, v in row["classes_m2"].items():
        require(k.isdecimal() and 0 <= v <= row["area_m2"] + 0.001, "class area")
    for k, v in row["type_share"].items():
        require((k.isdecimal() or k == "unknown") and 0 <= v <= 1, "type share")
    if row["type_share"]:
        require(math.isclose(sum(row["type_share"].values()), 1), "share balance")
    require(
        bool(row["differences"]) == (row["status"] == "forest_review"), "review flag"
    )
    for diff in row["differences"]:
        require(
            set(diff) == {"side", "width_m", "m2", "review"}
            and diff["side"] in ("register_only", "a13_only")
            and diff["m2"] > 0,
            "difference",
        )
        require(
            diff["review"]
            == ("sliver_review" if diff["width_m"] <= 5 else "forest_review"),
            "width",
        )


def check():
    d = json.loads(run.REPORT.read_text())
    require(not stale.changes(inputs.DAY1), "stale Day 1")
    plan = run.work()
    require(json.loads(json.dumps(plan)) == d["work"], "work list")
    require(set(d["results"]) == set(plan["towns"]), "town census")
    fringe = [t for t in plan["towns"].values() if t["run"] == 129]
    require(
        sum(t["sets"] for t in fringe) == 2075
        and sum(len(t["gaps"]) for t in fringe) == 211,
        "coverage",
    )
    pre = d["precheck"]
    run.verify_precheck(pre)
    require(
        set(pre["forest"]) == set(run.footprints()) == set(d["candidates"]),
        "forest census",
    )
    require(pre["a13"] == run.A13_SHA, "A13")
    for code, (region, _) in run.forest.ZONES.items():
        require(
            pre["sources"][region]["sha256"] == inputs.MINYURIN_SOURCES[code][1],
            "register hash",
        )
    for r in pre["forest"].values():
        forest_fields(r)
    for r in d["forest"].values():
        if "area_m2" in r:
            forest_fields(r)
        else:
            require(set(r) == {"status"}, "unavailable forest")
    require(
        set(pre["local"])
        == {
            r["path"]
            for r in plan["prior"]
            if r["status"] in ("upgrade", "terrain_pending")
        },
        "local leads",
    )
    for r in pre["local"].values():
        if r["audit"]:
            require(
                min(r["agreement"]) >= 0.95 and len(r["agreement"]) == len(r["lots"]),
                "identity",
            )
            require(set(r["adjacent"]) == set(r["neighbours"]), "adjacency")
            require(set(r["travel"]) == set(run.ACCESS), "access")
    require(
        d["requests"][: len(run.request_list(plan, pre))]
        == run.request_list(plan, pre),
        "request list",
    )
    require(set(d["archives"]) == {t["key"] for t in d["requests"]}, "archive census")
    for k, a in d["archives"].items():
        if a["status"] == "ready":
            p = plan["towns"].get(k, {}).get("pin")
            require(a["sha256"] == (p["sha256"] if p else a["repeat"]), "archive match")
    for n, t in d["results"].items():
        if t["status"] not in ("done", "no_lots"):
            continue
        require(d["archives"][n]["status"] == "ready", "source")
        ledger = t["ledger"]
        require(Counter(x["gate"] for x in ledger["rows"]) == t["gates"], "ledger")
        require(
            t["lookups"]
            == [r["id"] for r in ledger["rows"] if run.qualifies(r, ledger["records"])],
            "promotion",
        )
    rows = run.all_rows(d)
    require(run.packet(rows) == run.LOOKUP.read_text(), "packet")
    if d["mode"] == "dry-run":
        require(not rows and not d["forest"], "dry publication")
    else:
        require(
            set(d["forest"])
            == {
                k
                for g in run.regional_targets(pre["regions"], rows).values()
                for k in g
            },
            "live coverage",
        )
    print(
        "Day 1 OK · 6 towns · 211 gaps ·",
        len(pre["forest"]),
        "historical comparisons ·",
        len(rows),
        "lookup sites",
    )


if __name__ == "__main__":
    check()
