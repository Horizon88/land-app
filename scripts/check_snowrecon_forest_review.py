"""Offline Run 131 public evidence checks. No cache or Git history required."""

import json, math
from collections import Counter
import snowrecon_stale as stale
import snowrecon_forest_review as run
from snowrecon_forest_review import require, sh, inputs, b


def forest_fields(row):
    allowed = set(
        "town region lots refs previous status area_m2 covered_m2 unmapped_m2 protected_m2 a13_m2 classes_m2 type_share differences".split()
    )
    require(set(row) <= allowed, "unexpected forest data")
    if row["status"] == "register_pending_day1":
        require(
            set(row) == set("town region lots refs previous status".split()),
            "pending evidence",
        )
        return
    require(
        math.isclose(
            row["area_m2"], row["covered_m2"] + row["unmapped_m2"], abs_tol=0.001
        ),
        "coverage balance",
    )
    for k, a in row["classes_m2"].items():
        require(k.isdecimal() and 0 <= a <= row["area_m2"] + 0.001, "class area")
    for k, v in row["type_share"].items():
        require((k.isdecimal() or k == "unknown") and 0 <= v <= 1, "type share")
    if row["type_share"]:
        require(math.isclose(sum(row["type_share"].values()), 1), "shares")
    for diff in row["differences"]:
        require(
            set(diff) == set("side m2 percent width_m review".split())
            and diff["side"] in ("register_only", "a13_only"),
            "difference fields",
        )
        require(
            diff["review"] == run.category(diff["width_m"])
            and diff["m2"] > 0
            and math.isclose(diff["percent"], 100 * diff["m2"] / row["area_m2"]),
            "difference",
        )
    status = (
        "forest_review"
        if any(x["width_m"] > 5 for x in row["differences"])
        else (
            "sliver_review"
            if row["differences"]
            else "compared" if row["covered_m2"] else "no_coverage"
        )
    )
    require(row["status"] == status, "review mismatch")


def check():
    d = json.loads(run.REPORT.read_text())
    require(not stale.changes(inputs.FOREST_REVIEW), "Run 131 inputs")
    require(run.packet(d) == run.CSV.read_text(), "CSV reconciliation")
    sources = d["sources"]
    require(
        sources["commits"] == {"376": run.DAY, "362": run.LEGACY}, "source revisions"
    )
    for code, (name, epsg) in run.forest.ZONES.items():
        v = sources["register"][name]
        require(
            v["sha256"] == inputs.MINYURIN_SOURCES[code][1] and v["epsg"] == epsg,
            "source checksum",
        )
    f = d["footprints"]
    require(sum(v["previous"] for v in f.values()) == 37, "Run 130 census")
    for k, r in f.items():
        require(
            len(k.split("+")) == r["lots"] and r["refs"] and r["region"], "footprint"
        )
        require(
            (r["region"] in sources["register"])
            == (r["status"] != "register_pending_day1"),
            "region coverage",
        )
        forest_fields(r)
    for pr, name, key in [
        ("317", "sweetgrass_niseko", "site"),
        ("323", "verified_fringe", "site"),
        ("331", "furano_verified", "site"),
        ("336", "sapporo_verified", "outline"),
        ("341", "hb035_tomamu_blocks", "id"),
        ("343", "yubari_ring", "outline"),
        ("343-review", "yubari_ring_review", "lot_or_set"),
    ]:
        rows = run.rows(name)
        labels = {x for r in f.values() for x in r["refs"]}
        require(
            len(rows) == d["counts"][pr]
            and all(pr + "/" + r[key] in labels for r in rows),
            "missing " + pr,
        )
    require(
        d["counts"]["362-review"] == 7211
        and len([x for x in labels if x.startswith("362-review/")]) == 7104,
        "Run 128 coverage",
    )
    diag = d["diagnostic"]
    x = diag["stats"]
    forest_fields(x)
    for k, v in [
        ("area_m2", 89743.91),
        ("covered_m2", 69566.88),
        ("unmapped_m2", 20177.03),
        ("protected_m2", 2776.52),
        ("a13_m2", 0),
    ]:
        require(abs(x[k] - v) < 0.01, k)
    require(
        x["classes_m2"]["11"] == x["protected_m2"]
        and abs(x["differences"][0]["width_m"] - 10.70) < 0.01,
        "HB-026 replay",
    )
    require(
        abs(sum(v["overlap_m2"] for v in diag["lots"]) - x["protected_m2"]) < 0.001,
        "lot allocation",
    )
    require(
        {v["地番"] for v in diag["lots"] if v["overlap_m2"]} == {"466", "467"},
        "containing lots",
    )
    piece = run.project(sh.geometry.shape(diag["piece"]))
    for k, v in diag["roles"].items():
        g = run.project(sh.geometry.shape(v["geometry"]))
        require(
            abs(piece.intersection(g).length - v["length_m"]) < 0.001
            and abs(piece.distance(g) - v["distance_m"]) < 0.001,
            k,
        )
    edges = sh.union_all(
        [run.project(sh.geometry.shape(v["geometry"])).boundary for v in diag["lots"]]
    )
    require(
        run.flag(piece, edges, diag["alignment"]["mean_offset_m"])
        == diag["alignment"]["flag"],
        "alignment",
    )
    require([v["id"] for v in d["options"]] == ["remove", "ski", "as-is"], "options")
    for v in d["options"]:
        require(
            set(v["travel"])
            == {"strip", "public", "airline", "major", "centre", "50k", "100k"}
            and all(p[1] > 0 for p in v["travel"].values()),
            "access",
        )
        require(
            set(v["adjacent"]) <= d["neighbours"].keys() and v["coverage_ratio"] == 1,
            "neighbours and DEM",
        )
    require(
        d["options"][1]["needs"] == ["allow_skithrough"]
        and d["options"][2]["review"] == "forest_review",
        "no gate changes",
    )
    require(
        d["hb035_km"]
        == run.tomamu()
        == b.read(inputs.HB035_TOMAMU)["blocks"][0]["getting_there_km"],
        "Tomamu travel",
    )
    print(
        "HB-026 replay OK",
        len(f),
        "footprints",
        Counter(v["status"] for v in f.values()),
    )


if __name__ == "__main__":
    check()
