"""Offline reconciliation of the Run 115 survey and geometry-only CSV."""

from collections import Counter
import argparse
from unittest.mock import patch
import re
import snowrecon_fewlot_niseko_ring as run
from snowrecon_fewlot_niseko_ring import inputs, require, sh


def sha(value):
    return isinstance(value, str) and re.fullmatch("[0-9a-f]{64}", value)


def validate(d):
    require(d["town_order"] == run.TOWNS and set(d["towns"]) == set(run.TOWNS), "scope")
    require(
        d["lot_policy"] == dict(pitch_max_lots=9, source="Edmund 2026-12-29 19:03 ICT"),
        "lot policy",
    )
    require(
        len(d["manifest"]) <= 2500
        and d["peak_bytes"] <= run.native.SCRATCH_LIMIT
        and d["amx_bytes"] <= run.CAP,
        "budget",
    )
    controls = inputs.cached_payload(inputs.VIEW_CLEAR)["preflight"]["controls"]
    require(
        d["controls"] == controls
        and d["preflight"]
        == dict(
            header=206,
            controls={k: 200 for k in controls},
            hosts=["data.source.coop", "cyberjapandata.gsi.go.jp"],
            concurrency=4,
        ),
        "preflight",
    )
    require(
        sha(d["ranges"]["0:127"]) and all(sha(v) for v in d["ranges"].values()),
        "AMX index",
    )
    for key, h in d["amx"].items():
        require(
            re.fullmatch("16/[0-9]+/[0-9]+", key) and (h is None or sha(h)), "AMX pin"
        )
    for key, h in d["manifest"].items():
        require(
            run.native.KEY.fullmatch(key)
            and (sha(h) or h == "404" and key not in controls),
            "DEM1A pin",
        )
        path = run.view.native_path(key)
        if sha(h) and path.is_file() and path.stat().st_size:
            require(run.view.digest(path) == h, "changed tile")
    require(all(sha(v) or v == "missing" for v in d["coarse"].values()), "DEM5A pins")
    shapes = {k: sh.geometry.shape(g) for k, g in d["shapes"].items()}
    for k, g in shapes.items():
        require(
            g.is_valid and g.geom_type == "Polygon" and run.c.digest(g) == k,
            "lot digest",
        )
    expected = run.census()
    batches = []
    cores = set()
    for name in run.TOWNS:
        town = d["towns"][name]
        require(town["cells"] == expected[name], "cell order")
        require(
            {k for r in town["cells"] for k in r["amx"]}
            <= set(town["cover"])
            <= d["amx"].keys(),
            "AMX cover",
        )
        for n in range(1, 6):
            group = [r for r in d["rows"] if r["town"] == name and r["lot_count"] == n]
            batches.extend(group)
            require(
                town["counts"][str(n)] == Counter(r["gate"] for r in group), "counts"
            )
    require(
        batches == d["rows"]
        and len({tuple(r["lots"]) for r in batches}) == len(batches),
        "singles first",
    )
    for r in batches:
        n = r["lot_count"]
        require(
            n == len(set(r["lots"])) == len(r["lots"]) <= 5 and r["ha"] >= 3,
            "whole lots",
        )
        if n == 3 and run.extend(r):
            cores.add(frozenset(r["lots"]))
        if n > 3:
            require(any(core <= set(r["lots"]) for core in cores), "extension")
        expected_gate = (
            "coarse_void"
            if r["coarse_m"] is None
            else "coarse_relief"
            if r["coarse_m"] < 150
            else "coarse_road"
            if r["near_m"] is None or r["near_m"] > 1500
            else None
        )
        if expected_gate:
            require(r["gate"] == expected_gate and "keys" not in r, "prefilter")
        else:
            g = sh.union_all([shapes[k] for k in r["lots"]])
            if r["gate"] == "smaller_find":
                require(
                    any(
                        f["lot_count"] < n
                        and g.intersection(
                            sh.union_all([shapes[k] for k in f["lots"]])
                        ).area
                        > 0
                        for f in d["finds"]
                    ),
                    "smaller retained lot",
                )
                continue
            if r["gate"] == "geometry" and "keys" not in r:
                require(
                    run.b.seam_overlap(
                        [shapes[k] for k in r["lots"]], run.b.core.local_crs(g)
                    ),
                    "AMX seam",
                )
                continue
            require(
                run.view.keys(g) == r["keys"]
                and set(r["keys"]) <= d["manifest"].keys() | set(r.get("missing", [])),
                "DEM1A window",
            )
            if r["gate"] == "pending":
                require(r["missing"], "pending keys")
            if r["gate"] in ("pending_moj", "alternative"):
                require(
                    r["lane"] == "pending_moj"
                    and r["coverage_ratio"] == 1
                    and r["relief_1a"] >= 150
                    and r["steep"] < 100
                    and r["road_m"] <= 1000
                    and r["cat"]
                    and r["floor"] == "pass",
                    "gates",
                )
                natural = inputs.natural_pass(r)
                require(natural or r["graded"] >= 150, "return")
                require(
                    r["needs"]
                    == run.fringe.resume.needs(
                        natural, r["tbar"], None, r["town"] in run.b.VERIFY_TOWNS
                    )
                    + ["moj2026_audit"],
                    "needs",
                )
    winners = []
    claimed = []
    for row in sorted(
        (r for r in batches if r["gate"] in ("alternative", "pending_moj")),
        key=run.rank,
    ):
        g = sh.union_all([shapes[k] for k in row["lots"]])
        if run.overlap(g, sh.STRtree(claimed)):
            require(row["gate"] == "alternative", "overlapping find")
            continue
        require(row["gate"] == "pending_moj", "missing find")
        claimed.append(g)
        winners.append(row)
    require(d["finds"] == winners, "ranking")
    prior = run.excluded()
    for row, g in zip(winners, claimed):
        require(not run.overlap(g, prior), "prior survey overlap")
        require(
            abs(
                run.b.core.to_metres(g, run.b.core.local_crs(g)).area / 10000
                - row["ha"]
            )
            < 1e-7,
            "area",
        )
        view = row["view"]
        require(
            view["clear"]
            == sorted(
                k
                for k, m in view["margins"].items()
                if m is not None and m >= inputs.MIN_VIEW_CLEARANCE_M
            ),
            "view",
        )
        require(
            view["samples"] > 0 and view["lattice"] == view["samples"] + view["void"],
            "observer count",
        )
        require(g.covers(sh.Point(view["point"][:2])), "observer")
    require(
        run.packet(d["finds"]) == (inputs.ROOT / inputs.RING115_CSV).read_text(),
        "packet",
    )


def verify_native(data):
    """Optional offline audit using the same pinned field caches as the builder."""
    with patch.object(run.native, "allowed", run.allowed), run.native.guarded():
        geoms = {
            key: sh.geometry.shape(data["shapes"][key])
            for r in data["finds"]
            for key in r["lots"]
        }
        mask = sh.union_all(list(geoms.values())).envelope.buffer(0.03)
        sh.prepare(mask)
        forest = run.b.scan.forest_index(mask)
        require(
            len(run.b.filter_lots(list(geoms.values()), forest, sh.STRtree([]))[0])
            == len(geoms),
            "A13 veto",
        )
        paths = {k: h for k, h in data["manifest"].items() if h != "404"}
        with patch.object(run.b.lidar, "load", run.view.offline_loader(paths)):
            for row in data["finds"]:
                g = sh.union_all([geoms[k] for k in row["lots"]])
                m = run.b.lidar.verify(g, graded=run.b.graded_return, graded_within=g)
                require(
                    m["dem1a_sha256"] == row["dem1a_sha256"]
                    and m["relief_1a"] == row["relief_1a"]
                    and m["return_msr"]["median"] == row["median"]
                    and m["return_msr"]["p25"] == row["p25"]
                    and m["steep_msr"]["median"] == row["steep"]
                    and m["graded_1a"] == row["graded"],
                    "native replay",
                )
        print(len(geoms), "lots with zero A13 08/10 overlap, native returns reproduced")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--native", action="store_true")
    args = parser.parse_args()
    data = inputs.cached_payload(inputs.RING115)
    validate(data)
    if args.native:
        verify_native(data)
    print(
        "Run 115",
        len(data["rows"]),
        "sets",
        Counter(r["gate"] for r in data["rows"]),
        len(data["finds"]),
        "finds",
    )
