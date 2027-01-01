"""Reconcile the frozen queue, native outcomes and published frontier offline."""

import math
from pathlib import Path
from collections import Counter, defaultdict
import numpy as np
import shapely as sh
from snowrecon_b71_r7_scope import read, sha
from snowrecon_stale import changes
from check_snowrecon_privacy import check_b71_r10
import snowrecon_inputs as inp


def digest(g):
    return sha(sh.normalize(sh.transform(g, lambda a: np.round(a, 6))).wkb)


def check():
    check_b71_r10()
    for p in (inp.B71_R10, inp.B71_R10_LEDGER):
        assert not changes(p), changes(p)
    c = read("docs/snowrecon_b71_r10_census.json")
    a = read("docs/snowrecon_b71_r7_archives.json")
    l = read(inp.B71_R10_LEDGER)
    d = read(inp.B71_R10)
    s = read("scripts/snowrecon_b71_r10_scope.json")
    assert sha(Path("scripts/snowrecon_b71_r10.md").read_bytes()) == s["method"]
    for path, pin in s["files"].items():
        if "r157" in path:
            assert sha(Path(path).read_bytes()) == pin
    assert c["osm"]["tohoku"]["sha256"] == read("docs/snowrecon_r153_census.json")["osm"]["osm"]
    assert not any(t.get("missing") for t in c["towns"].values())
    assert len(c["order"]) == 22259 and not c["aliases"]
    held = set(s["reserved"])
    assert held and held.isdisjoint(l["results"])
    assert all(held.isdisjoint(m.values()) for m in l["members"].values())
    for k in ("142aa46bd546", "15a79502001b", "f7d3736202f7", "3555227"):
        assert c["controls"][k]["span"] >= 300
    for k, value in [
        ("3c8ed6f366d6", 280.32945373339004),
        ("571aa8673811", 179.39308562138586),
        ("df704c5d2784", 155.26765115165165),
    ]:
        assert c["controls"]["B71-R6-" + k] == value
    counts = Counter(q["k"] for q in c["order"])
    assert len(c["towns"]) == 354
    for k, t in c["towns"].items():
        if not t["file"]:
            assert not counts[k]
            continue
        assert t["file"].startswith(k + "-") and any(
            p["size"] == t["bytes"] and p["sha256"] == t["sha256"] for p in a["pins"][t["file"]]
        )
        assert t["whole"] >= t["inside"] == sum(t["flags"].values())
        assert sum(t["proofs"].values()) == sum(t["room"].values())
        assert counts[k] == sum(
            t["proofs"].get(i, 0) for i in ("queue", "coarse only", "coarse near miss")
        )
        if t["missing"]:
            assert not t["eligible"] and not counts[k]
        for group, span in t.get("shortByFive", []):
            assert 295 <= span < 300
        for group, why, span, depth in t.get("reliefBand", []):
            assert 140 <= span < 150
            if why == "coarse near miss":
                assert span < 145
    keys = set()
    for q in c["order"]:
        assert 1 <= len(q["group"]) <= 3 and math.dist(*q["witness"]) >= 300 - 1e-7
        assert q["low"][4] == "pass" and q["low"][3] >= (
            159.409882813857 if q["k"].startswith("01") else 172 + 10.709340522994108
        )
        keys.update(q["keys"])
    assert len(keys) == c["projected"] and set(c["cache"]) <= keys
    assert all(l["pins"][k] == v for k, v in c["cache"].items())
    queue = c["order"] + l["growth"]
    assert len(l["results"]) == len(queue) and set(l["results"]) == {q["shape"] for q in queue}
    bytown = defaultdict(Counter)
    gains = []
    for q in queue:
        out = l["results"][q["shape"]]
        bytown[q["k"]][out["verdict"]] += 1
        assert len(q["group"]) <= 5 and all(str(j) in l["members"][q["k"]] for j in q["group"])
        if "parent" in q:
            assert 1 <= len(set(q["group"]) - set(q["parent"])) <= 2 and set(q["parent"]) < set(
                q["group"]
            )
        if "cap" in out:
            assert out["cap"]["available"] > out["cap"]["tested"] == len(out["votes"]) == 1000
            assert out["verdict"] in ("unresolved (search cap)", "pass", "road review")
        if out["reason"] == "gain" and 0 < 80 - out["actual"] <= 5:
            assert out["verdict"] == "discretion candidate, pending"
            assert out["limit"] == 80 and out["margin"] == 80 - out["actual"]
            gains.append(
                dict(
                    shape=q["shape"],
                    k=q["k"],
                    actual=out["actual"],
                    margin=out["margin"],
                    verdict=out["verdict"],
                )
            )
        elif out["verdict"] == "fail":
            assert out["margin"] == abs(out["actual"] - out["limit"]) > 0
        elif out["verdict"] in ("pass", "road review"):
            assert out["reason"] == "rule-10 registry check pending"
        else:
            assert out["verdict"].startswith("unresolved") or out["verdict"] == "deferred"
        assert set(q["keys"]) - l["pins"].keys() == set(out.get("missing", []))
    assert len(gains) == 20 and all(t["k"] == "15225" for t in gains)
    assert d["gains"] == sorted(gains, key=lambda t: (t["margin"], t["shape"]))
    assert bytown == l["bytown"] and sum(bytown.values(), Counter()) == d["counts"]
    top = sorted((v["relative"], h) for h, v in l["results"].items() if v["verdict"] == "fail")[:20]
    primary = d["rows"][0]
    free = read("docs/snowrecon_b71_r10_free.json")
    assert free["id"] == primary["id"] and free["roadPoint"] == primary["road"]["point"]
    assert free["road"][2:] == ["70;345", None] and free["road"][0] < 10
    assert {r[0] for r in free["closures"]} == {532, 533}
    assert all(r[6] > r[4] > 0 for r in free["closures"])
    assert len(free["sources"]) == 6 and all(
        url.startswith("https://") and len(pin) == 64 for _, url, pin in free["sources"]
    )
    lots = list(primary["land"]["lots"].values())
    assert set(free["ski"]) == {t["number"] for t in lots if t["member"]}
    assert min(t["operating"][0] for t in free["ski"].values()) == primary["rule10"]["areas"][0][0]
    for t in free["ski"].values():
        assert t["inactive"] == t["formerSurvey"] and t["inactive"][2] == "Point"
        assert t["inactive"][0] > 0 and "Axiom" in t["inactive"][1]
    neighbours = [t for t in lots if not t["member"] and t["gap"] <= 5]
    assert len(neighbours) == 21 and sum(t["shared"] > 0 for t in neighbours) == 15
    assert all(t["member"] or t["gap"] <= 5 or t["access"] > 0 for t in lots)
    assert set(primary["travel"]) == {"strip", "public", "airline", "major", "centre", "50k", "100k"}
    for k, (name, km) in primary["travel"].items():
        assert name and km > 0
        distance = primary["routes"][k][0]
        assert (distance is None) == (k in {"public", "airline", "major"})
        assert distance is None or distance > 0
    h = primary["shape"]
    assert primary["verdict"] == "pass" and primary["road"]["exact"] and primary["road"]["m"] <= 1000
    assert (
        primary["vote"]["median"] >= 150
        and primary["vote"]["p25"] >= 135
        and primary["vote"]["votes"] >= 12
    )
    assert primary["vote"]["base"]["live"] == "pass" and not primary["rule10"]["inside"]
    assert not any(primary["vote"]["tracks"]) and not primary["vote"]["corridorVoid"]
    assert primary["hazard"]["cat"]["feasible"] and primary["hazard"]["cat"]["outside"] == 0
    assert len(primary["land"]["subsets"]) == 6 and len(primary["routes"]) == 8
    assert sum(t["member"] for t in primary["land"]["lots"].values()) == 3
    for t in primary["hazard"]["segments"].values():
        assert not t["edge"] and t["open"]["releaseM2"] <= t["raw"]["releaseM2"]
    assert len(top) == 20 and top == [(x["relative"], x["shape"]) for x in d["rows"][1:]]
    assert l["replay"] == {j: l["results"][j]["fingerprint"] for _, j in top[:10] + [(0, h)]}
    for x in d["rows"]:
        assert len(x["travel"]) == 7 and x["point"] == x["road"]["base"] == x["snow"]["point"]
        assert x["road"]["lower"] >= 0
        assert digest(sh.geometry.shape(x["geometry"])) == x["shape"]
        assert [digest(sh.geometry.shape(g)) for g in x["members"]] == [
            l["members"][x["k"]][str(i)] for i in x["group"]
        ]
        if x["verdict"] == "pass":
            continue
        for field in ("actual", "limit", "margin", "unit", "reason"):
            assert x[field] == l["results"][x["shape"]][field]
    b = l["budget"]
    assert (
        b == d["budget"]
        and b["new"]["native"] <= 3000
        and b["new"]["roads"] <= 300
        and b["minimumFreeBytes"] >= 6 * 2**30
    )
    assert d["otari"]["copies"] == 13 and d["otari"]["yen"] == 4680
    print(len(queue), d["counts"], b, "zero Run 157 overlap")


if __name__ == "__main__":
    check()
