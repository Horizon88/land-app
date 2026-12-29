"""Replay the two diagnostic screens from the public non-snow measurements."""

import re
from collections import Counter

import shapely as sh
import snowrecon_ak5_land as land
import snowrecon_ak5_routes as routes
import snowrecon_ak_matsu as ak
import snowrecon_us_gates as us
from shapely.ops import transform
from snowrecon_swan import pass_sites


def require(ok):
    if not ok:
        raise ValueError("Invalid Alaska terrain evidence")


def check(name, folder=ak.OUT):
    folder = folder / name
    report = ak.read(folder / "report.json")
    source = ak.read(folder / "sources.json")
    cells = ak.read(folder / "cells.json")
    shard = ak.read(folder.with_suffix(".json"))
    require(set(shard) == {"notice", "rows", "_inputs", "lines"})
    for file in [folder.with_suffix(".json"), *folder.glob("*.json")]:
        require(
            not re.search(
                r'"[^"]*(?:owner(?!ship)|situs|mail|address|legal|assessed|land_value)[^"]*"\s*:',
                file.read_text(),
                re.IGNORECASE,
            )
        )
    layer = land.FNSB if name == "fairbanks" else land.MOA
    require(len(source["layers"]) == 2)
    for expected, s in zip([layer, land.land.SMA], source["layers"]):
        require(
            s["url"] == expected
            and list(s["fields"]) == land.FIELDS[expected].split(",")
        )
    require(
        set(source["ownership"]) == set(land.KINDS)
        and sum(source["ownership"].values()) == source["features"]
    )
    require(set(source["masked_by_cell"]) == set(cells["selected"]))
    require(cells["selected_blocks"] == sum(len(r["blocks"]) for r in cells["rows"]))
    for cell in cells["rows"]:
        require(
            not cell.get("missing")
            and all(hi - lo >= 150 for _, _, lo, hi in cell["blocks"])
        )
    profile, _ = routes.control(name, ak.ROOT / "data/snowrecon_us_ak_snowfit_2.json")
    require(
        all(report[k] == v for k, v in profile.items())
        and report["verdict"] == "not_validated"
    )
    rows = {}
    decisions = {}
    failed = Counter()
    binding = Counter()
    modes = Counter()
    maximum = None
    seen = set()
    for m in report["measurements"]:
        require(
            set(m)
            == {
                "parcel",
                "mode",
                "drop",
                "return_15_25_m",
                "road_m",
                "steep_sustained",
                "ownership",
                "private_proxy",
                "transport",
            }
        )
        require(re.fullmatch(r"[0-9A-Za-z.-]+(?: \+ [0-9A-Za-z.-]+)*", m["parcel"]))
        keys = m["parcel"].split(" + ")
        require(sorted(set(keys)) == keys and m["parcel"] not in seen)
        seen.add(m["parcel"])
        require(
            len(keys)
            <= {"singles": 1, "high_point": 5, "return_directed": 8}[m["mode"]]
        )
        require(m["ownership"] in ("private", "private_proxy", "native_corporation"))
        require(m["ownership"] != "native_corporation" or len(keys) > 1)
        require(name == "fairbanks" or not m["private_proxy"])
        outcome = us.evaluate(
            dict(
                m,
                vert_above_floor_m=None,
                ski_ac_above_floor=None,
                models=us.capacity(None, None),
            )
        )
        gates = {k: v["pass"] for k, v in outcome["gates"].items()}
        misses = [k for k, v in gates.items() if k in routes.NON_SNOW and v is False]
        if misses:
            binding[misses[0]] += 1
        failed.update(misses)
        modes[m["mode"]] += 1
        if gates["steep"]:
            maximum = max(maximum or 0, m["return_15_25_m"])
        if routes.ready(gates) or (
            outcome["tier"] == "unverified" and "shortfall" in outcome
        ):
            rows[m["parcel"]] = m
            decisions[m["parcel"]] = routes.routes.evaluate(
                dict(
                    m,
                    vert_above_floor_m=None,
                    ski_ac_above_floor=None,
                    models=us.capacity(None, None),
                ),
                False,
            )
    require(
        report["failed_gates"] == failed
        and report["binding"] == binding
        and report["routed_by_mode"] == modes
    )
    require(
        report["routed"] == len(seen) and report["max_nonsteep_return_m"] == maximum
    )
    require(
        report["passes"] == 0
        and report["terrain_ready"] + report["shortfalls"]
        == len(rows)
        == len(shard["rows"])
        and report["shortfalls"] == sum("shortfall" in d for d in decisions.values())
    )
    sites = pass_sites([{"passed": True, "parcel": p.replace(" ", "")} for p in rows])
    require(len(sites) == report["distinct_sites"])
    require(len(report["site_leaders"]) == len(sites))
    require(
        [r["snowrecon_id"] for r in shard["rows"][: len(sites)]]
        == report["site_leaders"]
    )
    for line in shard["lines"]:
        require(
            len(line) >= 2
            and all(
                len(xy) == 2 and -155 < xy[0] < -140 and 59 < xy[1] < 67 for xy in line
            )
        )
    for r in shard["rows"]:
        require(r["site_id"] in report["site_leaders"])
        require(
            all(
                type(i) is int and 0 <= i < len(shard["lines"])
                for i in r["neighbor_indices"]
            )
        )
        require(
            set(r)
            == {
                "lat",
                "lon",
                "m2",
                "drop",
                "low",
                "high",
                "return_15_25_m",
                "road_m",
                "cat",
                "steep_sustained",
                "steep_max_run_m",
                "floor_m",
                "se_m",
                "floor_stations",
                "vert_above_snowline_m",
                "ski_ac_above_floor",
                "capacity_days",
                "passed",
                "tier",
                "binding_gate",
                "gates",
                "calibration",
                "parcel",
                "snowrecon_id",
                "area",
                "ak_region",
                "ak_validation",
                "deck",
                "mode",
                "terrain_ready",
                "winter_status",
                "ownership",
                "private_proxy",
                "geometry",
                "parcels",
                "neighbor_indices",
                "site_id",
            }
        )
        original = rows.pop(r["parcel"])
        keys = r["parcel"].split(" + ")
        require(
            r["snowrecon_id"]
            == routes.PREFIX[name] + ak.sha("+".join(keys).encode())[:16].upper()
        )
        require(
            r["area"] == routes.AREA[name]
            and r["ak_region"] == report["region"]
            and r["deck"] == "west-us"
        )
        require(
            r["winter_status"] == "unknown" and r["binding_gate"] == "ak_validation"
        )
        require(
            r["calibration"] == decisions[r["parcel"]]
            and r["gates"]
            == {k: g["pass"] for k, g in r["calibration"]["gates"].items()}
        )
        require(
            set(r["cat"]) <= {"feasible", "km", "round_trip_m_per_km"}
            and r["drop"] == r["high"] - r["low"]
        )
        require(
            all(
                set(g) == {"type", "coordinates"}
                for g in [r["geometry"], *r["parcels"]]
            )
        )
        require(len(keys) == len(r["parcels"]))
        require(
            r["tier"] == "unverified"
            and not r["passed"]
            and r["terrain_ready"] == routes.ready(r["gates"])
        )
        require(
            r["floor_m"] is None
            and r["capacity_days"] is None
            and r["ak_validation"] == report["verdict"]
        )
        for k, v in original.items():
            require(v == (r["cat"]["feasible"] if k == "transport" else r[k]))
        poly = transform(ak.forward, sh.geometry.shape(r["geometry"]))
        members = [transform(ak.forward, sh.geometry.shape(g)) for g in r["parcels"]]
        require(
            abs(poly.area - r["m2"]) < 0.01
            and poly.centroid.distance(sh.Point(*ak.forward(r["lon"], r["lat"]))) < 0.01
            and poly.is_valid
            and poly.geom_type == "Polygon"
            and poly.symmetric_difference(sh.union_all(members)).area < 0.01
        )
    print("Checked", name, len(seen), "Alaska terrain tests")


if __name__ == "__main__":
    for borough in routes.REGION:
        check(borough)
