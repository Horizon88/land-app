"""Evaluate diagnostic terrain strictly, independently of snow validation."""

from collections import Counter
from functools import lru_cache
from pathlib import Path
from types import SimpleNamespace

import shapely as sh
import snowrecon_ak_matsu as ak
import snowrecon_ak_matsu_routes as routes
import snowrecon_ak_snowfit as snow
from snowrecon_id_sweep import configured
from snowrecon_swan import pass_sites

REGION = {"fairbanks": "Interior", "anchorage": "Southcentral"}
AREA = {
    "fairbanks": "Fairbanks North Star, Alaska",
    "anchorage": "Municipality of Anchorage, Alaska",
}
PREFIX = {"fairbanks": "AK-FNSB-", "anchorage": "AK-MOA-"}
NON_SNOW = ("vertical", "intermediate", "road", "transport", "steep")


def ready(gates):
    return all(gates.get(k) is True for k in NON_SNOW)


def control(name, path):
    baseline = Path(__file__).resolve().parents[1] / "data/snowrecon_us_ak_snowfit.json"
    base = ak.read(baseline)
    region = REGION[name]
    data = ak.read(path)
    stations = {s["id"]: s for s in base["stations"]}
    if "after" in data:
        if ak.sha(baseline.read_bytes()) != data["baseline_sha256"]:
            raise ValueError("AK-0 version mismatch")
        for s in data["stations"]:
            stations[s["id"]].update(s)
        verdict = data["after"][region]["verdict"]
    else:
        verdict = data["regions"][region]["verdict"]
        stations = {s["id"]: s for s in data["stations"]}

    def fit(center):
        if verdict != "validated":
            return {"n": None, "floor_m": None, "se_m": None}, False
        lon, lat = ak.inverse(center.x, center.y)
        f = snow.local(stations.values(), lat, lon)
        if f["saturated"] or (f["extrapolation_m"] or 0) > 300:
            f.update(floor_m=None, se_m=None)
        return f, True

    return {
        "region": region,
        "ak0": base["regions"][region]["verdict"],
        "verdict": verdict,
        "sha256": ak.sha(path.read_bytes()),
    }, fit


def rank_groups(polys, classes):
    # Use the same measured crossing test, limiting its search to touching edges.
    # The original growth function also verifies that the union touches the new lot.
    graph = routes.graph(polys)

    def adjacent(group, local, eligible):
        base = sh.union_all([local[k] for k in group])
        available = (
            set()
            .union(*(graph[k] for k in group))
            .intersection(local)
            .difference(group)
        )
        for k in sorted(available):
            if eligible(k) and base.touches(local[k]):
                yield k

    grow = configured(
        routes.returns.growth,
        mt=SimpleNamespace(inverse=ak.inverse),
        neighbors=adjacent,
    )

    def extensions(seed, local, measure):
        return grow(seed, local, lambda _: True, measure, routes.road)

    rank = configured(routes.rank_groups, extensions=extensions)
    yield from rank(polys, classes)


def assess(name, fit_path):
    routes.strip = lru_cache(24)(routes.strip.__wrapped__)
    profile, fit = control(name, fit_path)
    inventory = ak.read(ak.WORK / "inventory.json")
    classes = {k: v[0] for k, v in inventory["parcels"].items()}
    polys = {k: sh.from_wkb(v[1]) for k, v in inventory["parcels"].items()}
    context = sh.STRtree([sh.from_wkb(w) for w in inventory["context"]])
    rows = []
    rejected = []
    failed = Counter()
    binding = Counter()
    modes = Counter()
    stats = {}
    top = None
    for group, mode, ret in rank_groups(polys, classes):
        if group is None:
            stats.update(screened=mode, dem_exclusions=ret)
            break
        if sum(modes.values()) % 100 == 0:
            print("routed", modes, ak.guard(), flush=True)
        poly = sh.union_all([polys[k] for k in group])
        if poly.geom_type != "Polygon" or not routes.asm.connected(
            group, routes.asm.connections(group, polys)
        ):
            stats["disconnected"] = stats.get("disconnected", 0) + 1
            continue
        local, validated = fit(poly.centroid)
        r = routes.decide(poly, local, validated, ret)
        gates = r["gates"]
        gates["vertical"] = r["drop"] >= routes.us.CFG["minimum_vertical_m"]
        misses = [k for k in gates if k in NON_SNOW and gates[k] is False]
        modes[mode] += 1
        failed.update(misses)
        if misses:
            binding[misses[0]] += 1
        if gates["steep"] and (top is None or ret > top):
            top = ret
        kinds = {classes[k] for k in group}
        identity = PREFIX[name] + ak.sha("+".join(group).encode())[:16].upper()
        r.update(
            parcel=" + ".join(group),
            snowrecon_id=identity,
            area=AREA[name],
            ak_region=REGION[name],
            ak_validation=profile["verdict"],
            deck="west-us",
            mode=mode,
            terrain_ready=ready(gates),
            winter_status="unknown",
            ownership="native_corporation"
            if "native_corporation" in kinds
            else "private_proxy"
            if "private_proxy" in kinds
            else "private",
            private_proxy="private_proxy" in kinds,
        )
        if not r["terrain_ready"] and not (
            r["tier"] in ("unverified", "discretion")
            and "shortfall" in r["calibration"]
        ):
            if not validated:
                r.update(tier="unverified", passed=False, binding_gate=misses[0])
            rejected.append(r)
            continue
        if not validated or r["private_proxy"]:
            r.update(
                tier="unverified",
                passed=False,
                binding_gate="ak_validation" if not validated else "private_proxy",
            )
        rows.append(r)
    rows.sort(key=lambda r: (-r["return_15_25_m"], r["parcel"]))
    sites = pass_sites(
        [{"passed": True, "parcel": r["parcel"].replace(" ", "")} for r in rows]
    )
    report = dict(
        **stats,
        **profile,
        routed=sum(modes.values()),
        routed_by_mode=modes,
        binding=binding,
        failed_gates=failed,
        max_nonsteep_return_m=top,
        terrain_ready=sum(r["terrain_ready"] for r in rows),
        shortfalls=sum(not r["terrain_ready"] for r in rows),
        distinct_sites=len(sites),
        passes=sum(r["passed"] for r in rows),
    )
    if (
        name == "fairbanks"
        and top is not None
        and top < routes.us.CFG["minimum_return_m"]
    ):
        report["finding"] = "No non-steep 150 m return in this Fairbanks sample."
    print(report, ak.guard(), flush=True)
    ak.save(ak.WORK / "report.json", report)
    ak.save(ak.WORK / "examples.json", [routes.card(r, polys, context) for r in rows])
    ak.save(ak.WORK / "rejections.json", rejected)
