"""Offline Run 120 reconciliation. --sources also checks both merged reports."""

import argparse
import json
import re
from collections import Counter

import snowrecon_niseko_midlot as run
from snowrecon_niseko_midlot import ROOT, inputs, require, sh, c
from snowrecon_stale import changes


def validate(d, sources=False):
    require(d["pins"] == json.loads(json.dumps(run.PINS)), "source pins")
    require(
        len(d["controls"]) == 3
        and set(d["controls"]) <= set(d["downloaded"])
        and len(d["downloaded"]) <= 3500
        and d["network_bytes"] <= 300_000_000
        and d["peak_bytes"] <= 400 * 1024**2,
        "limits",
    )
    require(
        set(d["downloaded"]) <= d["manifest"].keys()
        and all(
            run.native.KEY.fullmatch(k) and re.fullmatch("[a-f0-9]{64}", v)
            for k, v in d["manifest"].items()
        ),
        "tile hashes",
    )
    amx = run.b.read(inputs.RING115)
    require(
        all(d["manifest"][k] == amx["manifest"][k] for k in d["controls"]), "preflight"
    )
    reviews = [
        r
        for r in amx["rows"]
        if r["town"] == "古平町"
        and r["lot_count"] in (2, 3)
        and run.screen(r) == "steep"
    ]
    require(
        len(reviews) == 3
        and all(r["steep"] == 107.5 and not r.get("cat") for r in reviews),
        "steep review",
    )
    prior = run.b.read(inputs.VIEW_FIRST)
    require(
        d["targets"] == {k: v["point"] for k, v in prior["targets"].items()}, "targets"
    )
    seeds = {r["id"]: r for r in d["seeds"]}
    require(
        len(seeds) == 2 and run.SPECIAL in seeds and len(d["census"]) == 18, "scope"
    )
    if sources:
        sweep = run.snapshot("discretion_sweep")
        counts, cores = run.census(run.snapshot("fewlot"), amx, prior)
        require(counts == d["census"], "census")
        originals = [
            next(r for r in sweep["rows"] if r["outline"].startswith(run.SPECIAL)),
            *cores,
        ]
        require(
            [r["outline"] for r in originals] == [s["outline"] for s in d["seeds"]],
            "seeds",
        )
        _, banned = run.excluded(sweep)
        for r in d["variants"]:
            require(
                not (set(r["lots"]) - set(seeds[r["seed"]]["lots"])) & banned, "claimed"
            )
    shapes = {k: sh.geometry.shape(g) for k, g in d["shapes"].items()}
    require(all(c.digest(g) == k for k, g in shapes.items()), "parcel hashes")
    seen = set()
    count = Counter()
    for r in d["seeds"] + d["variants"]:
        keys = r["lots"]
        n = len(keys)
        require(
            n == len(set(keys)) == r["lot_count"] and frozenset(keys) not in seen,
            "duplicate",
        )
        seen.add(frozenset(keys))
        g = sh.union_all([shapes[k] for k in keys])
        require(
            c.digest(g) == r["outline"]
            and abs(
                run.b.core.to_metres(g, run.b.core.local_crs(g)).area / 10000 - r["ha"]
            )
            < 1e-7,
            "geometry",
        )
        require(
            r["coverage_ratio"] == 1
            and r["floor"] == "pass"
            and r["forest_clear"]
            and r["ski_clear"]
            and r["land"] in ("none", "notice")
            and r["station"]
            and r["road_m"] <= 1000
            and r["steep"] < inputs.STEEP_LIMIT
            and r["cat_grade"] <= 25,
            "nonvertical gates",
        )
        require(
            sorted(
                k
                for k, v in r["view"]["margins"].items()
                if v is not None and v >= inputs.MIN_VIEW_CLEARANCE_M
            )
            == r["view"]["clear"],
            "rays",
        )
        if "seed" in r:
            seed = seeds[r["seed"]]
            count[r["seed"]] += 1
            require(
                keys[: len(seed["lots"])] == seed["lots"]
                and 1 <= n - seed["lot_count"] <= 3
                and 4 <= n <= (8 if seed["id"] == run.SPECIAL else 6)
                and r["ha"] <= 3 * seed["ha"],
                "growth",
            )
            require(run.outcome(r)[0] == r["gate"] == "return", "binding gate")
        else:
            require(r["gate"] == "seed" and r["id"] == r["outline"][:12], "identity")
    # Replay each restriction using the published parcel and clipped geometry.
    for seed in seeds.values():
        hits = seed["overlaps"]
        require(
            set(hits)
            == {
                k
                for k, v in seed["neighbors"].items()
                if v in ("forest_or_farm", "land", "overlap_review")
            },
            "missing overlap",
        )
        for k, layers in hits.items():
            require(
                layers and len(layers) == len({h["source"] for h in layers}), "layers"
            )
            for h in layers:
                g = sh.geometry.shape(h["geometry"])
                require(
                    g.area > 0 and g.difference(shapes[k]).area < 1e-15,
                    "clip outside parcel",
                )
                expected = run.overlap_metrics(shapes[k], g)
                require(
                    all(
                        abs(h[field] - value) < 1e-7
                        for field, value in expected.items()
                    ),
                    "overlap metrics",
                )
            require(
                (seed["neighbors"][k] == "overlap_review")
                == any(h["review"] for h in layers),
                "sliver review",
            )
    rank = next(s for k, s in seeds.items() if k != run.SPECIAL)
    require(len(d["untested"]) == 11, "cap census")
    for r in d["untested"]:
        keys = r["lots"]
        group = frozenset(keys)
        require(
            r["seed"] == rank["id"]
            and keys[:3] == rank["lots"]
            and len(keys) == len(group)
            and 4 <= len(keys) <= 6
            and group <= shapes.keys()
            and group not in seen
            and r["reason"] == "25-variant cap",
            "untested group",
        )
        seen.add(group)
    require(len(seen) == 38, "distinct assemblies")
    kut = seeds[run.SPECIAL]
    require(len(kut["overlaps"]) == 4 and len(rank["overlaps"]) == 3, "neighbor census")
    require(
        [r["lots"] for r in d["diagnostics"]]
        == [kut["lots"] + extra for extra in run.diagnostic_groups(kut)],
        "Kutchan retests",
    )
    reached = [
        [k[:6] for k in r["lots"][6:]]
        for r in d["diagnostics"]
        if min(r.get("graded_3m") or 0, r.get("graded_5m") or 0) >= inputs.RETURN_MIN
    ]
    require(
        reached == [["d56d5c"], ["72a2f6", "d56d5c"]]
        and all(
            r["tbar"] is False and r["gate"] == "terrain_only" and not r["forest_clear"]
            for r in d["diagnostics"]
        ),
        "terrain checks",
    )
    for r in d["diagnostics"]:
        g = sh.union_all([shapes[k] for k in r["lots"]])
        review = any(kut["neighbors"][k] == "overlap_review" for k in r["lots"][6:])
        require(
            r["seed"] == run.SPECIAL
            and r["lot_count"] == len(r["lots"])
            and c.digest(g) == r["outline"]
            and r["hold"] == ("overlap_review" if review else "restricted_overlap")
            and r["gate"] not in ("pass", "discretion")
            and not r.get("audit"),
            "diagnostic isolation",
        )
    require(
        not kut["tbar"]
        and run.outcome(kut)[0] == "discretion"
        and "eligible" not in kut["neighbors"].values()
        and not count[run.SPECIAL],
        "Kutchan",
    )
    require(
        sum(count.values()) == 25
        and max(count.values()) <= 25
        and d["cost"] == run.cost(d),
        "cost",
    )
    require(not d["sites"] and not d["queue"], "no promotions")
    require(
        (ROOT / inputs.NISEKO_MIDLOT_PACKET).read_text() == run.packet(d)
        and (ROOT / inputs.NISEKO_MIDLOT_PENDING).read_text() == run.PENDING,
        "empty packets",
    )


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--sources", action="store_true")
    validate(
        json.loads((ROOT / inputs.NISEKO_MIDLOT).read_bytes()), p.parse_args().sources
    )
    require(changes(inputs.NISEKO_MIDLOT) == [], "stale")
    print("Run 120 · 18 towns · 2 seeds · 25 return holds · no finds")
