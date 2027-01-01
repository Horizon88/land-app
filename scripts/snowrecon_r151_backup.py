"""Read-only consolidation. Join only measured gates at the same base."""

from snowrecon_r151 import *


def backup():
    entries = {}
    audits = []

    def audit(run, pr, total, matched, why):
        audits.append(
            dict(
                run=run,
                pr=pr,
                total=total,
                matched=matched,
                remaining=total - matched,
                why=why,
            )
        )

    def add(
        keys,
        source,
        pr,
        ref,
        town,
        station,
        live,
        required,
        road,
        km,
        view,
        lift,
        travel,
        decision=None,
        label=None,
    ):
        key = tuple(sorted(keys))
        assert (
            station["median"] >= 150
            and station["p25"] >= 135
            and station["votes"] >= 12
        )
        assert (live < required) != (road > 1000)
        snow = live < required
        gap = required - live if snow else road - 1000
        line = {k: lift[k] for k in ("length_m", "gain_m", "avg_deg") if k in lift}
        row = dict(
            source=source,
            pr=pr,
            ref=ref,
            town=town,
            gate="live snow" if snow else "road",
            gap=gap,
            normalized=gap / (required if snow else 1000),
            median=station["median"],
            p25=station["p25"],
            votes=station["votes"],
            live=live,
            required=required,
            road=road,
            km=min(km.values()),
            view=view,
            decision=decision,
            label=label or ("live fail" if snow else "live pass"),
            lift=line
            or {"status": "qualifying pair, dimensions not stored at this base"},
            travel=travel,
            count=len(key),
        )
        if key in entries:
            old = entries[key]
            old.setdefault("also", []).append([source, pr, ref, gap])
            if not old["travel"]:
                old["travel"] = travel
            return
        entries[key] = row

    d = read(inp.TBAR_ROAD)
    audit(
        "139",
        497,
        len(d["ledger"]),
        0,
        "Fixed-base diagnostics are not complete joint tests. Use the remeasured free-base evidence.",
    )
    free = read(inp.FREE_BASE)
    history = read(inp.OTARU_R143)["backup"]["rows"]
    views = {x["id"]: x["view"]["clear"] for x in history}
    for k, x in free["cards"].items():
        if x["stops"] or not x["needs"]:
            continue
        v = x["snow"]["G02-12"]
        add(
            x["lots"],
            "140",
            507,
            k,
            x["town"],
            x["station"],
            v["cm"],
            v["v1"]["required_cm"],
            x["station"]["road_m"],
            x["km"],
            views.get(k),
            x["lift"],
            x["travel"],
            "hold" if x["town"] == "伊達市" else None,
        )
    audit(
        "140",
        507,
        len(free["rows"]),
        len(entries),
        "Other layouts lack a joint test, have multiple stops or pass the live gates.",
    )
    audit(
        "141",
        518,
        len(read(inp.SNOW_R141)["sites"]),
        0,
        "Station evidence only. Below floor at 壮瞥 does not change the live gate.",
    )
    audit(
        "142",
        531,
        len(read(inp.OTARU_R142)["rows"]),
        0,
        "小樽 wait. No new live single-gate failure.",
    )
    audit(
        "143",
        546,
        len(history),
        0,
        "Historical snow alternatives and views. Earlier shapes retained once.",
    )
    audit(
        "144",
        552,
        len(read(inp.R144)["screen"]),
        0,
        "Evidence audit. 伊達 hold preserved.",
    )
    d = read(inp.R145)
    assert all(
        min(t["median"], t["p25"], t["votes"]) < 0 and t["road"] < 0
        for x in d["ledger"]
        for p, t in x.get("trials", [])
    )
    audit(
        "145",
        558,
        len(d["ledger"]),
        0,
        "Every complete trial missed both road and return. Others stopped earlier.",
    )
    d = read(inp.R146)
    assert max(x[8] for x in d["ledger"] if x[4] == "fit") < 145
    audit(
        "146", 565, len(d["ledger"]), 0, "No qualifying return. Other gates incomplete."
    )
    d = read(inp.R147)
    a = read(inp.R148)
    q = read(inp.R149)
    for x in a["rows"]:
        j = x["id"]
        row = q["configurations"][j]
        z = a["stations"][row["base"]]
        assert (
            row["base"] == x["closest"]
            and z["strict"]
            and z["road"]["m"] == row["public"]
        )
        add(
            row["group"],
            "148",
            580,
            j,
            "赤井川村",
            dict(row, votes=z["votes"]),
            z["mesh"]["G02-12"],
            z["required"],
            row["public"],
            x["km"],
            x["view"]["clear"],
            q["choices"]["c"]["line"] if j == "3555227" else {},
            x["travel"],
            "road review" if j == "3555227" else None,
            "strict-robust",
        )
    n = len(a["rows"])
    audit(
        "147",
        574,
        len(d["cases"]),
        n,
        "All road misses joined to Run 148. Remaining cases lack a full gate set.",
    )
    audit("148", 580, n, n, "Nearest confirmed public road per shape, 16-grid returns.")
    audit(
        "149",
        586,
        len(q["trials"]),
        1,
        "One road review already counted in Run 148. Other subsets stopped earlier.",
    )
    audit("150", 593, 2, 2, "Two approaches, same Run 149 shape. No new candidate.")
    import snowrecon_hok_b71 as b

    ids = b.eligible(read(inp.HOK_B71_CENSUS))
    first = read(inp.HOK_B71)
    travel = {x["id"]: x["travel"] for x in first["cards"]}
    n = 0
    for x in first["ledger"]:
        if x.get("stage") != "road":
            continue
        z = x["trials"][x["selected"]]
        if z["median"] < 150 or z["p25"] < 135 or z["votes"] < 12:
            continue
        n += 1
        y = x["base"]
        add(
            [ids[i] for i in x["group"]],
            "B71.1",
            570,
            x["id"],
            read_town(ids[x["group"][0]]),
            z,
            y["mesh"]["G02-12"],
            y["required"],
            z["road"]["m"],
            x["km"],
            x["view"]["clear"],
            x["line"],
            travel.get(x["id"]),
            label=x["label"],
        )
    audit(
        "B71.1",
        570,
        len(first["ledger"]),
        n,
        "Exclude discretion plus road, voids and incomplete gate sets.",
    )
    for num, pr, path in [(2, 577, inp.HOK_B71_R2), (3, 588, inp.HOK_B71_R3)]:
        a = read(path)
        audit(
            "B71." + str(num),
            pr,
            sum(a["stages"].values()),
            0,
            "Snow stops lack confirmed passing road evidence. Other outcomes lack complete gates.",
        )
    a = json.loads(pinned(AFTER, "docs/snowrecon_hok_b71_r4.json"))
    n = 0
    for x in a["covers"]:
        if x["status"] != "road review":
            continue
        n += 1
        z = x["trial"]
        y = z["base"]
        assert x["road"]["exact"]
        v = next((c for c in a["cards"] if c["block"] == x["block"]), None)
        add(
            x["lots"],
            "B71.4",
            597,
            x["id"],
            x["town"],
            z,
            y["mesh"]["G02-12"],
            y["required"],
            x["road"]["m"],
            belt.distances(sh.union_all([sh.geometry.shape(g) for g in x["members"]])),
            v["view"]["clear"] if v else None,
            x["lift"],
            x["travel"],
            label=z["label"],
        )
    audit(
        "B71.4",
        597,
        len(a["covers"]),
        n,
        "Covers only. Two miss both road and return. Prior footprints merged by lot set.",
    )
    audit(
        "151",
        None,
        len(read(T / "census")["queue"]),
        0,
        "No qualifying return. No public road test triggered.",
    )
    return dict(
        rows=sorted(entries.values(), key=lambda x: (x["normalized"], x["ref"])),
        audit=audits,
    )


@lru_cache(None)
def census():
    return read(inp.HOK_B71_CENSUS)


def read_town(i):
    d = census()
    return d["towns"][d["lots"][i]["code"]]["town"]


if __name__ == "__main__":
    dump(T / "backup", backup())
