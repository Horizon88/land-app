"""PNW assembly preflight and cached snow-evidence backup. No ranking writes."""

import json
import shutil
from collections import Counter
from unittest.mock import patch

import snowrecon_or_gaps as gaps
import snowrecon_pnw_sweep as pnw
from snowrecon_inputs import stamped
from snowrecon_pnw_sweep import us

ROOT = pnw.OUT.parent
OUT = ROOT / "pnw-assemblies"
WORK = pnw.WORK.parent / "pnw-assemblies"
PRODUCT = "docs/snowrecon_us/pnw-assemblies/shadow_dossier.json"
DECKS = (
    "pnw-sweep",
    "pnw-recovery",
    "wa-west",
    "south-cascades",
    "warners-east-cascades",
)
GIB = 2**30
# The planner supplied regional counts, not survey coordinates for every area.
PROBES = [
    ("Olympics", None, None, [2, 4], None, None, None),
    ("Siskiyou OR", 42.10, -123.2, 2, None, None, None),
    ("Kalmiopsis", None, None, 1, None, None, None),
    ("Strawberry Mountains", 44.30, -118.7, 5, 0.23, None, None),
    ("Wallowa high", 45.25, -117.3, 5, 0.04, None, None),
    ("Ochoco", None, None, 2, None, None, None),
    ("Hart Mountain", None, None, 0, None, None, None),
    ("Mount Baker west", 48.80, -121.9, None, None, 475, 257),
    ("Mount Baker north", 48.95, -121.6, None, None, 911, 109),
]


def read(path):
    return json.loads(path.read_bytes())


def deck(slug):
    return read(ROOT / slug / "index.json")["rows"]


def eligible(row):
    gate = row["binding_gate"]
    return (
        row["floor_m"] is not None
        and row["floor_verdict"] == "pass"
        and gate not in ("floor", "steep")
        and (
            row["tier"] in ("near", "discretion")
            or (
                row["tier"] == "fail"
                and gate in ("vertical", "capacity", "intermediate")
            )
        )
    )


def seeds():
    rows = []
    excluded = {}
    for slug in DECKS:
        counts = Counter()
        for r in deck(slug):
            if not eligible(r):
                counts[
                    r["binding_gate"]
                    if r["binding_gate"] in ("floor", "steep")
                    else "other"
                ] += 1
                continue
            rows.append(
                {
                    "deck": slug,
                    "snowrecon_id": r["snowrecon_id"],
                    "parcel": r["parcel"],
                    "county": r["county"],
                    "cell": int(r["zone"].removeprefix("cell-")),
                    "tier": r["tier"],
                    "binding_gate": r["binding_gate"],
                    "floor_m": r["floor_m"],
                    "vert_above_floor_m": r["vert_above_snowline_m"],
                }
            )
        excluded[slug] = {k: counts[k] for k in ("floor", "steep", "other")}
    return {"rows": rows, "excluded": excluded}


def plan(seed_data):
    masks = {v["cell"]: v for v in read(pnw.OUT / "mask.json")["rows"]}
    cells = sorted({r["cell"] for r in seed_data["rows"]})
    # Serial cell processing. Budget elevation + slope (float32), two byte masks,
    # and one packed mask per cell. This estimates array payload, not process RSS.
    pixels = [masks[c]["shape"][0] * masks[c]["shape"][1] for c in cells]
    return {
        "status": "pending",
        "minimum_free_bytes": 5 * GIB,
        "scratch_limit_bytes": 2 * GIB,
        "estimated_bytes": max(pixels) * 10 + sum((p + 7) // 8 for p in pixels),
        "cells": cells,
        "seeds": seed_data["rows"],
        "minimum_shared_m": 20,
        "max_parcels": 5,
        "planner_probes": [
            dict(zip(("area", "lat", "lon", "n", "r2", "floor_m", "se_m"), v))
            for v in PROBES
        ],
    }


def targets():
    shadow = read(ROOT / "or-gaps/shadow.json")
    baker = next(r for r in deck("east-or") if r["parcel"] == "10S43E02300")
    for v in shadow["cards"] + shadow["sites"]:
        if not any(t["shadow_tier"] == "pass" for t in v["rungs"]):
            continue
        if v["state"] == "OR":
            if v.get("snowrecon_id") != baker["snowrecon_id"]:
                raise ValueError("Review changed Oregon sites")
            fit = read(ROOT / "east-or-evidence/index.json")["cards"][
                v["snowrecon_id"]
            ]["R0"]
            v["R0"] = {
                "fit": {k: fit[k] for k in ("n", "r2", "floor_m", "se_m")},
                "shadow_tier": baker["tier"],
                "binding_gate": baker["binding_gate"],
                "vert_above_floor_m": baker["vert_above_snowline_m"],
            }
        yield v


def cached(name, url):
    return (us.sl.CACHE / name).read_text()


def evidence(v):
    with (
        patch.dict(us.CFG["diagnostics"]["crests"], cascades=gaps.CREST),
        patch.object(us.sl, "fetch", cached),
    ):
        ladder = us.station_ladder(v["lat"], v["lon"], v["state"], v["crest"])
    rungs = []
    for key, t in zip(("R0", "R1", "R2"), [v["R0"], *v["rungs"]]):
        fit = ladder[key]
        if t.get("rung", key) != key or gaps.ledger.diagnostic(fit) != t["fit"]:
            raise ValueError(("fit changed", v["parcel"], key))
        stations = [
            {"id": s["id"], "coop": s["id"].startswith("USC")} for s in fit["stations"]
        ]
        rungs.append(
            dict(
                diagnostic=True,
                rung=key,
                stations=stations,
                **t["fit"],
                **{
                    k: t[k]
                    for k in ("shadow_tier", "binding_gate", "vert_above_floor_m")
                },
            )
        )
    return dict(
        diagnostic=True,
        rungs=rungs,
        **{k: v[k] for k in ("county", "state", "parcel", "lat", "lon", "m2")},
    )


def groups(rows):
    result = {}
    for state in ("OR", "WA"):
        result[state] = {}
        for rung in ("R1", "R2"):
            passed = [
                {
                    "passed": True,
                    "parcel": "+".join(
                        r["county"] + ":" + pid.strip()
                        for pid in r["parcel"].split("+")
                    ),
                }
                for r in rows
                if r["state"] == state
                and any(
                    t["rung"] == rung and t["shadow_tier"] == "pass" for t in r["rungs"]
                )
            ]
            result[state][rung] = pnw.sweep.swan.pass_sites(passed)
    return result


def disk():
    free = min(shutil.disk_usage(p).free for p in (WORK, ROOT))
    size = sum(f.stat().st_size for f in WORK.rglob("*") if f.is_file())
    if size >= 2 * GIB:
        raise RuntimeError("Scratch limit")
    return free, size


def main():
    WORK.mkdir(exist_ok=True)
    free, size = disk()
    print("Preflight bytes", free, "scratch", size, flush=True)
    if free < 5 * GIB:
        print("Assembly run aborted. Cached diagnostic backup only.")
    rows = [evidence(v) for v in targets()]
    data = {"diagnostic": True, "rows": rows, "sites": groups(rows)}
    seed_data = seeds()
    resume = plan(seed_data)
    OUT.mkdir(exist_ok=True)
    pnw.save(OUT / "seeds.json", seed_data)
    pnw.save(OUT / "plan.json", resume)
    pnw.save(OUT / "shadow_dossier.json", stamped(PRODUCT, data))
    print(len(rows), len(seed_data["rows"]), disk())


if __name__ == "__main__":
    main()
