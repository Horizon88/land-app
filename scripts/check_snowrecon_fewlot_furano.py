"""Offline checks for the AMX-only Furano discovery report."""

from collections import Counter
import re
import math
import shapely as sh
import snowrecon_fewlot_furano as run
from snowrecon_fewlot_furano import require, inputs, c
from check_snowrecon_cache_complete import view_check


def digest(h):
    return isinstance(h, str) and re.fullmatch("[0-9a-f]{64}", h)


def validate(d):
    require(d["sources"] == {k: list(v) for k, v in run.PINS.items()}, "prior products")
    require(d["pitch_max_lots"] == 9 and d["cells"] == run.scope(), "scope")
    require(d["network"] == [run.URL, run.prev.GSI.pattern] and d["archive"] == run.URL, "network")
    require(digest(d["header"]) and digest(d["metadata"]) and d["zoom"] == 14, "archive")
    require(
        set(d["controls"]) == set(inputs.cached_payload(inputs.BACKLOG_105)["preflight"])
        and len(d["controls"]) == 3
        and all(d["native"][k] == v and digest(v) for k, v in d["controls"].items()),
        "preflight",
    )
    require(
        len(d["native"]) <= run.CAP
        and d["peak_bytes"] <= run.view.LIMIT
        and d["amx_bytes"] <= run.AMX_LIMIT,
        "budget",
    )
    require(
        all(v is None or digest(v) for v in d["amx"].values())
        and all(f"14-{x}-{y}" in d["amx"] for x, y in run.tile_keys(d["cells"], 14)),
        "AMX pins",
    )
    require(
        all(digest(v) or v == "404" for v in d["native"].values())
        and all(digest(v) for v in d["cached"].values()),
        "native pins",
    )
    require(not set(d["cached"]).intersection(d["native"]), "double count")
    rows = d["rows"]
    require(rows == sorted(rows, key=run.preference), "few-lot order")
    require(set(d["census"]) == set(run.TOWNS), "towns")
    for town, stats in d["census"].items():
        require(
            [s["lot_count"] for s in stats] == list(range(1, 6))
            and stats[0]["connected"] == d["clear"][town],
            "lot bins",
        )
        for s in stats:
            subset = [r for r in rows if r["town"] == town and r["lot_count"] == s["lot_count"]]
            require(
                s["connected"]
                >= s["area"]
                == sum(s[k] for k in ("prefiltered", "road", "relief", "coarse_void")),
                "prefilter",
            )
            require(
                len(subset) == s["prefiltered"]
                and s["passed"] == sum(r["gate"] == "pending_moj" for r in subset)
                and s["pending"] == sum(r["gate"] == "pending" for r in subset)
                and s["measured"] == sum("coverage_ratio" in r for r in subset),
                "census",
            )
    targets = set(inputs.cached_payload(inputs.VIEW_FIRST)["targets"])
    geoms = {i: sh.geometry.shape(g) for i, g in d["parcels"].items()}
    require(
        all(g.is_valid and c.digest(g) == i for i, g in geoms.items())
        and set(geoms) == {i for r in rows for i in r["lots"]},
        "footprints",
    )
    cores = set()
    seen = set()
    selected = []
    gaps = {}
    used = set()
    for r in rows:
        k = r["lot_count"]
        group = tuple(r["lots"])
        require(1 <= k <= 5 and len(set(group)) == k and group not in seen, "distinct sets")
        seen.add(group)
        cell = d["cells"][r["cell"]]
        require(
            all(r[x] == cell[x] for x in ("town", "km", "version"))
            and r["ha"] >= 3
            and r["coarse_m"] >= 150
            and 0 <= r["near_m"] <= 1500,
            "screen",
        )
        g = sh.union_all([geoms[i] for i in group])
        require(c.digest(g) == r["fingerprint"], "union")
        if k > 3:
            require(any(frozenset(group) - {i} in cores for i in group), "extension")
        if k >= 3 and run.best(r) >= 130:
            cores.add(frozenset(group))
        if "voids" in r:
            require(r["gate"] == "coverage" and r["coverage_ratio"] < 1, "incomplete parent")
            gaps[r["fingerprint"]] = {}
            for i, (x, y) in r["voids"].items():
                point = sh.Point(
                    (x + 0.5) * 360 / 2**25 - 180,
                    math.degrees(math.atan(math.sinh(math.pi * (1 - 2 * (y + 0.5) / 2**25)))),
                )
                key = f"17/{x//256}/{y//256}"
                require(
                    i in group
                    and geoms[i].contains(point)
                    and digest(d["native"].get(key) or d["cached"].get(key)),
                    "interior gap",
                )
                gaps[r["fingerprint"]][i] = point
        if "void_parent" in r:
            require(
                r["gate"] == "coverage"
                and any(i in group and g.contains(pt) for i, pt in gaps[r["void_parent"]].items()),
                "void witness",
            )
        require((r["gate"] == "shared_lot") == bool(used.intersection(group)), "overlap")
        if "view" in r:
            view_check(r["view"], targets)
        if r["gate"] in ("pending", "no_data"):
            require(
                r["missing"]
                and (r["gate"] == "no_data") == any(d["native"].get(i) == "404" for i in r["missing"]),
                "missing",
            )
        if r["gate"] == "pending_moj":
            require(
                r["lane"] == "pending_moj"
                and r["forest_clear"]
                and r["land_clear"]
                and r["ski_clear"]
                and r["floor"] == "pass"
                and r["road_m"] <= 1000
                and r["cat"]
                and r["steep"] < 100
                and r["coverage_ratio"] == 1,
                "gates",
            )
            require(r["natural"] == bool(inputs.natural_pass(r) or r["miss"]), "minimal return")
            require(
                bool(r["paths"]["tbar"]) == r["tbar"]
                and r["paths"]["cat"]
                and (r["natural"] or r["paths"]["track"]),
                "route evidence",
            )
            require(r["registry"] == (r["town"] == "南富良野町"), "registry")
            if r["miss"]:
                disc = run.fringe.resume.discretion
                verdict = disc.review(
                    disc.terrain(r),
                    floor=r["floor"],
                    other_gates=r["natural"] and r["tbar"] and not r["registry"],
                )
                require(verdict == dict(tier="discretion", misses=[r["miss"]]), "discretion")
            else:
                require(
                    r["relief_1a"] >= 150
                    and (
                        inputs.natural_pass(r)
                        if r["natural"]
                        else min(r["graded_3m"], r["graded_5m"]) >= 150
                    ),
                    "terrain",
                )
            needs = run.fringe.resume.needs(r["natural"], r["tbar"], r["miss"], r["registry"])
            if r["snow_version"] == "v2" or r["version"] == "v2":
                needs.append("Kamikawa v2")
            require(r["needs"] == needs + ["moj2026_audit"], "needs")
            require(g.covers(sh.Point(r["low"])), "station")
            require("view" in r and "masks" in r, "find evidence")
            used.update(group)
            selected.append(r)
    require(d["sites"] == [r["fingerprint"] for r in sorted(selected, key=run.ranking)], "ranking")
    require((inputs.ROOT / inputs.FEWLOT_FURANO_PACKET).read_text() == run.packet(d), "pending CSV")


if __name__ == "__main__":
    report = inputs.cached_payload(inputs.FEWLOT_FURANO)
    validate(report)
    print("Run 114", len(report["cells"]), "cells", Counter(r["gate"] for r in report["rows"]))
