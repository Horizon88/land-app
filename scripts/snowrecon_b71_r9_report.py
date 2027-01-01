"""Publish one current verdict per hill, retaining exact evidence and search limits."""

from snowrecon_b71_r9_lots import *
from snowrecon_b71_r7_report import decide
from snowrecon_hok_b71_measure import label
import snowrecon_inputs as inp


def compact(d):
    return [
        dict(
            lift=l,
            metrics={k: v for k, v in t.items() if k != "reference"},
            trackHash=fingerprint(t["reference"]),
        )
        for l, t in zip(d.pop("lines"), d.pop("votes"))
    ]


def parcel(k, d, a, lots):
    verified(a["name"])
    assert not set(a["lots"]) & set(read(F)["reserved"])
    members = sum(t["member"] for t in a["lots"].values())
    p = dict(
        file=a["name"],
        count=a["count"],
        members=members,
        eligible=len(a["ids"]),
        neighbours=len(lots) - members,
        buildings=sum(t["layers"].get("building", {}).get("m2", 0) for t in a["lots"].values()),
        stops=Counter(),
        best={},
        liftOutsideM=a["liftOutsideM"],
        returnOutsideM=a["returnOutsideM"],
    )
    d.update(parcel=p, verdict="terrain-ready · no qualifying lot set")
    if not members:
        d.update(
            verdict="terrain-ready · unplaced cadastre",
            reason="大字中土 · 13 of 13 matching sheets use 任意座標系. cadastre not georeferenced; placement would need 公図 (registry), which is out of scope.",
        )
        return
    p["growth"] = [t["geometry"] for t in lots.values() if not t["member"] and not t["stop"]]
    geo = [shape(lots[h]["geometry"]) for h in a["ids"]]
    p["overlap"] = (
        sum(t["area"] for t in a["lots"].values() if not t["stop"])
        - core.to_metres(sh.union_all(geo), 32654).area
    )
    a["fits"] = {}
    for i, (group, length, drop) in enumerate(a["tests"]):
        if length < 300:
            reason, value = "length", length
        elif drop is not None and drop < 145:
            reason, value = "relief", drop
        else:
            t = read(T / ("alignment" + str(i)))
            assert k == AX and t["verdict"] == "fail" and t["reason"] == "cross"
            a["fits"][i] = t
            reason, value = "cross", t["actual"]
        p["stops"][reason] += 1
        better = min if reason == "cross" else max
        p["best"][reason] = better(value, p["best"].get(reason, value))
    if a["fits"]:
        i = min(a["fits"], key=lambda j: a["fits"][j]["margin"])
        t = a["fits"][i]
        d.update(
            reason=f"Three parcel sets reached lift testing. Best cross-slope {t['actual']}° exceeds 8° by {t['margin']}°. No return could be tested on those lots."
        )
    else:
        i = max(range(len(a["tests"])), key=lambda j: (a["tests"][j][1], a["tests"][j][2] or 0))
        d.update(
            reason=f"Longest usable span is {a['tests'][i][1]} m, short of 300 m by {300-a['tests'][i][1]} m. No lift fits, so parcel gain and return are unavailable."
        )
    group, length, drop = a["tests"][i]
    p.update(
        span=length,
        relief=drop,
        geometry=[mapping(geo[j]) for j in group],
        indices=group,
        maxRelief=max(v for _, _, v in a["tests"] if v is not None),
    )
    if d.get("discretion"):
        d["reason"] = (
            f"Median misses by {d['discretion']} m. Discretion cannot be applied. " + d["reason"]
        )


def publish():
    setup()
    disk()
    hills = read(C9)["rows"]
    voids = read(T / "voids")
    roads = read(T / "roads")
    bounds = {**read(T / "bounds"), **read(T / "axbounds")}
    lots = {**read(P + "_lots.json"), AX: read(T / "axscreen")}
    trials = {}
    keys = set()
    for k, prev in list(rows.items()):
        if k == cap:
            d = read(T / "capResult")
            d.update(road=roads[k][0], reference=d["vote"]["base"], basis="tested lift base")
            assert d["road"]["base"] == d["reference"]["point"]
            trials[k] = [
                t for i in range(1000, 2367, 200) for t in compact(read(T / ("batch" + str(i))))
            ]
        elif k in hills or k in gaps:
            d = read(T / (k if k in hills else "gap" + k))
            d.update(archive=prev["archive"], code=prev["code"])
            if k in roads:
                d["road"] = decide(d, roads[k])
            else:
                d.update(
                    road=prev["road"],
                    basis=prev["basis"],
                    reference=prev["reference"],
                    historic=prev["historic"],
                )
            if "votes" in d:
                i = d["road"]["index"]
                d.update(lift=d["lines"][i], vote=d["votes"][i], basis="tested lift base")
                trials[k] = compact(d)
            if xs[k]["pref"] == "01":
                d["reference"]["label"] = label(d["reference"])
            if d["verdict"] == n.native.VOID or k == AX:
                statuses = Counter(t["metrics"]["status"] for t in trials.get(k, []))
                void = sum(v for s, v in statuses.items() if s.startswith("unresolved"))
                missing = d["pixels"] - d["valid"]
                kind = (
                    ("empty" if not d["valid"] else "partial")
                    if missing
                    else ("route void" if void else "snow unknown")
                )
                d["gap"] = dict(
                    geometry=voids.get(k),
                    kind=kind,
                    pixels=missing,
                    void=void,
                    statuses=statuses,
                    bytes=sum(here(t).stat().st_size for t in d["keys"]),
                )
                if k != AX:
                    d["verdict"] = "unresolved (" + ("no DEM1A" if missing else kind) + ")"
                    d["reason"] = (
                        f"{kind} · {missing} of {d['pixels']} pixels missing, {void} route voids. "
                        + (
                            "Three returns failed and snow is unknown."
                            if kind == "snow unknown"
                            else "No fills."
                        )
                    )
        else:
            d = prev
        if k in bounds:
            parcel(k, d, bounds[k], lots[k]["lots"])
        if k == Y:
            d["verdict"] = "closed · insufficient relief"
        if k in hills or k in gaps or k == cap:
            keys.update(d.get("keys", []))
        rows[k] = d
    for group in roads.values():
        for q in group:
            keys.update(q["tested"])
    new = {p.name: hashfile(p) for p in sorted(STORE.iterdir())}
    budget = dict(
        dem=sum(k.startswith("dem1a") for k in new),
        road=sum(k.startswith("16-") for k in new),
        minimumFreeBytes=min(map(int, (T / "disk").read_text().split())),
    )
    ledger = dict(
        bounds=bounds,
        axiom=lots[AX],
        structures=read(T / "structures3")["pin"],
        otari=read(T / "otari"),
        trials=trials,
        roads=roads,
        snow=read(T / "snow"),
        new=new,
        replay=read(T / "replay"),
        parentReplay=read(T / "parentReplay"),
        pins={t: [hashfile(here(t)), here(t).stat().st_size] for t in sorted(keys)},
    )
    write(inp.B71_R9_LEDGER, inp.stamped(inp.B71_R9_LEDGER, ledger))
    ranking = sorted(
        rows, key=lambda k: (k == Y, not rows[k].get("parcel"), rows[k].get("relative", float("inf")), k)
    )
    data = dict(
        rows=list(rows.values()),
        ranking=ranking,
        budget=budget,
        counts=Counter(t["verdict"] for t in rows.values()),
    )
    write(inp.B71_R9, inp.stamped(inp.B71_R9, data))
    print(data["counts"], budget)


if __name__ == "__main__":
    publish()
