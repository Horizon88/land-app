"""Check Run 113 without network. --replay additionally requires local field caches."""

import argparse
import copy
from collections import Counter
import json
import re
import snowrecon_lot_min as run
from snowrecon_lot_min import inputs, require, ROOT, sh


def validate(data):
    require(
        data["policy"] == run.policy() and data["empty_sources"] == run.EMPTY,
        "policy or source",
    )
    compared = copy.deepcopy(data["rows"])
    run.add_overlaps(compared)
    require(compared == data["rows"], "shared lot alternatives")
    seeds = run.seeds()
    require([s["id"] for s in seeds] == [r["id"] for r in data["rows"]], "seed census")
    for key, pin in data["native"].items():
        require(
            re.fullmatch(r"17/\d+/\d+", key) and re.fullmatch("[0-9a-f]{64}", pin),
            "native pin",
        )
    for s, r in zip(seeds, data["rows"]):
        base = run.parts(s)
        n = len(base)
        require(
            r["original"] == n and s["town"] == r["town"] and r["needs"] == s["needs"],
            "source",
        )
        trials = r["trials"]
        selections = [t["indices"] for t in trials]
        lengths = list(map(len, selections))
        require(
            len(trials) <= run.CAP
            and lengths == sorted(lengths)
            and len({tuple(ids) for ids in selections}) == len(trials),
            "order or cap",
        )
        for t in trials:
            ids = t["indices"]
            require(
                ids == sorted(set(ids))
                and 0 < len(ids) < n
                and ids[0] >= 0
                and ids[-1] < n,
                "proper subset",
            )
            geom = run.growth.shape([base[i] for i in ids])
            require(
                t["outline"] == run.c.digest(geom) and t["lots"] == len(ids),
                "trial geometry",
            )
            require(
                run.b.core.to_metres(geom, run.b.core.local_crs(geom)).area >= 30000,
                "minimum area",
            )
            require(t["gate"] not in ("limit", "repeat", "passed"), "unresolved trial")
        require(
            [z["size"] for z in r["sizes"]] == list(range(1, len(r["sizes"]) + 1)),
            "skipped size",
        )
        for z in r["sizes"]:
            gates = Counter(t["gate"] for t in trials if len(t["indices"]) == z["size"])
            require(
                z["gates"] == gates and sum(gates.values()) <= z["eligible"],
                "gate counts",
            )
            if z != r["sizes"][-1] or r["status"] == "none":
                require(sum(gates.values()) == z["eligible"], "untested smaller subset")
        require(all(n <= len(r["sizes"]) for n in lengths), "unreported trial size")
        missing = {key for t in trials for key in t.get("missing", [])}
        if trials:
            require(missing == set(r.get("missing", [])), "missing window keys")
        if r["status"] == "none":
            require(len(r["sizes"]) == n - 1, "incomplete search")
        elif r["status"] == "cap":
            require(len(trials) == run.CAP, "false cap")
        elif r["status"] == "dem1a_pending":
            require(
                r["missing"] and not set(r["missing"]) & data["native"].keys(),
                "pending keys",
            )
        else:
            site = r["site"]
            require(
                r["status"] == "reduced"
                and site["id"] == s["id"]
                and site["lot_count"] == lengths[-1]
                and site["reduced_from"] == n,
                "reduction",
            )
            require(
                set(site["needs"]) <= set(s["needs"])
                and site["pitch"] == run.label(lengths[-1]),
                "decision",
            )
            require(
                site["fingerprint"] == trials[-1]["outline"]
                and site["audit"]["hashes"]
                == [s["audit"]["hashes"][i] for i in selections[-1]],
                "audit lineage",
            )
            require(
                site["audit"]["status"] in inputs.PASSING
                and not site["audit"]["errors"]
                and not site["audit"]["fixes"],
                "audit",
            )
            require(
                site["snow"]["G02-22"]["verdict"] == "pass"
                and site["hoan_pct"] == site["kokuyu_pct"] == 0,
                "gates",
            )
            require(len(run.parts(site)) == lengths[-1], "whole lots")
            for i, p in zip(selections[-1], site["map"]["parcels"]):
                require(
                    run.audit.key(p) == run.audit.key(base[i][1])
                    and sh.geometry.shape(p["geometry"]).equals(base[i][0]),
                    "lot trace",
                )
        winners = [t for t in trials if t["gate"] in ("find", "discretion")]
        require(winners == (trials[-1:] if "site" in r else []), "first winner")


def check(replay=False):
    data = inputs.cached_payload(inputs.LOT_MIN)
    validate(data)
    require((ROOT / run.PACKET).read_bytes() == run.packet(data).encode(), "packet")
    from check_snowrecon_candidate_book import check as check_book

    check_book(inputs.cached_payload(inputs.CANDIDATE_BOOK))
    if replay:
        with run.offline():
            require(json.loads(run.fringe.encode(run.measure())) == data, "gate replay")
    print(
        len(data["rows"]),
        "groups",
        sum(len(r["trials"]) for r in data["rows"]),
        "trials",
        Counter(r["status"] for r in data["rows"]),
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--replay", action="store_true")
    check(parser.parse_args().replay)
