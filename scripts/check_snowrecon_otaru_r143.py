"""Offline Run 143 evidence check, optionally replaying local snapshots."""

import argparse, json, collections, math
from pathlib import Path
import snowrecon_inputs as inp
from snowrecon_stale import changes
from check_snowrecon_privacy import check_otaru_r143


def read(name):
    return json.loads(Path(name).read_bytes())


def check():
    check_otaru_r143()
    assert changes(inp.OTARU_R143) == []
    d = read(inp.OTARU_R143)
    prev = read(inp.OTARU_R142)
    v = read(inp.SNOW_R141)
    f = read(inp.FREE_BASE)
    first = prev["rows"][0]
    assert (
        first["snow"] == 232.61029189285605
        and first["years"]["hits"] == 15
        and first["years"]["n"] == 103
    )
    assert (first["above_return"], first["above_lift"], first["road"]) == (
        495,
        927,
        256.86534506392366,
    )
    assert round(v["loo"]["stats"]["G02-22 difference"]["common"]["rmse"], 4) == 2.5733
    assert (
        read(inp.TBAR_ROAD)["fit"]["site"]["jma"]["evidence"]["adjusted_cm"]
        == 94.2628174423119
    )
    assert len(d["sources"]) <= 150
    for pin in d["sources"].values():
        assert pin["url"].startswith("https://") and pin["date"]
        assert len(pin["sha256"]) == 64 if pin["bytes"] else pin["sha256"] == None
    s = d["snow"]
    a = d["access"]
    terrain = d["terrain"]
    assert set(s["stations"]) == set(v["sites"][first["id"]]["km"])
    assert set(a["tiles"]) == set(prev["rdcl"]) and set(a["strips"]) == set(
        prev["strips"]
    )
    assert (
        set(s["sites"])
        == set(a["routes"])
        == set(terrain["segments"])
        == {x["id"] for x in prev["rows"][:3]}
    )
    for i, t in a["strips"].items():
        assert t["width"] == next(
            x["neighbours"][i]["gap_m"]
            for x in prev["rows"]
            if x["neighbours"].get(i, {}).get("strip")
        )
        assert t["area"] > 0 and t["length"] > 0 and len(t["overlap_m"]) == 5
        assert all(not any(q.values()) for q in t["legs"].values())
    for k, x in s["sites"].items():
        for year, y in x["years"].items():
            if y["ids"]:
                assert len(y["ids"]) == 3
                stations = [s["stations"][i] for i in y["ids"]]
                weights = [1 / max(0.1, v["sites"][k]["km"][i]) for i in y["ids"]]
                expected = x["mesh"] + sum(
                    w * (q["years"][year]["cm"] - q["mesh"])
                    for w, q in zip(weights, stations)
                ) / sum(weights)
                assert math.isclose(y["difference"], expected, abs_tol=1e-10)
            q = s["stations"][y["nearest"]]
            assert y["lapse"] == q["years"][year]["cm"] + x["slope"] * (
                x["base"] - q["alt"]
            )
        for method in ("difference", "lapse"):
            values = sorted(
                y[method] for y in x["years"].values() if y[method] is not None
            )
            tot = x[method]
            assert (
                tot["n"] == len(values)
                and sum(z >= 159.41 for z in values) == tot["hits"]
            )
        route = a["routes"][k]
        assert route["legal"] == "legal access unverified" and route["match_m"] <= 10
        assert math.dist(route["legs"][0]["geometry"][0], route["endpoint"]) < 1e-9
        assert all(
            u["geometry"][1] == v["geometry"][0]
            for u, v in zip(route["legs"], route["legs"][1:])
        )
        assert all(t["winter"] == "unknown" for t in route["legs"])
        assert set(terrain["segments"][k]) == {
            "lift",
            "return",
            "cat 1",
            "cat 2",
            "base",
            "road",
        }
        for q in terrain["segments"][k].values():
            assert not q["edge"] and not q["void_contact"]
            assert q["release_m2"] == 9 * len(q["cells"])
            assert q["longest_m"] == max(q["lengths"], default=None)
            assert q["reaches"] == bool(q["path"]) == bool(q["lengths"])
    for site in s["stations"].values():
        assert all(
            d["sources"][rec["source"]]["sha256"] for rec in site["years"].values()
        )
        assert all(
            d["sources"][page]["sha256"] and records
            for page, records in site["daily"].items()
        )
    b = d["backup"]
    expected = {
        "base": {k: x for k, x in f["cards"].items() if x["status"] == "conditional"},
        "aka": v["aka"]["cards"],
        "biei": {
            k: x
            for k, x in v["biei"]["cards"].items()
            if x["status"] == "conditional evidence"
        },
    }
    assert list(map(len, expected.values())) == [37, 24, 25]
    assert len(b["rows"]) == len({t["id"] for t in b["rows"]}) == 61
    for name, items in expected.items():
        assert {t["id"] for t in b["rows"] if name in t["history"]} == set(items)
    for t in b["rows"]:
        key = t["id"]
        source = expected[t["selected"]][key]
        assert all(y["verdict"] == t["verdict"] for y in t["history"].values())
        assert t["lots"] == source["lots"] and 1 <= len(t["lots"]) <= 5
        assert len(t["travel"]) == 7 and all(y[0] for y in t["travel"].values())
        if t["verdict"] == "Supported":
            assert t["ring"] == source["ring"]
            assert (
                t["piste_m"] > 0
                and not t["overlap_m2"]
                and not t["building"]["site"]["m2"]
            )
            assert all(not b["lots"][i]["zones"]["hoan"] for i in t["lots"])
            assert "held by G02-22" in t["notice"] and not t["sustained"]
            if t["town"] == "伊達市":
                assert "yotei" in t["view"]["clear"]
    assert collections.Counter(
        t["town"] for t in b["rows"] if t["verdict"] == "Supported"
    ) == {"伊達市": 6, "赤井川村": 24}
    assert sum(bool(t.get("stops")) for t in b["rows"]) == 13
    return d


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--sources", action="store_true")
    args = parser.parse_args()
    result = check()
    if args.sources:
        from snowrecon_otaru_r143 import build

        assert json.loads(json.dumps(build())) == {
            k: v for k, v in result.items() if k != "_inputs"
        }
    print(
        "Run 143 · 8 stations, 8 contacts, 18 segment screens, 86 entries / 61 shapes"
    )
