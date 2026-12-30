"""Offline Colorado #351 control diagnosis. No changes to R0 or published tiers."""

import argparse
from collections import Counter
from datetime import date
import json
from pathlib import Path
import shutil
from unittest.mock import patch

import snowrecon_us_gates as us

sl = us.sl
SOURCE = us.ROOT / "docs/snowrecon_us/fs-edge/co/controls.json"
OUT = us.ROOT / "data/snowrecon_us_co_controls_diagnosis.json"
RADIUS = 1.5
DELTA = 30


def guard():
    free = shutil.disk_usage(us.ROOT).free
    if free < 5 * 2**30:
        raise RuntimeError("5 GiB guard")
    return free


def joins(sites, records, resolve=False):
    """Replicate NOAA -> unique SNTL, then reject repeated SNTL targets.

    Only prune ambiguous edges. A tie inside the tolerance stays unresolved.
    """
    matches = {k: [] for k in sites}
    for key, r in sorted(records.items()):
        candidates = []
        for k, s in sites.items():
            distance = sl.distance(s["point"], r["point"])
            if distance <= RADIUS:
                candidates.append(
                    (k, dict(ghcn_id=key, distance_km=distance, delta_m=abs(s["elev_m"] - r["elev_m"])))
                )
        eligible = [
            pair
            for pair in candidates
            if not resolve or len(candidates) == 1 or pair[1]["delta_m"] <= DELTA
        ]
        for k, m in candidates:
            matches[k].append(dict(m, unique_target=len(eligible) == 1 and eligible[0][0] == k))
    selected = {}
    for k, options in matches.items():
        valid = [m for m in options if m["unique_target"]]
        if resolve and len(valid) > 1:
            valid = [m for m in valid if m["delta_m"] <= DELTA]
        if len(valid) == 1:
            selected[k] = valid[0]["ghcn_id"]
    return selected, matches


def series(key, r, path):
    with patch.object(sl, "fetch", lambda name, url: path.read_text()):
        data = sl.ghcn((key, r["elev_m"]))
    years = Counter(d.year + (d.month >= 7) for d in data[2])
    complete = sorted(
        y for y, n in years.items() if y <= sl.END and n == (date(y, 7, 1) - date(y - 1, 7, 1)).days
    )
    return dict(sha256=us.file_digest(path), complete_seasons=complete, metric=sl.metric(data))


def audit(folder):
    cache = sl.CACHE
    paths = [cache / k for k in ("awdb-stations", "stations", "ghcnd-inventory.txt")]
    sites = {
        s["stationTriplet"]: dict(
            point=[s["latitude"], s["longitude"]],
            elev_m=s["elevation"] * 0.3048,
            begin=s["beginDate"],
            end=s["endDate"],
        )
        for s in json.loads(paths[0].read_bytes())
        if s["stateCode"] == "CO"
        and s["networkCode"] == "SNTL"
        and s["stationTriplet"].endswith(":SNTL")
    }
    records = {}
    for line in paths[1].read_text().splitlines():
        if line.startswith("USS") and line[38:40] == "CO":
            key, y, x, h, *_ = line.split()
            records[key] = dict(point=[float(y), float(x)], elev_m=float(h), snwd_period=None)
    with paths[2].open() as lines:
        for line in lines:
            if line[:11] in records:
                key, _, _, element, start, end = line.split()
                if element == "SNWD":
                    records[key]["snwd_period"] = [int(start), int(end)]
    for key, r in records.items():
        guard()
        p = cache / key
        r["supplement"] = not p.exists()
        r.update(series(key, r, p if p.exists() else folder / key))
    return sites, records, {p.name: us.file_digest(p) for p in paths}


def replay(row, sites, records, selected):
    stations = []
    exclusions = {}
    for k, s in sorted(sites.items()):
        if sl.distance((row["lat"], row["lon"]), s["point"]) > us.CFG["radius_km"]:
            continue
        if k not in selected:
            exclusions[k] = "no unique join"
        elif records[selected[k]]["metric"] is None:
            exclusions[k] = "insufficient complete seasons or missing end season"
        else:
            stations.append(dict(records[selected[k]]["metric"], id=k, ghcn_id=selected[k]))
    fit = us.fitted(stations)
    raw = sl.fit(stations)
    h = fit["floor_m"]
    vert = None if h is None else max(0.0, row["top_m"] - max(row["base_m"], h))
    # No new terrain. The recorded ski area is exact only at the original floor.
    acres = row["ski_ac_above_floor"] if h == row["floor_m"] else None
    gate, tier = us.floor_test(dict(vert_above_floor_m=vert, ski_ac_above_floor=acres))
    reasons = []
    if fit["n"] < 6:
        reasons.append("n < 6")
    if (fit["r2"] or 0) < 0.4:
        reasons.append("r² < 0.4")
    if raw["slope"] is not None and raw["slope"] <= 0:
        reasons.append("non-positive slope")
    if h is not None and acres is None:
        reasons.append("changed floor requires ski-area measurement")
    if tier == "fail":
        reasons.append("insufficient vertical or no ski area")
    return dict(
        fit,
        vertical_gate=us.gate(vert, us.CFG["minimum_vertical_m"]),
        stations=[s["id"] for s in stations],
        excluded=exclusions,
        slope=raw["slope"],
        floor_tier=tier,
        reasons=reasons,
        vertical_m=vert,
        vertical_margin_m=gate["margin"],
        r2_margin=us.gate(fit["r2"], 0.4)["margin"],
    )


def diagnose(sites, records, controls):
    before, matches = joins(sites, records)
    after, _ = joins(sites, records, True)
    unjoined = sorted(k for k, v in matches.items() if not v)
    ambiguous = sorted(k for k, v in matches.items() if v and k not in before)
    results = {}
    for name, row in controls.items():
        baseline = replay(row, sites, records, before)
        for key in ("n", "r2", "floor_m", "se_m", "floor_tier"):
            if baseline[key] != row[key]:
                raise ValueError((name, key, baseline[key], row[key]))
        results[name] = dict(
            **{k: row[k] for k in ("osm_way", "base_m", "top_m", "lat", "lon")},
            r0=baseline,
            diagnostic=replay(row, sites, records, after)
        )
    unresolved = [
        name for name, v in results.items() if v["diagnostic"]["floor_tier"] not in ("pass", "near")
    ]
    blocked = [
        name
        for name in unresolved
        if results[name]["diagnostic"]["floor_m"] is None
        or results[name]["diagnostic"]["floor_tier"] == "fail"
    ]
    terrain_pending = [name for name in unresolved if name not in blocked]
    changes = {k: v for k, v in after.items() if before.get(k) != v}
    return dict(
        ready_for_rerun=not unresolved,
        blocked=blocked,
        terrain_pending=terrain_pending,
        controls=results,
        verdict=(
            "Colorado blocked by snow evidence ("
            + " and ".join(
                name + " — " + ", ".join(results[name]["diagnostic"]["reasons"]) for name in blocked
            )
            + ")"
            if blocked
            else (
                "Colorado blocked by snow evidence (new ski-area measurement required)"
                if unresolved
                else "Colorado can rerun after join fix " + str(changes)
            )
        ),
        audit=dict(
            sites=sites,
            records=records,
            candidates=matches,
            r0=before,
            diagnostic=after,
            changes=changes,
            unjoined=unjoined,
            ambiguous=ambiguous,
            awdb_needed=len(unjoined),
            awdb_status="blocked, no requests",
            unmatched_ghcn=sorted(
                set(records) - {v["ghcn_id"] for group in matches.values() for v in group}
            ),
        ),
    )


def build(folder):
    free = guard()
    sites, records, digests = audit(folder)
    result = diagnose(sites, records, json.loads(SOURCE.read_bytes())["tests"])
    result.update(
        disk_preflight_bytes=free,
        source_sha256=dict(digests, controls=us.file_digest(SOURCE)),
        method=dict(
            daily_url="https://www.ncei.noaa.gov/pub/data/ghcn/daily/all/{ghcn_id}.dly",
            supplement="Place daily files missing from the snowline cache in --supplement, named by GHCN ID without extension.",
            control_rule="#351 tests vertical above the floor and positive ski acreage. It has no separate base + 150 cutoff or near band. No acreage extrapolation for changed floors.",
            radius_km=us.CFG["radius_km"],
            D_star=us.D_STAR,
            join_km=RADIUS,
            ambiguous_max_delta_m=DELTA,
            seasons=sl.SEASONS,
            end=sl.END,
            period="GHCN SNWD inventory years. Complete July–June winters counted from quality-screened daily records.",
            scope="Colorado SNTL and Colorado USS. Resolve only ambiguous matches with a single candidate within elevation tolerance. No synthetic records.",
        ),
    )
    raw = json.dumps(result, ensure_ascii=False, indent=2, allow_nan=False) + "\n"
    if (
        len(raw.encode())
        + sum(p.stat().st_size for p in folder.glob("USS*") if not (sl.CACHE / p.name).exists())
        >= 300 * 2**20
    ):
        raise RuntimeError("scratch guard")
    guard()
    OUT.write_text(raw)
    print(result["verdict"])


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--supplement", type=Path, default=us.ROOT / ".west/co-diag")
    build(parser.parse_args().supplement)
