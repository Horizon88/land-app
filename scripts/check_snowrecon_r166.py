"""Offline reconciliation of published survey evidence, without scratch or network."""

from snowrecon_r166 import FULL, CURRENT, read, inp, roads, Counter, sha, json
from snowrecon_stale import changes


def verify(d):
    source, shapes = roads()
    assert shapes == d["shapes"] and len(d["roads"]) == 246
    assert len({tuple(x["point"]) for x in d["roads"]}) == 115
    assert Counter(t["town"] for t in source) == {
        "赤井川村": 216,
        "留寿都村": 29,
        "壮瞥町": 1,
    }
    distances = [(x["point"], x["travel"]) for x in d["roads"]]
    assert (
        sha(json.dumps(distances, sort_keys=True).encode())
        == "68fc87f510067e73ddb2de3ccc7a03fb6ad2e17dadce26af85b931284bde8f2a"
    )
    for x, v in zip(d["roads"], source):
        assert {k: x[k] for k in v} == v
        assert x["current"] is None and x["reason"] == CURRENT
        assert x["status"] == "road review with penalty" and len(x["travel"]) == 7
        assert (
            x["kind"] in {"国道", "都道府県道", "市町村道"}
            and x["tile"] in d["legacyPins"]
        )
        assert all(
            abs(a - b) < 1e-9
            for a, b in zip(x["point"], x["segment"]["coordinates"][0])
        )
    assert Counter((x["code"], x["rdCtg"]) for x in d["sample"]) == {
        (2701, 2): 14,
        (2721, 2): 4,
    }
    assert (
        sha(json.dumps(d["sample"], sort_keys=True).encode())
        == "08cace1105a8d20be77a856424e8c7da38519b1ce73071e7bda1ba6056faffcd"
    )
    assert (
        min(x["road"] for x in source)
        == next(x["road"] for x in source if x["id"].startswith("6721e09"))
        == 1992.5262592543108
    )
    cfg = {x["config"]: x for x in source}
    x = cfg["3555227"]
    assert (x["median"], x["p25"], x["road"]) == (
        157.12919550697364,
        157.03203377856948,
        2155.870057157733,
    )
    assert cfg["3553623"]["road"] == 2094.3204566011527
    c = d["controls"]
    assert (
        c["station3553623"]["road"] == 1940.3272448240143
        and c["station3553623"]["point"] != cfg["3553623"]["point"]
    )
    assert c["otaru"] == [179.4794851945877, 256.86534506392366]
    assert c["native"] == [77.11154064433939, 76.8484023699353]
    assert d["scope"]["overlap"] == 0 and d["scope"]["honshu"] == 131857
    prior = read(FULL)
    old = read(inp.R165)
    assert d["frontier"] == old["frontier"] and len(d["frontier"]) == 20
    assert d["coverage"] == old["coverage"]
    holds = d["holds"]
    assert len(holds) == 359 and list(holds) == [
        k for k in prior["order"] if prior["rows"][k]["stage"] == "corridor"
    ]
    source163 = read("docs/snowrecon_r163_ledger.json")
    keys = {t for x in holds.values() for t in x["keys"]}
    assert len(keys) == 120 and all(source163["keys"][t]["digest"] for t in keys)
    for k, v in holds.items():
        before = prior["rows"][k]
        assert (
            v["status"] == "unresolved (no lattice point in corridor)"
            and not v["cells"]
        )
        assert 1000 < v["minRoad"] <= v["road"] == before["actual"]
        assert v["nodes"] == before["nodes"] and v["finite"] == before["finite"]
        assert 1 <= len(v["members"]) <= 5 and len(v["travel"]) == 7
        assert v["members"] == [
            source163["members"]["43"][int(i)] for i in k.split("-")[1:]
        ]
        reach = v["reach"]
        assert 0 <= reach["clear"] <= reach["valid"] + reach["void"]
    assert Counter(
        (x["reach"]["void"] > 0, x["reach"]["valid"] > 0) for x in holds.values()
    ) == {(True, True): 133, (False, False): 226}
    assert min(x["road"] for x in holds.values()) == 1032.4122556001457


if __name__ == "__main__":
    from check_snowrecon_privacy import check_r166

    verify(read(inp.R166))
    check_r166()
    assert not changes(inp.R166)
    print("Run 166 · 246 road reviews and 359 unresolved corridor sets")
