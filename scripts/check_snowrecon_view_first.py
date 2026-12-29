"""Verify the survey and pending footprints from committed evidence alone."""

import re
from pathlib import Path

import snowrecon_view_first as v
from snowrecon_view_first import inputs, sh, require


def check():
    d = inputs.cached_payload(inputs.VIEW_FIRST)
    require(d["snapshots"] == v.b.read(v.SOURCES)["sources"], "prior survey pins")
    require(
        d["cache_bytes"] <= v.MAX_CACHE
        and d["cache_bytes"] <= d["peak_bytes"] <= v.LIMIT,
        "storage",
    )
    require(sum(d["inventory"].values()) == len(d["native"]), "native census")
    known = inputs.cached_payload(inputs.FRINGE)["native"]
    for k, h in d["native"].items():
        require(
            re.fullmatch("17/[0-9]+/[0-9]+", k) and re.fullmatch("[a-f0-9]{64}", h),
            "native key",
        )
        require(known.get(k, h) == h, "R99 evidence")
    require(set(d["targets"]) == set(v.resorts.ANCHORS) | {"kiroro"}, "sight lines")
    require(d["lifts"] == v.b.read(inputs.DECISION_PROOF)["lifts"], "lift provenance")
    archives = {Path(x["url"]).name: x["sha256"] for x in v.b.read(v.MOJ)}
    cells = v.cells(v.TOWNS)
    require(set(d["towns"]) == set(cells), "towns")
    for n, t in d["towns"].items():
        require(
            t["sha256"] == archives[t["archive"]] and t["cells"] == len(cells[n]), n
        )
        require(
            t["registry"] == any(town == n for _, town in v.b.japan.LISTED), "registry"
        )
        rows = [r for r in d["rows"] if r["town"] == n]
        if t["verified"]:
            require(
                t["components"]
                >= t.get("area", 0)
                >= t.get("relief", 0)
                == len(rows) + t["shared"],
                "component census",
            )
        else:
            require(len(rows) == t["cells"], "fallback census")
        require(
            sum(bool(r["clear"]) for r in rows) == t["clear"]
            and sum("measurement" in r for r in rows) == t["measured"],
            "town totals",
        )
    _, used = v.claimed()
    for key in ("native", "roads", "anchors", "coarse"):
        require(
            all(
                re.fullmatch("[a-f0-9]{64}", h) or (key == "coarse" and h == "missing")
                for h in d[key].values()
            ),
            "source hashes",
        )
    unavailable = sorted(
        k for k in d["targets"] if all(r["margins"][k] is None for r in d["rows"])
    )
    require(unavailable == d["unavailable_targets"], "unavailable targets")
    active = set(d["targets"]) - set(unavailable)
    band = v.b.read("scripts/snowrecon_us_gates.json")["discretion_margin_m"]
    for k, h in v.b.read(v.SOURCES)["native"].items():
        require(d["native"].get(k, h) == h, "R101 evidence")
    queue = []
    for r in d["rows"]:
        name = r["town"]
        if d["towns"][name]["verified"]:
            require(r["relief"] >= 150 and r["ha"] >= 3 and r["lots"], "coarse")
        require(not used.intersection(r["lots"]), "shared lots")
        used.update(r["lots"])
        require(sh.geometry.shape(r["outline"]).is_valid, "display geometry")
        cell = max(r["codes"], key=lambda k: (cells[name][k], k))
        require(
            r["snow_cell"] == cell and r["margin_cm"] == cells[name][cell],
            "snow margin",
        )
        require(
            set(r["km"]) == set(d["lifts"]) and r["road"] in ("osm", "gsi_rdcl", None),
            "access",
        )
        require(
            r["dem"] in {"DEM5A", "DEM10B", "DEM5A+DEM10B"}
            and set(r["view_dem"]) <= {"DEM5A", "DEM10B"},
            "coarse only",
        )
        require(set(r["margins"]) == set(d["targets"]), "targets")
        clear = sorted(
            k
            for k, m in r["margins"].items()
            if m is not None and m >= inputs.MIN_VIEW_CLEARANCE_M
        )
        require(clear == r["clear"], "clearance")
        expected = {
            k: m - inputs.MIN_VIEW_CLEARANCE_M
            for k, m in r["margins"].items()
            if m is not None
            and inputs.MIN_VIEW_CLEARANCE_M - band
            <= m
            <= inputs.MIN_VIEW_CLEARANCE_M + band
        }
        require(r["discretion"] == expected, "review band")
        if not clear:
            require(
                "rank" not in r
                and r["gate"]
                == (
                    "blocked"
                    if active and all(r["margins"][k] is not None for k in active)
                    else "view_unknown"
                ),
                "screen",
            )
            continue
        queue.append(r)
        require(r["keys"] == v.keys(sh.box(*r["bounds"])), "footprint")
        require(
            r["missing"] == [k for k in r["keys"] if k not in d["native"]], "missing"
        )
        if not r["lots"] or r["missing"]:
            require(
                r["gate"] == ("archive_pending" if not r["lots"] else "dem1a_pending")
                and "measurement" not in r,
                "pending",
            )
        else:
            m = r["measurement"]
            require(re.fullmatch("[a-f0-9]{64}", m["dem1a_sha256"]), "MSR evidence")
            for t in m["trims"]:
                require(
                    t["town"] == name and 0 < t["lots"] <= len(r["lots"]),
                    "whole lot trim",
                )
                if t["gate"] == "road":
                    require(
                        t["road_m"] > 1000 and t["coverage_ratio"] == 1, "road hold"
                    )
                require(t["gate"] not in {"find", "discretion"}, "missing handoff")
            outcome = m["trims"][-1]["gate"] if m["trims"] else m["gate"]
            require(
                r["gate"]
                == (
                    "dem1a_pending"
                    if r.get("extra_missing") and outcome == "limit"
                    else outcome
                ),
                "native outcome",
            )
    require(
        [r["rank"] for r in sorted(queue, key=v.rank_key)]
        == list(range(1, len(queue) + 1)),
        "rank",
    )
    require(
        not d["sites"]
        and (inputs.ROOT / inputs.VIEW_FIRST_PACKET).read_text() == v.fringe.packet([]),
        "survey only",
    )
    print(
        f"Run 104 OK · {len(d['native'])} native tiles · {len(d['rows'])} screened · {len(queue)} clear · {len(d['sites'])} finds"
    )


if __name__ == "__main__":
    check()
