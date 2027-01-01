"""Offline coverage, disjoint scope, measurement and decision controls."""

import itertools, json, statistics
from pathlib import Path
from snowrecon_stale import changes
import snowrecon_inputs as inp
from check_snowrecon_privacy import check_hok_b71_r5


def read(name):
    return json.loads(Path(name).read_bytes())


def check():
    check_hok_b71_r5()
    for f in (inp.HOK_B71_R5, inp.HOK_B71_R5_LEDGER):
        assert not changes(f), changes(f)
    d, l, prior, c, prev = map(
        read,
        [
            inp.HOK_B71_R5,
            inp.HOK_B71_R5_LEDGER,
            inp.HOK_B71_R4,
            inp.HOK_B71_R4_CENSUS,
            inp.HOK_B71_R4_LEDGER,
        ],
    )
    scope = read("scripts/snowrecon_hok_b71_r5_scope.json")
    assert len(scope["held"]) == 15219 and len(prev["deferred"]) == 2024
    reserved = set(scope["held"]) | {c["ids"][j] for b in prev["deferred"] for j in c["groups"][int(b)]}
    assert len(reserved) == l["held"]
    used = set()
    expected = set()
    assert d["misses"] == prior["misses"] and len(d["misses"]) == 10
    assert len(d["original"]) == len(prior["covers"]) == 9
    assert len({x["block"] for x in prior["covers"]}) == 2
    for x in prior["covers"]:
        v = d["original"][x["id"]]
        t = x["trial"]
        assert v["vote"] == [t["median"], t["p25"], t["votes"]] and v["base"] == t["base"]
        assert v["m"] == x["road"]["m"] == l["roads"]["data"][str(t["base"]["point"])]["m"]
        assert scope["sites"][x["id"]] == x["lots"]
        used.update(x["lots"])
        used.update(x["contacts"])
        if x["status"] == "road review":
            for n in (1, 2, 3):
                expected.update(itertools.combinations(x["group"], n))
    assert {tuple(x["group"]) for x in l["trials"]} == expected and len(expected) == len(
        l["trials"]
    ) == 80
    assert len(l["roads"]["data"]) == 871 and len(d["ways"]) == 68
    assert d["ways"] == l["roads"]["ways"]
    hits = set()
    for b in l["roads"]["data"].values():
        assert b["exact"] and b["m"] == b["lower"] > 1000 and b["key"] in l["roads"]["pins"]
        assert all(0 <= v <= 1000 for v in b["ways"].values())
        hits.update(b["ways"])
    assert hits == set(d["ways"]) and all(
        w["source"]
        and set(w["evidence"]) <= set(d["sources"])
        and w["evidence"]
        and w["status"] == "unknown"
        for w in d["ways"].values()
    )
    assert sum(k.startswith("16-") for k in l["new"]) == 191 and len(l["new"]) == 598
    assert not set(l["new"].values()) - set(l["dem"].values()) - set(l["roads"]["pins"].values())
    winners = set()
    for x in l["trials"]:
        assert x["stage"] in (
            "disconnected",
            "area",
            "cross",
            "native relief ceiling",
            "gain",
            "return and road",
            "road review",
        )
        assert not x.get("fit", {}).get("capped")
        for t in x.get("trials", []):
            assert t["roadM"] == l["roads"]["data"][str(t["base"]["point"])]["m"]
            assert t["median"] == statistics.median(t["drops"])
            if t["outcome"] == "road review":
                assert (
                    t["status"] == "pass"
                    and t["base"]["live"] == "pass"
                    and t["median"] >= 150
                    and t["p25"] >= 135
                    and t["votes"] >= 12
                )
                winners.add(x["id"])
            else:
                assert t["outcome"] == "return and road"
    assert winners == {x["id"] for x in d["short"]} and len(winners) == 5
    assert [x["id"] for x in d["cards"]] == [
        x["id"] for x in sorted(d["short"], key=lambda v: v["m"])[:3]
    ]
    for x in d["cards"]:
        p = x["parcels"]
        assert len(x["lots"]) == 3 and len(x["travel"]) == 7 and x["status"] == "road review"
        assert x["road"] == l["roads"]["data"][str(x["point"])]
        assert x["trial"]["base"]["mesh"] == {"G02-12": 339, "G02-22": 145}
        assert all(x["trial"]["base"][k] < 159.41 for k in ("lower", "difference", "lapse"))
        assert not x["resort"]["inside"] and x["resort"]["areas"][0][0] > 0
        assert not any(p["land"][k] for k in ("A45", "hoan", "kokuyu"))
        assert p["yen"] == 330 * p["count"] and p["uncoveredM"] > 0
        assert set(x["lots"]) < set(p["current"])
        for name in ("current", "currentRoute", "crossings"):
            used.update(p[name])
        assert x["terrain"]["cat"]["outside"] == 0 and x["terrain"]["cat"]["max_grade"] <= 25
        assert len(x["terrain"]["stats"]) == 16
        for k, v in x["terrain"]["segments"].items():
            assert not v["edge"] and not v["sustained"] and bool(v["void"]) == (k == "access")
    assert not used & reserved
    print(
        len(used),
        "survey hashes, zero Run 150/151/152 intersection, 80 subsets, 5 road reviews, 0 passes",
    )


if __name__ == "__main__":
    check()
