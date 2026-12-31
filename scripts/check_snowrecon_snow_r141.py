"""Offline reconciliation and optional native source replay for Run 141."""

import argparse, json, hashlib
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from unittest.mock import patch
from functools import lru_cache
import snowrecon_trials_r141 as b
import snowrecon_pool_r141 as c
import snowrecon_snow_r141 as snow
from snowrecon_free_base import r, prev, core, lidar, belt
from snowrecon_stale import changes


def replay(job):
    kind, g, a, q = job
    with r.guard(), patch.object(lidar, "load", belt.load), patch.object(
        b.m, "CAP", 10**8 if kind == "biei" else 200
    ):
        if kind == "neighbours":
            new = b.run_task((g, a))
        else:
            if kind != "control":
                a["surface"] = q["surface"]
            new = b.m.measure_shape((g, a))
        if kind == "control":
            assert new["fit_count"] == q["fit_count"]
            assert [x["line"] for x in new["lines"]] == [x["line"] for x in q["lines"]]
        elif kind == "neighbours":
            for field in new.keys() - {"stations"}:
                assert new[field] == q[field], (a["shape"], field)
        else:
            assert (
                hashlib.sha256(
                    json.dumps(new["lines"], allow_nan=False).encode()
                ).hexdigest()
                == q["line_digest"]
            )
        assert len(new.get("stations", [])) == len(q.get("stations", []))
        for x, y in zip(new.get("stations", []), q.get("stations", [])):
            for key, val in x.items():
                if key != "reference" or key in y:
                    assert y[key] == val, (a["shape"], key)
    return kind


def native(data):
    assert snow.extract() == snow.observations()
    d = prev.source()
    parts = prev.parts_of(d)
    with r.guard(), patch.object(lidar, "load", belt.load), patch.object(
        core, "transformer", lru_cache(96)(core.transformer)
    ):
        old = r.read("free_base")
        assert b.m.controls(d, parts) == old["controls"]
        for a in list(b.seeds().values()) + [r.read("tbar_road")["fit"]["site"]]:
            assert prev.snow(a) == a["jma"]
        b.archives()
        lots = b.s.database()
        tr, tasks, near = b.plans(b.seeds(), lots)
        assert near == data["neighbours"]["near"]
        ids = set(b.seeds())
        jobs = [
            ("control", b.m.geometry(a, parts), a, old["reports"][k])
            for k, a in {x["shape"]: x for _, x in b.m.targets(d)}.items()
            if k in ids
        ]
        for k, a in tasks.items():
            jobs.append(
                (
                    "neighbours",
                    b.m.geometry(a, lots),
                    a,
                    data["neighbours"]["reports"][k],
                )
            )
        for kind, ls in [
            ("aka", c.candidates(data["census"])),
            ("biei", c.continuation()),
        ]:
            jobs.extend((kind, g, a, data[kind]["reports"][a["shape"]]) for g, a in ls)
        with ProcessPoolExecutor(4) as pool:
            print(Counter(pool.map(replay, jobs)))


def check():
    d = r.read("snow_r141")
    assert not changes(r.inputs.SNOW_OBS_R141)
    assert not changes(r.inputs.SNOW_R141)
    census = c.census()
    assert census == d["census"] and census["widened"]
    assert len(census["pool"]) == len({x["unique"] for x in census["pool"]}) == 24
    for ledger in census["ledger"].values():
        seen = set()
        for group in ledger:
            paths = []
            for x in group["paths"]:
                if isinstance(x, str):
                    paths.append(x)
                else:
                    paths.extend(f"{x[0]}/{i}" for i in range(x[1], x[2] + 1))
            assert len(set(paths)) == group["count"] and not seen.intersection(paths)
            seen.update(paths)
    n = d["neighbours"]
    assert len(n["trials"]) == 159 and len(n["reports"]) == 120
    assert len(n["neighbours"]) == 18
    old = b.seeds()
    for k, a in old.items():
        assert (
            d["sites"][k]["original"]
            and d["sites"][k]["median"] == a["station"]["median"]
        )
        if k in n["near"]:
            assert n["near"][k] == {
                i: z for i, z in a["ring"].items() if z["gap_m"] <= 5
            }
            assert {
                (x["add"], x["remove"]) for x in n["trials"] if x["parent"] == k
            } == {(i, j) for i in n["near"][k] for j in [None, *a["lots"]]}
    for t in n["trials"]:
        base = old[t["parent"]]
        assert set(t["lots"]) == set(base["lots"] + [t["add"]]) - {t["remove"]}
        if "stop" in t:
            assert len(t["lots"]) == 6
            continue
        a = n["cards"].get(t["shape"])
        if not a:
            q = n["reports"][t["shape"]]
            assert (
                q["reason"] == "cross"
                and q["margin"] == q["attempt"]["cross_deg"] - 8 > 0
            )
            continue
        assert t["status"] == a["status"]
        assert (
            t["delta"]["median"] == a["station"]["median"] - base["station"]["median"]
        )
        assert t["delta"]["road"] == a["station"]["road_m"] - base["station"]["road_m"]
        if t["status"] == "pass":
            station = a["station"]
            assert (
                a["audit"] == "ok"
                and a["lot_count"] <= 5
                and station["gate"] == "eligible"
            )
            assert (
                not a["stops"]
                and not a["needs"]
                and a["ski_m"] > 0
                and a["piste_m"] > 0
            )
            assert a["snow"]["G02-12"]["v1"]["verdict"] == "pass"
            assert (
                station["votes"] >= 12
                and station["median"] >= 150
                and station["p25"] >= 135
                and station["road_m"] <= 1000
            )
            assert (
                a["lift"]["line"][0] == station["point"]
                and a["notice"] == "gate pass, rule-10 registry check pending"
            )
            assert all(
                not z["touches"] for z in a["terrain"].get("contacts", {}).values()
            )
            assert len(a["cat"]) == 2 and all(
                n["tracks"][i]["feasible"] and n["tracks"][i]["max_grade"] <= 25
                for i in a["cat"]
            )
            assert set(a["travel"]) == {
                "strip",
                "public",
                "airline",
                "major",
                "centre",
                "50k",
                "100k",
            }
            for i, z in a["ring"].items():
                if z["gap_m"] <= 5:
                    assert i in n["neighbours"]
    for name, count, pairs in [("aka", 24, 2001), ("biei", 42, 30782)]:
        pool = d[name]
        assert (
            len(pool["cards"]) == count
            and sum(q["tested_pairs"] for q in pool["reports"].values()) == pairs
        )
        for k, z in pool["cards"].items():
            assert z["station_result"] != "pass" and z["status"] in (
                "conditional evidence",
                "held",
            )
            q = pool["reports"][k]
            assert q["fit_count"] == q["tested_pairs"] + q["start"]
            for t in q["stations"]:
                assert b.s.crb_station_votes(t) == t["votes"]
                stats = lidar.summary(t["estimates"])
                assert (stats["median"], stats["p25"]) == (t["median"], t["p25"])
    raw = snow.observations()
    assert d["http"] <= 200 and len(raw["stations"]) == 100
    assert snow.package(n, census, d["aka"], d["biei"]) == r.inputs.payload(
        r.inputs.SNOW_R141, d
    )
    print(
        "Checked",
        len(d["sites"]),
        "configurations,",
        len(raw["stations"]),
        "normals,",
        len(n["trials"]),
        "trials",
    )
    return d


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--native", action="store_true")
    args = parser.parse_args()
    data = check()
    if args.native:
        native(data)
