"""Reconcile Run 134 without downloads or a dependency on a PR checkout."""

from collections import Counter
import json
from snowrecon_stale import changes
import snowrecon_p1_bnb as run
from snowrecon_p1_bnb import require, inputs, b


def validate(d):
    run.pinned("py")
    source = json.loads(run.pinned("json"))
    require(
        run.select(source) == (list(d["sites"]), d["selection"]), "selection replay"
    )
    m = d["manifest"]
    lots = d["lots"]
    require(m["run133"] == run.PIN and m["hashes"] == run.PINS, "P1 pins")
    require(len(m["downloaded"]) <= 4000 and len(m["jma"]) <= 150, "budget")
    registry = {p["url"]: p["sha256"] for p in b.read("scripts/snowrecon_moj2026.json")}
    for record in m["archives"].values():
        require(registry[record["url"]] == record["sha256"], "archive pin")
    book = b.read(inputs.REGISTRY_WORKLIST)
    for l in lots.values():
        require(
            l["pin"] in registry.values() and set(l["ref"]) == {"所在", "地番"},
            "public reference",
        )
    expected = list(
        dict.fromkeys(
            x["best"]
            for x in book["lots"].values()
            if x["priority"] == "P1" and x["best"] != "HB-035"
        )
    )
    require(
        [row["id"] for row in d["selection"]]
        == sorted(expected, key=lambda i: run.priority(book["sites"][i])),
        "priority log",
    )
    require(
        list(d["sites"])
        == [
            i
            for i in sorted(expected, key=lambda i: run.priority(book["sites"][i]))
            if min(book["sites"][i]["km"].values()) <= 60
        ][:12],
        "selection",
    )
    require("148237f25f0eafac" in d["sites"], "7511-13")
    total = Counter()
    sample = set()
    for key, s in d["sites"].items():
        require(len(s["travel"]) == 7 and len(s["tested"]) <= 3000, "site caps")
        prior = source["sites"][key]
        require(
            s["inventory"] == run.membership(prior["untested"])
            and s["original"] == prior["original"]
            and s["baseline"] == run.frontier(prior),
            "source inventory",
        )
        a = s["snow"]
        require(
            a
            == dict(
                mesh=a["mesh"],
                base_m=a["base_m"],
                **run.fit(
                    a["stations"], a["base_m"], a["mesh"]["G02-22"], a["required_cm"]
                )
            ),
            "JMA replay",
        )
        for x in a["stations"]:
            require(x["km"] <= 40 and x["source"] in m["jma"], "station pin")
        seen = set()
        order = {}

        def record(ids, ub, area):
            require(
                tuple(ids) not in seen
                and ids == sorted(set(ids))
                and len(ids) in (4, 5),
                "duplicate/size",
            )
            seen.add(tuple(ids))
            seq = [lots[str(i)] for i in ids]
            require(
                run.bound([l["native"] for l in seq]) == ub
                and area == sum(l["area"] for l in seq),
                "bound",
            )

        for ids, ub, area, reason in s["pruned"]:
            record(ids, ub, area)
            require(
                reason[0]
                in (
                    "seam",
                    "resort",
                    "allow_skithrough",
                    "sliver_review",
                    "forest_review",
                )
                and reason[0] not in s["needs"]
                and reason[1] in ids,
                "prune reason",
            )
            sample.add((key, tuple(ids), reason[0]))
        for ids, ub, area, n in s["budget_deferred"]:
            record(ids, ub, area)
            order[n] = (float("-inf") if ub is None else -ub, -area, ids)
        for code, r in s["tested"].items():
            ids = r["lots"]
            ub = r["relief_ub"]
            area = r["area_sum"]
            record(ids, ub, area)
            order[r["order"]] = (float("-inf") if ub is None else -ub, -area, ids)
            require(
                run.sha("+".join(lots[str(i)]["hash"] for i in ids).encode())[:16]
                == code,
                "block id",
            )
            require(
                (code in s["kept"]) == bool(r["gain"]) == (r["reason"] == "proposed"),
                "keep",
            )
            if code not in s["kept"]:
                continue
            require(
                not r["stops"]
                and r["audit"] == "ok"
                and r["coverage_ratio"] == 1
                and r["cat_max_deg"] <= 25
                and r["steep_test"]["verdict"] != "fail"
                and r["road_m"] <= 1000
                and len(r["travel"]) == 7,
                "gate",
            )
            require(
                set(r["needs"])
                <= {
                    dict(graded="return_graded", Kamikawa="Kamikawa v2").get(v, v)
                    for v in s["needs"]
                },
                "raised needs",
            )
            for i in ids:
                lot = lots[str(i)]
                require(
                    not run.resort(lot)
                    and i not in s["interfaces"]
                    and all(
                        t != "hoan" and (t != "kokuyu" or v[2] <= 5)
                        for t, v in lot["overlaps"].items()
                    ),
                    "interface",
                )
            values = run.objective(r)
            for k, v in values.items():
                previous = run.objective(s["original"])[k]
                require(
                    r["delta"][k]
                    == (
                        v - previous if v is not None and previous is not None else None
                    ),
                    "delta",
                )
            require(
                any(
                    s["baseline"][k] is not None
                    and v is not None
                    and v > s["baseline"][k]
                    for k, v in values.items()
                )
                or set(r["view"]["clear"]) - set(s["baseline"]["views"])
                or "simpler" in r["gain"],
                "objective",
            )
        for i in s["interfaces"]:
            require(run.resort(lots[str(i)]), "interface")
        for x in s["public_overlaps"]:
            require(
                x["decision"] == run.overlap(x["kind"], x["width_m"])
                and lots[str(x["lot"])]["overlaps"][x["kind"]]
                == [x["m2"], x["pct"], x["width_m"]],
                "public edge",
            )
        require(
            run.membership(seen) == s["inventory"]
            and len(seen) == s["count"]
            and len(order) == len(s["tested"]) + len(s["budget_deferred"])
            and [order[i] for i in range(1, len(order) + 1)] == sorted(order.values()),
            "ledger order",
        )
        total.update(
            dict(
                received=s["count"],
                tested=len(s["tested"]),
                pruned=len(s["pruned"]),
                deferred=len(s["budget_deferred"]),
                kept=len(s["kept"]),
            )
        )
    proofs = d["proofs"]
    require(len(set((x["site"], tuple(x["ids"])) for x in proofs)) >= 200, "sample")
    for x in proofs:
        require(
            any((x["site"], tuple(x["ids"]), k) in sample for k in x["extra"]),
            "sample drift",
        )
    require(total["received"] == 118394 and total["tested"] <= 25000, "inventory")
    return total


def check():
    d = json.loads(run.REPORT.read_bytes())
    require(
        changes(inputs.P1_BNB) == [] and run.packet(d) == run.CSV.read_text(),
        "stale report or packet",
    )
    print("12 sites", dict(validate(d)), len(d["proofs"]), "bound replays")


if __name__ == "__main__":
    check()
