"""Offline acceptance for both stages of the constrained search."""

from collections import Counter
from check_snowrecon_r147 import read, inp, changes
from check_snowrecon_privacy import check_r160, check_r158

CENSUS = "docs/snowrecon_r160_census.json"


def partition(c, d):
    rows = c["rows"]
    lane = set(read(inp.R159)["lane"]["members"])
    assert set(c["reserved"]) <= lane and lane.isdisjoint(c["ids"])
    assert len(c["reserved"]) == 63 and set(c["ids"]).isdisjoint(c["reserved"])
    assert len(rows) == 42097 and rows.keys() == c["members"].keys()
    assert set(range(len(c["ids"]))) == {j for v in c["members"].values() for j in v}
    first = d["first"]["results"]
    rest = d["results"]
    assert len(first) == 310 and len(rest) == 18476 and first.keys().isdisjoint(rest)
    assert len(c["order"]) == 18786 and set(
        c["order"]
    ) == first.keys() | rest.keys() == {k for k, v in rows.items() if not v.get("stop")}
    for k, v in rows.items():
        assert v["count"] == len(c["members"][k])
        if v.get("stop"):
            assert v["stop"] == "inset span" and v["margin"] == 300 - v["spanBound"] > 0
    assert Counter(x["status"] for x in rest.values()) == {
        "outside corridor": 15588,
        "native coverage unresolved": 1857,
        "native relief ceiling": 515,
        "snow hold": 359,
        "below 3 ha · relief bound": 103,
        "inset diameter": 41,
        "replay": 13,
    }
    assert (
        sum(
            rows[k]["area"] < 30000
            for k, x in rest.items()
            if x["status"] == "native coverage unresolved"
        )
        == 59
    )
    assert d["trials"].keys() == {
        k for k, v in rest.items() if v["status"] in ("native relief ceiling", "replay")
    }


def roads(d):
    reviews = d["reviews"]
    assert len(reviews) == 246
    for v in reviews.values():
        assert (
            v["status"] == "road review with penalty"
            and v["penalty"] == v["road"] - 1000 > 0
        )
    original = read(inp.R158)["rows"]
    assert len(original) == 227 and original.keys() == d["first"]["baseRoads"].keys()
    for k, x in original.items():
        assert reviews[k]["point"] == x["point"] and reviews[k]["road"] == x["road"]
        assert abs(d["first"]["baseRoads"][k] - x["road"]) < 1e-6
    for x in d["first"]["results"].values():
        assert x["reference"] in reviews and x["status"] == "no corridor" and x["exact"]
        assert (
            x["lowerM"] == x["observedM"]
            and x["margin"] == x["lowerM"] - 1000 > 0
            and x["closestBase"] is None
        )


def frontier(d):
    assert d["passes"] == d["below"] == []
    t = d["trials"]
    assert Counter(v["status"] for v in t.values()) == {
        "native relief ceiling": 515,
        "clearance": 12,
        "pitch": 1,
    }
    assert sum(v.get("profiled", 0) for v in t.values()) == 1785
    for v in t.values():
        assert (
            v["road"] <= 1000
            and v["margin"] == v["limit"] - v["actual"] > 0
            and not v.get("fits")
        )
    order = sorted(
        t, key=lambda k: (t[k]["margin"] / (t[k]["limit"] or 30), t[k]["road"], k)
    )
    assert order == d["order"] and d["replay"] == order[:10]
    assert [x["key"] for x in d["cards"]] == order[:20] + [
        k for k in order if "line" in t[k]
    ]
    assert len({x["id"] for x in d["cards"]}) == 33
    for x in d["cards"]:
        assert x["point"] == t[x["key"]]["point"] and set(x["travel"]) == set(
            "strip public airline major centre 50k 100k".split()
        )
    assert t[order[0]]["actual"] == 135.88
    assert sum(x["sets"] for x in d["area"].values()) == 528


def slivers(d):
    from snowrecon_r160_rules import stops, measure

    q = read("docs/snowrecon_r160_slivers.json")
    a = q["lots"]
    out = q["outcomes"]
    towns = q["towns"]
    c = read(CENSUS)
    lane = set(read(inp.R159)["lane"]["members"])
    assert len(a) == 2435 and len(towns) == 10
    assert sum(x["flagged"] for x in towns.values()) == 596
    assert sum(x["restored"] for x in towns.values()) == 552
    for code, x in towns.items():
        assert (
            x["new"] == x["old"] + x["restored"]
            and x["flagged"] == x["restored"] + x["reserved"] + x["wide"]
        )
        assert x["flagged"] == sum(v["code"] == code for v in a.values())
        assert x["outcomes"] == Counter(
            out["lot/" + k]["status"]
            for k, v in a.items()
            if v["code"] == code and v.get("block")
        )
    for k, v in a.items():
        assert v["original"]["width"] <= 5
        if v["scope"] == "lane 10":
            assert k in lane
        if "sources" not in v:
            continue
        assert set(v["sources"]) == {"hoan", "kokuyu", "A45"}
        for z in v["sources"].values():
            assert z == measure(z["m2"], z["length"], v["area"])
        assert v["blocked"] == sorted(
            set(stops(v["sources"]))
            | {s for s, t in v.get("depths", {}).items() if t > 5}
        )
        if v["scope"] == "corridor" and not v["blocked"]:
            assert k in out[v["block"]]["members"] and out["lot/" + k]["members"] == [k]
        if v["scope"] == "extension":
            assert c["stops"].get(k, []) == v["blocked"]
    assert Counter(k.split("/")[0] for k in out) == {
        "lot": 552,
        "block": 129,
        "extension": 13,
    }
    assert Counter(x["status"] for x in out.values()) == {
        "inset span": 455,
        "native relief ceiling": 116,
        "native coverage unresolved": 90,
        "outside corridor": 23,
        "snow hold": 9,
        "corridor unproven": 1,
    }
    assert sum(x.get("roadStatus") == "candidate" for x in out.values()) == 9
    assert sum("missing" in x for x in out.values()) == 207
    for k, v in out.items():
        assert lane.isdisjoint(v["members"]) and len(v["members"]) == v["count"]
        assert v["status"] not in ("candidate", "pass", "lead")
        if k.startswith("extension/"):
            assert (
                v["count"] <= 5
                and v["status"] == "outside corridor"
                and v["margin"] > 0
            )
    for tag, budget in [("newDEM", 1500), ("newRoad", 150)]:
        assert (
            len(d[tag]) + len(q[tag]) <= budget
            and set(q[tag]).isdisjoint(d[tag])
            and set(q[tag]) <= q["pins"].keys()
        )
    assert all(float(s.split()[-1].removesuffix("Gi")) >= 6 for s in q["disk"])


def verify(d):
    slivers(d)
    partition(read(CENSUS), d)
    roads(d)
    frontier(d)
    c = d["controls"]
    assert c["aka"] == [157.12919550697364, 157.03203377856948, 2155.870057157733]
    assert (
        c["date"]["length_m"] == 322.8203834952186
        and c["date"]["gain_m"] == 136.30673982238034
    )
    assert [c[k] for k in ("otaru", "otaruRoad", "hb", "fine")] == [
        179.4794851945877,
        256.86534506392366,
        120.2129897380309,
        83.73184810582035,
    ]
    assert (
        len(d["newDEM"]) == len(set(d["newDEM"])) == 428
        and set(d["newDEM"]) <= d["pins"].keys()
    )
    assert (
        len(d["newRoad"]) == len(set(d["newRoad"])) == 134
        and set(d["newRoad"]) <= d["pins"].keys() | d["first"]["pins"].keys()
    )
    assert all(float(s.split()[-1].removesuffix("Gi")) >= 6 for s in d["disk"])
    assert sum(int(s.split()[1]) for s in d["disk"]) == 562


if __name__ == "__main__":
    verify(read(inp.R160))
    assert not changes(inp.R160)
    check_r160()
    check_r158()
    print(
        "Run 160 · 310 road sets, 41787 census sets, 528 baseline trials, 694 supplemental screens, no pass"
    )
