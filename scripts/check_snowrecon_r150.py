"""Run 150 offline consistency checks. Native replay needs the pinned survey cache."""

import argparse
from math import isclose
from check_snowrecon_r147 import read, inp, changes


def verify(d, parent):
    assert d["config"] == "3555227" and (d["status"], d["registry"], d["gate"]) == (
        "road review",
        "pending",
        "fail",
    )
    for key in ("id", "lots", "neighbours", "travel", "pins", "archive", "view", "km"):
        assert d[key] == parent[key]
    lots = set(d["lots"])
    assert len(lots) == 3 and len(d["neighbours"]) == 14
    keys = lots.union(d["neighbours"])
    for i in lots:
        p = d["parcels"][i]
        assert p["kind"] == "clearable" and not p["blocks"]
        assert p["m2"]["hoan"] == p["m2"]["building"] == 0
    assert (
        d["baseline"]["gap"] == 68.12127427718956 and len(d["baseline"]["built"]) == 4
    )
    resort = d["resort"]
    assert len(resort["areas"]) == 4 and all(
        0 < m <= 15000 and title and not overlap
        for m, title, overlap in resort["areas"]
    )
    assert not resort["development"] and not any(
        resort[i]["built"] for i in ("site", "ring")
    )
    assert resort["aerialway"] == resort["piste:type"] == 0
    assert all(
        x["status"] and x["checked"] and x["url"].startswith("https://")
        for x in d["sources"].values()
    )
    assert len(d["travel"]) == 7
    for k, base, metres, previous in (
        ("b", 645, 2255.641663889754, 17),
        ("c", 624, 2155.870057157733, 29),
    ):
        x = d["choices"][k]
        old = parent["choices"][k]
        assert x["base"] == base and x["evidence"]["m"] == old["road"]["m"] == metres
        assert (x["median"], x["p25"], x["votes"]) == (
            157.12919550697364,
            157.03203377856948,
            16,
        )
        assert all(x[i] == old[i] for i in ("median", "p25", "votes", "point", "snow"))
        a = x["access"]
        assert a["connectorStatus"] == "unknown" and a["total"] == a["metres"] + sum(
            a["connectors"]
        )
        assert isclose(
            sum(s["metres"] for s in a["segments"]), a["metres"], abs_tol=1e-5
        )
        cursor = 0
        for s in a["segments"]:
            assert s["start"] == cursor < s["end"] and s["status"] == "unknown"
            assert all(m["key"] in d["rdcl"] for m in s["matches"])
            cursor = s["end"]
        assert cursor == len(a["line"]) - 1
        cat = x["cat"]
        assert cat["feasible"] and cat["maxDegrees"] <= 25
        cross = d["crossed"][k]
        assert not cross["cat"]["gap"] and set(cross["cat"]["parcels"]) <= lots
        assert len(cross["access"]["parcels"]) == 38
        keys.update(cross["access"]["parcels"])
        cost = d["counts"][k]
        assert cost["previous"] == previous and cost["lookups"] == 40
        assert cost["yen"] == 330 * cost["lookups"] and cost["deltaYen"] == 330 * (
            40 - previous
        )
        risk = d["a4"]["exposure"][k]
        assert set(risk) == {"base", "lift", "descent", "cat", "access", "runout"}
        for n, y in risk.items():
            assert not (
                y["edge"]
                or y["void"]
                or y["missing"]
                or any(d["hazards"][k][n].values())
            )
            assert y["open"]["reachedM"] == 0
            if n in {"lift", "descent", "cat"}:
                assert y["raw"]["reachedM"] > 0
            if n in {"descent", "cat"}:
                assert not y["sustained"]
            if n in {"base", "access"}:
                assert y["raw"]["reachingCells"] == 0
        routes = d["facilities"]["routes"][k]
        assert routes.keys() == d["travel"].keys()
        for name, r in routes.items():
            assert (
                r["metres"] > 0
                and r["ways"]
                and r["connectors"]
                == [a["connectors"][0], d["facilities"]["snap"][name]["metres"]]
            )
    assert (
        keys == set(d["parcels"])
        and len(keys) == d["scope"]["checked"] == 52
        and not d["scope"]["intersection"]
    )
    scope = d["scope"]["lane4"]
    shared = set(scope["accessOnly"])
    assert len(shared) == 23 and scope["originalBlock"] == 10556
    assert not shared.intersection(lots.union(d["neighbours"]))
    assert all(shared <= set(x["access"]["parcels"]) for x in d["crossed"].values())
    assert scope["frozen"] == 52 and scope["intersection"] == []
    b = d["choices"]["b"]["access"]
    assert (
        b["segments"][0]["way"] == 226243551 and round(b["connectors"][0], 2) == 34.74
    )


def check():
    from check_snowrecon_privacy import check_r150

    check_r150()
    assert not changes(inp.R150)
    d = read(inp.R150)
    verify(d, read(inp.R149))
    return d


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--native", action="store_true")
    parser.add_argument("--lane4", action="store_true")
    args = parser.parse_args()
    d = check()
    if args.lane4:
        from snowrecon_r150_scope import lane4
        assert lane4(set(d["parcels"])) == d["scope"]["lane4"]
    if args.native:
        from snowrecon_r150_a4 import measure

        assert measure(d["choices"]) == d["a4"]
    print(
        "Run 150 · 3555227 · road review · 52 parcels, two approaches, 12 exposure targets"
    )
