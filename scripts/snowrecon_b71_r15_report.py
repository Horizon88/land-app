"""Publish row-level audit, response pins, ranked misses and dependent surveys."""

from snowrecon_b71_r15_dossier import *
from snowrecon_b71_r15_evidence import evidence15


def publish():
    configure15()
    log = read(W / "order")
    assert read(W / "used17") == [x["key"] for x in log]
    roads = read(W / "roads15")
    survey = {}
    incomplete = {}
    trials = candidates()
    for h, r in roads.items():
        if r["verdict"] in ("survey pass", "road review"):
            survey[h] = read(W / ("survey" + h))
        elif r["verdict"] == "unresolved (road)":
            trial = read(W / ("test" + h))
            q = trials[h]
            lower = min(x["lower"] for x in r["roads"])
            t = trial["votes"][r["best"]]
            incomplete[h] = dict(
                k=q["k"],
                group=q["retained"],
                lower=lower,
                excessBound=max(0, lower - 1000),
                median=t["median"],
                p25=t["p25"],
                votes=t["votes"],
                lift=trial["lines"][r["best"]],
                snow=t["base"],
                replay=replay15(q, trial),
                status=(
                    "road review · exact distance unresolved"
                    if lower > 1000 and not r["shortfall"]
                    else "unresolved road gate"
                ),
            )
    towns = {}
    total = {name: Counter() for name in ["before", "after", "gate", "reasons"]}
    close = []
    waiting = defaultdict(Counter)
    for k in base15()["pins"]:
        a, top = reconcile(k)
        windows = {}
        for r in a["pool"]:
            r[1] = windows.setdefault(tuple(r[1]), len(windows))
            if r[3].get("reason") == "missing keys":
                r[3] = None
        a["windows"] = list(windows)
        towns[k] = a
        close += top
        for field in total:
            total[field].update(a[field])
        for u, demand, finishes in a.pop("remaining"):
            waiting[u].update(demand=demand, completed=finishes)
        print(k, a["after"], flush=True)
    assert all(sum(v.values()) == 655757 for v in total.values())
    for h, r in roads.items():
        if r["verdict"] == "unresolved (road)":
            for key in {x["needed"] for x in r["roads"] if "needed" in x}:
                waiting[key].update(demand=1, completed=0)
    remaining = sorted(
        [[u, d["demand"], d["completed"]] for u, d in waiting.items()],
        key=lambda x: (-x[2], -x[1], x[0]),
    )
    y = read(W / "yuzawa")
    for h, q in y["rows"].items():
        d = read(W / ("test" + h))
        q.update(compact(d), verdict=roads[h]["verdict"] if h in roads else d["verdict"])
    pools = facilities()
    for x in incomplete.values():
        x["travel"] = travel(x["snow"]["point"], pools)
    frontier = []
    for i, (_, h, q) in enumerate(sorted(close)[:20]):
        d = read(W / ("test" + h))
        a = dict(q, **compact(d))
        if i < 10:
            a["replay"] = replay15(q, d)
        points(d)
        b = d["votes"][d["selected"]]["base"] if "selected" in d else d["reference"]
        if d.get("review", {}).get("snow"):
            b = d["review"]["snow"]
        a.update(
            snow=b,
            travel=travel(b["point"], pools),
            basis="measured base" if "selected" in d or "review" in d else d["basis"],
        )
        frontier.append(a)
    extras = {}
    for k in towns:
        shrink = read(W / ("shrink" + k))
        if shrink["roots"]:
            for h, q in shrink["extras"].items():
                p = W / ("test" + h)
                if p.exists():
                    d = read(p)
                    q.update(compact(d), verdict=roads[h]["verdict"] if h in roads else d["verdict"])
                else:
                    q.update(verdict="unresolved (native coverage)")
            extras[k] = shrink
    tested = {u for r in roads.values() for rr in r["roads"] for u in rr["tested"]}
    used = read(W / "used16") if (W / "used16").exists() else []
    schema = dict(
        row="Municipality + zero-based original #673 stops, then cases. Read the pinned gzip file in that order. Hashes identify whole lots. Exact original outcomes remain there, with #685 updates and #694 vertical checks taking precedence. History joins match town and group. Only identical geometry may replace a terminal result.",
        prior="C complete, O runnable offline, K needs native or road data including recorded voids. One character per set.",
        final="One character per set. Look up [verdict, controlling gate, reason] in labels. Land checked before geometry. Later gates after a stop are untested. Road follows shrink. A road review cannot be a lead.",
        bounds="[row, component, bound, actual]. Area threshold 6000 + 100π m². Box and span 300 m. Contributor span 150 m. Failure margin is threshold minus actual. Bounds for untouched sets remain in the gzip.",
        pieces="row to [component or null for whole, pool index] pairs. Choice is zero-based, default first. Successful pieces outrank unresolved pieces, then failures. Test no bridge between pieces.",
        pool="[geometry digest, window index, all keys present offline, result]. Null result means missing DEM1A before relief. Windows index the town keys. Missing gives outstanding indices. Void results require new coverage of that window. Road evidence indexed by geometry digest.",
        remaining="[key, demand, immediate completions]. Includes next road-ring needs separately from native lists. Empty products stay unresolved and are never requested again.",
    )
    report = dict(
        schema=schema,
        incompleteRoads=incomplete,
        totals=total,
        log=log,
        roadKeys=used,
        roadPins={u: hashfile(locate15(u)) for u in sorted(tested | set(used)) if locate15(u).exists()},
        responses={x["key"]: info(locate15(x["key"])) for x in log},
        remaining=remaining,
        frontier=frontier,
        survey=survey,
        roads=roads,
        shrink=extras,
        yuzawa=y,
        controls=read(T / "checks14"),
        snow=fourteen()["snow"],
        land=fourteen()["field102"],
        scope=separation(),
        pins=base15()["pins"],
        towns=towns,
        **evidence15()
    )
    print(total, len(remaining), len(survey), flush=True)
    write(P15 + ".json", report)


if __name__ == "__main__":
    publish()
