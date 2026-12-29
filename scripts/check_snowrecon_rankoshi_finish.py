"""Verify the Run 101 census, tile budgets, evidence and hand-off."""

import hashlib
import json
from collections import Counter

from check_snowrecon_niseko_g02_22 import privacy
from check_snowrecon_rankoshi_resume import check_sites
from snowrecon_rankoshi_finish import (
    CAPS,
    MB,
    PINS,
    R99,
    A,
    B,
    b,
    c,
    greedy,
    inputs,
    inventory,
    packet,
    prev,
    prior,
    require,
    scope,
)


def identity(r):
    return r["stage"], r.get("code", r.get("outline"))


def validate(group, seeds, result):
    slots, limit = CAPS[group]
    rows = result["rows"]
    roots = [r for r in rows if r["stage"] != "expansion"]
    require(Counter(map(identity, roots)) == Counter(map(identity, seeds)), "limit census")
    require(result["funnel"] == prev.funnel(rows), "funnel")
    require(result["slots"] <= slots and result["tiles"] <= limit, "budget")
    lookup = {identity(r): r for r in roots}
    work = []
    for r in seeds:
        actual = lookup[identity(r)]
        keys = {tuple(k) for k in actual["keys"]}
        require(keys and len(keys) == len(actual["keys"]), "invalid key list")
        if group == A:
            require(keys == c.tiles(b.cell(r["code"])), "cell keys")
        work.append((r.copy(), keys))
    cap = c.Budget(limit, slots)
    for row, (seed, _) in zip(roots, greedy(work, cap)):
        require(identity(row) == identity(seed), "greedy order")
        for k, v in seed.items():
            if k != "gate":
                require(json.loads(json.dumps(v)) == row[k], "seed drift " + k)
        fits = cap.reserve(set(map(tuple, seed["keys"])), 0)
        if group == A:
            require(
                row["gate"] == "limit" if not fits else row["gate"] in ("observed", "no data"),
                "survey gate",
            )
            if fits:
                require(0 <= row["coverage_ratio"] <= 1 and len(row["sha256"]) == 64, "native")
                if row["coverage_ratio"] == 1 and row["relief_m"] >= inputs.RETURN_MIN:
                    require("cell_msr" in row, "missing cell return")
        elif row["gate"] != "limit":
            require(fits and "coverage_ratio" in row, "unmeasured assembly")
        if row.get("native_only"):
            require(row["gate"] in {"geometry", "blocked"}, "early gate changed")
        if row["gate"] == "coverage" and row["coverage_ratio"] >= b.lidar.MIN_COVERAGE:
            require("bounds" in row["gaps"], "missing coverage bounds")
    if group == A:
        require(len(rows) == len(seeds) and len(cap.keys) == result["tiles"], "survey total")
    else:
        parents = {r["outline"] for r in roots if r["gate"] == "corridor"}
        require(all(r["parent"] in parents for r in rows if r["stage"] == "expansion"), "trim parent")


def verify_outlines(rows):
    _, work = inventory(scope()[1])
    rebuilt = {identity(r): keys for r, keys, *_ in work}
    for r in rows:
        if r["stage"] != "expansion":
            require(rebuilt[identity(r)] == set(map(tuple, r["keys"])), "MOJ key drift")
    print("Verified Run 101 belt geometry and tile sets", len(rebuilt))


def main(*, outlines=False):
    report = inputs.cached_payload(inputs.RANKOSHI_FINISH)
    require(report["pins"] == json.loads(json.dumps(PINS)), "source pins")
    native = report["native"]
    require(0 < report["cache_peak_bytes"] <= 400 * MB, "tile cache")
    for key, pin in native.items():
        require(key.startswith("17/") and (pin == "404" or len(pin) == 64), "native pin")
    require(len(native) <= sum(g["tiles"] for g in report["groups"].values()), "unbudgeted tile")
    for name, seeds in zip((A, B), scope()):
        group = report["groups"][name]
        validate(name, seeds, group)
        known = {tuple(k) for row in group["rows"] if row["gate"] != "limit" for k in row.get("keys", [])}
        missing = set(map(tuple, group["missing_z17"]))
        for x, y in known:
            require((native[f"17/{x}/{y}"] == "404") == ((x, y) in missing), "missing tile inventory")
        for x, y in group["missing_z17"]:
            require(native[f"17/{x}/{y}"] == "404", "missing z17")
        print(name, group["funnel"]["total"], group["slots"], "slots", group["tiles"], "keys")
    belt = report["groups"][B]
    if outlines:
        verify_outlines(belt["rows"])
    for key, pin in belt["road_tiles"].items():
        raw = b.scan.road_tile(key)
        require(pin == (hashlib.sha256(raw).hexdigest() if raw else "404"), "road pin")
    passed = {r["outline"]: (B, r) for r in belt["rows"] if r["gate"] in ("passed", "discretion")}
    sites = report["sites"]
    check_sites(sites, passed)
    require(
        not prior.book_hashes(sites).intersection(
            prior.book_hashes(prior.bounds.pinned(R99, *PINS[R99])["sites"])
        ),
        "Run 99 overlap",
    )
    require(packet(sites) == (inputs.ROOT / inputs.FINISH_PACKET).read_text(), "packet")
    for p in (
        inputs.RANKOSHI_FINISH,
        inputs.RANKOSHI_FINISH.replace(".json", ".html"),
        inputs.FINISH_PACKET,
    ):
        privacy((inputs.ROOT / p).read_text())
    print("Verified Run 101", len(sites), "audited preview sites")


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--outlines", action="store_true")
    main(**vars(parser.parse_args()))
