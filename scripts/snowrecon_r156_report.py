"""Growth frontier and immutable exclusions. No selected site."""

from snowrecon_r156_roads import *


def archive_audit():
    r4 = read(inp.HOK_B71_R4)
    cc = read(inp.HOK_B71_R4_CENSUS)
    f = read(inp.R152)["frontier"]
    assert all(
        len(cc["groups"][int(x["block"])]) >= 5
        or x["snow"]["live"] != "pass"
        or x["medianGap"] > 30
        for x in f
    )
    two = read(inp.HOK_B71_R2)
    three = read(inp.HOK_B71_R3)
    assert all(x["cover"]["available"] == 0 for x in two["frontier"])
    assert all(x["base"]["live"] != "pass" for x in three["frontier"])
    return dict(
        r155=[
            dict(
                block=x["block"],
                count=x["count"],
                margin=x["margin"],
                gate=x["reason"],
                snow=x["snow"]["live"],
            )
            for x in u["cards"]
        ],
        r154=[
            dict(
                block=x["block"],
                count=x["count"],
                margin=x["margin"],
                gate=x["reason"],
                snow=x["snow"]["live"],
            )
            for x in previous["cards"]
        ],
        r152=[
            dict(
                block=x["block"],
                lots=len(cc["groups"][int(x["block"])]),
                medianGap=x["medianGap"],
                p25Gap=x["p25Gap"],
                snow=x["snow"]["live"],
            )
            for x in f
        ],
        r151=Counter(x["gate"] for x in read(inp.R151)["backup"]["rows"]),
        lane4=[
            dict(
                id=x["id"],
                status=x["status"],
                lots=len(x["group"]),
                road=x["road"]["m"],
            )
            for x in r4["covers"]
        ],
        lane2={x["id"]: x["cover"]["uncovered_m2"] for x in two["frontier"]},
        lane3={x["id"]: x["base"]["live"] for x in three["frontier"]},
    )


def report():
    data = read(T / "roads")
    data["audit"] = archive_audit()
    results = read(T / "trials")
    assert set(results) == set(data["sets"])
    for k, t in data["sets"].items():
        y = results[k]
        t.update(y)
        if y["gate"] in ("land", "short"):
            t["limit"] = 10 if y["gate"] == "land" else 300
            t["actual"] = t["limit"] - t["margin"]
        assert t["margin"] > 0 and t["gate"] in ("gain", "average", "land", "short")
        t["voidPixels"] = sum(data["parcels"][i]["missing"] for i in t["lots"])
        t["status"] = "fail"

    def score(k):
        x = data["sets"][k]
        return (x["margin"] / x["limit"], len(x["lots"]), k)

    def replay_one(k):
        t = data["sets"][k]
        g = sh.union_all([gs[i] for i in t["lots"]])
        fit = test(g)
        assert fit["gate"] == t["gate"] and fit["margin"] == t["margin"], (k, fit, t)
        if "line" in fit:
            t.update(line=fit["line"], base_m=fit["base_m"])
        assert all(t[j] == v for j, v in steep(g).items())

    data["replayed"] = sorted(results, key=score)[:10]
    for k in data["replayed"]:
        replay_one(k)
    print("replay OK")
    cards = []
    rows = data["rows"]
    order = sorted(
        rows,
        key=lambda h: (
            seeds[h]["margin"],
            int(seeds[h]["km"] // 10),
            not rows[h]["view"]["clear"],
            h,
        ),
    )
    for h in order:
        x = rows[h]
        x.update(seeds[h])
        x["best"] = min(x["growth"], key=score)
        top = data["sets"][x["best"]]
        if "line" not in top:
            replay_one(x["best"])
        x["sameGate"] = min(
            (k for k in x["growth"] if results[k]["gate"] == x["gate"]),
            key=score,
            default=None,
        )
        ha = Counter()
        for k, contact in x["contacts"].items():
            v = data["parcels"][k]
            contact.update(above=v["high"] - x["high"], below=x["low"] - v["low"])
            for stop in v["stops"]:
                ha[stop] += v["area"] / 10000
            if not contact["connected"]:
                ha["unbridged gap"] += v["area"] / 10000
        x["blockedHa"] = ha
        cards.append(dict(id=h, point=x["line"][0]))
    best = {x["best"]: data["sets"][x["best"]] for x in rows.values()}
    for k, t in best.items():
        pt = t["line"][0]
        t["road"] = rep.road(pt, data["pins"], False)
        t["snow"] = m.snow(
            pt, t["base_m"], "Shiribeshi", depths([opp.snow.mesh_code(*pt[::-1])])
        )
    # Share evidence only at an identical diagnostic origin and elevation.
    bases = {}
    seen = {}
    values = depths(
        {
            opp.snow.mesh_code(*t["line"][0][::-1])
            for t in data["sets"].values()
            if t.get("line")
        }
    )
    for k, t in data["sets"].items():
        if not t.get("line"):
            assert t["previous"] is not None
            continue
        pt = t["line"][0]
        index = (*pt, t["base_m"])
        key = seen.setdefault(index, k)
        t["diagnosticRef"] = key
        if key not in bases:
            bases[key] = dict(
                id=key,
                point=pt,
                road=rep.road(pt, data["pins"], False),
                snow=m.snow(pt, t["base_m"], "Shiribeshi", values),
            )
    travel(cards + list(bases.values()), [])
    data["diagnostics"] = bases
    for card in cards:
        rows[card["id"]]["travel"] = card["travel"]
    data.update(
        order=order,
        controls=read(T / "controls"),
        closed=u["closed"],
        anchors=[x for x in u["cards"] if x["block"] in ("H8003", "H1518")],
        holds={
            i: dict(
                reason="no DEM1A at source", prior=x["cause"], coverage=x["coverage"]
            )
            for i, x in u["results"].items()
        },
        archiveDecision=u["archives"]["towns"],
        summary=Counter(x["gate"] for x in results.values()),
        intersection=[],
    )
    print(
        data["summary"],
        len({x["best"] for x in rows.values()}),
        Counter(data["sets"][x["best"]]["gate"] for x in rows.values()),
    )
    remote = "9e33ce8d4d85f436928eb6ab17098853fb40f1c6"
    lane = json.loads(pinned(remote, "docs/snowrecon_b71_r8_sets.json"))
    active = set(data["parcels"])
    assert not active.intersection(lane["ids"])
    data.update(lane8=remote, reserved=len(lane["ids"]))
    from snowrecon_r156_discretion import examine

    examine(data)
    dump(T / "report", data)
    dump(inp.R156, inp.stamped(inp.R156, data))


if __name__ == "__main__":
    report()
