"""Run 147 coverage, claims, returned bases and road evidence."""

from snowrecon_r147_roads import *


def snapshot():
    belt.guard()
    old = read(inp.R146)
    graph0 = read(T / "graph")
    ids = graph0["ids"]
    index = {i: j for j, i in enumerate(ids)}
    stations0 = read(T / "stations")
    station_index = {(*x["point"], x["z"]): j for j, x in enumerate(stations0)}

    def ref(line):
        return station_index[(*line["line"][0], line["base_m"])]

    capped = {}
    for j, _, _, _ in read(T / "capped"):
        x = read(T / f"result-{j}")
        assert x["remaining"] == 0 and x["best"] < 145
        capped[j] = x
    cases = {}
    counts = collections.Counter()
    tests = []
    for neg, km, n, j, group in read(T / "order147"):
        x = read(result_file(j))
        item = dict(group=[index[k] for k in group], km=km, coarse=-neg)
        if "line" in x:
            refs = [[i, a, b, v, ref(l)] for i, a, b, v, l in x.pop("review", [])]
            qualifying = [
                u for i, a, b, v, u in refs if a >= 150 and b >= 135 and v >= 12
            ]
            eligible = [u for u in qualifying if stations0[u]["strict"]]
            for i, a, b, v, u in refs:
                if a >= 150 and b >= 135 and v >= 12 and stations0[u]["strict"]:
                    station = stations0[u]
                    if a > station.get("median", -1):
                        station.update(
                            median=a, p25=b, votes=v, configuration=j, pair=i
                        )
            counts["return passes"] += bool(qualifying)
            counts["snow passes"] += bool(eligible)
            counts["capped"] += bool(x["remaining"])
            counts["untested pairs"] += x["remaining"]
            counts["extended new sets"] += x["tested"] > 200
            counts["fits"] += 1
            counts["pairs"] += x["tested"]
            counts["bases"] += x["bases"]
            status = "return shortfall"
            if refs:
                status = "return review"
            if qualifying:
                status = "snow shortfall"
            if eligible:
                status = min(
                    (stations0[u]["road"]["status"] for u in eligible),
                    key=[
                        "road pass",
                        "road near miss",
                        "road unknown",
                        "road over 1300",
                    ].index,
                )
                if status == "road pass":
                    print("DOSSIER", j, group)
            item.update(**x, station=ref(x["line"]), review=refs, status=status)
            if x["best"] >= 145:
                item["reference"] = read(T / f"confirm{j}")
            tests.append((x["best"], j))
        else:
            status = x.get("constraint", x.get("reason", x.get("pending")))
            item.update(
                status=status,
                margin=x.get("margin"),
                limit=x.get("limit"),
                actual=x.get("actual"),
            )
            if "attempt" in x:
                for k, field, limit in [
                    ("cross", "cross_deg", 8),
                    ("land", "clearance_m", 10),
                    ("short", "length_m", 300),
                ]:
                    if status == k:
                        item.update(limit=limit, actual=x["attempt"][field])
                if status == "pitch":
                    item.update(
                        actual=[x["attempt"]["min_deg"], x["attempt"]["max_deg"]],
                        limit=[0, 30],
                    )
        counts[status] += 1
        cases[j] = item
    print(counts, flush=True)
    context = read(T / "context")
    for x in context["areas"].values():
        if "additional" in x:
            a = x["additional"]
            a["outcomes"] = collections.Counter(cases[j]["status"] for j in a["tests"])
    # Pin the exact road windows and record the public filters' sources.
    windows = set()
    for st in stations0:
        road0 = st["road"]
        if road0 and "radius" in road0:
            windows.update(road_keys(st["point"], road0["radius"]))
    roads0 = {k: digest(file(k)) for k in sorted(windows)}
    for p in STORE.glob("16-*"):
        roads0[p.name.replace("-", "/")] = digest(p)
    claims0 = read(T / "claims")
    status = collections.Counter(x["stop"] or "reopened" for x in claims0.values())
    counts0 = list(map(int, (T / "counts").read_text().split()))
    claims_total = counts0[-1] - len(read(T / "exceptions"))
    native0 = read(T / "bounds")
    z = np.array(
        [x or [np.nan, np.nan] for x in native0["values"]] + [[np.inf, -np.inf]]
    )
    q = np.memmap(T / "out", mode="r", dtype="int32").reshape(-1, 5)
    h = z[q, 1].max(1) - z[q, 0].min(1)
    h[list(map(int, read(T / "exceptions")))] = -1
    coverage = dict(
        unknown=int(np.isnan(h).sum()),
        low=int(((h >= 0) & (h < 145)).sum()),
        measured=len(cases),
    )
    assert sum(coverage.values()) == claims_total
    allocation = read(T / "allocation")
    held = "道有林 unresolved (municipal hold)"
    decision = [
        [
            "Public road over 1,000 through 1,300 m",
            0 if not counts["road near miss"] else None,
            counts["road near miss"],
            max(
                (
                    x["median"]
                    for x in stations0
                    if x["road"] and x["road"]["status"] == "road near miss"
                ),
                default=None,
            ),
            "measured at qualifying bases",
        ],
        [
            "道有林 hold",
            old["hectares"][held] + allocation[held],
            None,
            None,
            "held before assembly",
        ],
        [
            "Retained claims",
            old["hectares"]["claimed"] - sum(allocation.values()),
            None,
            None,
            "reserved before assembly",
        ],
        [
            "Wide snow rule",
            None,
            read(RESULT)["stats"]["widened"]["total"],
            None,
            "outside scope",
        ],
        ["Furano", 0, 0, None, "no strict cells"],
    ]
    out = dict(
        isolation=isolation(),
        coverage=dict(
            **read(T / "gaps"),
            pins=read(T / "pins"),
            unresolved=191595,
            resolved=0,
            resolvedPerKey={k: 0 for k in read(T / "pins")},
        ),
        capped=capped,
        graph=graph0,
        enumeration=counts0,
        exceptions=read(T / "exceptions"),
        priorClaims=old["claims"],
        allocation=allocation,
        land=status,
        excluded={i: x["stop"] for i, x in claims0.items() if x["stop"]},
        overlaps={i: x["overlaps"] for i, x in claims0.items() if "overlaps" in x},
        bounds=native0,
        coarse=read(T / "terms"),
        fresh=read(T / "fresh"),
        additionalGaps=read(T / "newgaps"),
        claimsTotal=claims_total,
        claimCoverage=coverage,
        cases=cases,
        counts=counts,
        stations=stations0,
        highest=sorted(tests, reverse=True)[:10],
        roads=roads0,
        newRoad=len(list(STORE.glob("16-*"))),
        context=context,
        top=old["mesh"]["top"],
        closures=old["closures"],
        decision=decision,
        controls=old["native"],
    )
    out["newDEM"] = sum(
        len(x)
        for x in [
            out["coverage"]["pins"],
            out["fresh"],
            out["additionalGaps"]["keys"],
            context["extra"],
        ]
    )
    assert not counts["road pass"], "Complete pass dossiers first"
    dump(inp.R147, inp.stamped(inp.R147, out))


if __name__ == "__main__":
    snapshot()
