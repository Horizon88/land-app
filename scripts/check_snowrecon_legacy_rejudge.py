"""Reconcile the legacy survey offline, without any parcel downloads."""

import re
from collections import Counter

import shapely as sh
import snowrecon_legacy_rejudge as run
import snowrecon_stale as stale
from snowrecon_legacy_rejudge import ROOT, b, c, inputs, require


def check():
    d = b.read(run.REPORT)
    require(stale.changes(run.REPORT) == [], "stale legacy evidence")
    require(d["sources"] == run.source_table(d["rows"]), "source reconciliation")
    require(
        [d["sources"][str(n)]["records"] for n in run.SOURCES]
        == [23, 19, 39, 368, 292, 120],
        "legacy completeness",
    )
    require(d["out_of_scope"] == run.exclusions() and
            Counter(r["pr"] for r in d["out_of_scope"]) == {136:24, 138:17, 174:205}, "outside scope")
    cells = b.read(inputs.FLOOR_CURRENCY)["cells"]
    fits = b.read("data/snowrecon_snowline.json")
    for r in [*d["rows"], *d["extensions"], *d["cards"].values()]:
        if r["status"] == "snow":
            m = r["metrics"]
            require(m["snow_figures"] == run.snow_figures(m, cells, fits), "snow figures")
    actual = {(r["pr"], r["town"], r["path"]): r for r in d["rows"]}
    require(len(actual) == len(d["rows"]), "duplicate source")
    for row in run.ledger([]):
        record = actual[row["pr"], row["town"], row["path"]]
        require(
            all(record[k] == v for k, v in row.items()), "historical evidence changed"
        )
    pins = {p["sha256"] for p in b.read("scripts/snowrecon_moj2026.json")}
    require(
        set(d["archives"]) == set(run.BELT + run.NORTH)
        and all(p["actual"] == p["sha256"] in pins for p in d["archives"].values()),
        "archive drift",
    )
    require(
        len(d["downloaded"]) <= 4000
        and all(
            h == "404" or re.fullmatch("[a-f0-9]{64}", h)
            for h in d["manifest"].values()
        ),
        "tile budget or digest",
    )
    if d["preflight"]:
        require(
            {k: d["manifest"][k] for k in d["controls"]}
            == b.read(inputs.FEWLOT_FURANO)["controls"],
            "controls",
        )
    for suffix, text in run.packets(d).items():
        require(
            (ROOT / f"data/snowrecon_legacy_rejudge{suffix}.csv").read_text() == text,
            "packet " + suffix,
        )
    table = b.read("docs/snowrecon_access.json")
    shapes = {}
    for k, v in d["lots"].items():
        shapes[k] = sh.geometry.shape(v["geometry"])
        require(
            set(v["ref"]) == {"所在", "地番"} and c.digest(shapes[k]) == k,
            "lot identity",
        )
        require(set(v["review"]) == set(v.get("clips", {})), "sliver geometry")
    for k, edges in d["adjacent"].items():
        for other in [k, *edges]:
            require(
                {"relief", "profile", "road", "area", "overlaps"}
                <= d["lots"][other].keys(),
                "adjoining profile",
            )
    for v in [
        *d["lots"].values(),
        *(r for rows in d["northern"].values() for r in rows if "overlaps" in r),
    ]:
        for kind, (area, pct, width) in v["overlaps"].items():
            require(
                area >= 0 and pct == 100 * area / v["area"] and width >= 0,
                "overlap units",
            )
            if kind in v.get("blocks", []) + v.get("review", []):
                require(
                    kind in v["review" if width <= run.whole.LIMIT else "blocks"],
                    "overlap threshold",
                )
    ids, groups = run.previous_rows()
    counts = {n: Counter() for n in d["census"]}
    measured = set()
    for r in run.all_rows(d):
        counts[r["town"]][r["status"]] += 1
        if "geometry_hash" not in r:
            continue
        key = r["geometry_hash"]
        measured.add(key)
        require(1 <= len(r["lots"]) <= 5 and r["audit"] == "ok", "unverified assembly")
        if "pr" in r:
            require(
                key not in ids and tuple(sorted(r["lots"])) not in groups,
                "Run 121 duplicate",
            )
        g = sh.union_all([shapes[k] for k in r["lots"]])
        require(
            c.digest(g) == key
            and r["travel"] == d["cards"][key]["travel"] == run.travel(g, table)
            and len(r["travel"]) == 7,
            "assembly or travel",
        )
        require(set(r["keys"]) <= d["manifest"].keys(), "tile evidence")
        missing = {k for k in r["keys"] if d["manifest"][k] == "404"}
        require(missing == set(r.get("missing", [])), "pending tiles")
        if run.promising(r) and r["stage"] != "extension":
            require(
                r["seed"] and set(r["lots"]) <= d["adjacent"].keys(),
                "missing adjoining audit",
            )
        if "median" in r.get("metrics", {}):
            m = r["metrics"]
            require(
                r["deficit_m"] == run.deficit(r)
                and set(m["snow"]) == {"G02-12", "G02-22"},
                "measurements",
            )
            require(
                m["steep"] < inputs.STEEP_LIMIT
                or m["steep_result"]["verdict"] in ("fail", "steep_warning"),
                "steep analysis",
            )
            require(
                r["status"] == ("blocked" if r["blocks"] else m["gate"]),
                "gate mismatch",
            )
        require(r["status"] != "eligible", "revisit publication")
    require(
        counts == d["census"] and measured == set(d["cards"]) and not d["sites"],
        "survey counts",
    )
    print(
        len(d["rows"]),
        "legacy records,",
        len(d["extensions"]),
        "extensions,",
        len(measured),
        "mapped footprints, 0 lookup sites",
    )


if __name__ == "__main__":
    check()
