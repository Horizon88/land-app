"""Reconcile Run 162 against the frozen referrals and rebuild each subset."""

from collections import Counter, defaultdict
from check_snowrecon_r147 import inp, read, changes
from check_snowrecon_privacy import check_r162

LEDGER = "docs/snowrecon_r162_ledger.json"


def verify_subsets(k, v, trials):
    adj = defaultdict(set)
    for i, j in v["edges"]:
        adj[i].add(j)
        adj[j].add(i)
    layer = {(i,) for i in range(len(v["ids"]))}
    counts = Counter()
    for size in range(1, 6):
        for g in layer:
            samples = [v["samples"][j] for j in g]
            if any("lo" not in x for x in samples):
                counts["unresolved DEM1A"] += 1
                continue
            h = max(x["hi"] for x in samples) - min(x["lo"] for x in samples)
            if h < 140:
                counts["relief"] += 1
                continue
            counts["profile"] += 1
            t = trials[k.replace("/", "-") + "-" + "-".join(map(str, g))]
            assert t["bound"] == h and t["members"] == [v["ids"][i] for i in g]
            assert t["areaGap"] == max(0, 30000 - t["area"])
            if "point" in t:
                assert t["road"] <= 1000 and len(t["travel"]) == 7
            for name, value, floor in [
                ("relief", h, 145),
                ("gain", t["actual"] if t["status"] == "gain" else None, 80),
                ("median", t.get("return", {}).get("median"), 150),
                ("p25", t.get("return", {}).get("p25"), 135),
            ]:
                if value is not None and 0 < floor - value <= 5:
                    assert t["vertical"][name] == [value, floor, floor - value]
            if t["status"] in ("return", "gain"):
                assert t["return"]["median"] < 145 and t["snow"]["point"] == t["point"]
            assert t["status"] not in ("pass", "lead", "discretion")
        if size < 5:
            layer = {
                tuple(sorted(g + (j,)))
                for g in layer
                for i in g
                for j in adj[i]
                if j not in g
            }
    assert counts == v["counts"]
    return counts


def verify(d, a):
    prior = read(inp.R161)
    lots = read("docs/snowrecon_r161_land.json")["rows"]
    s = a["scope"]
    graph = a["graph"]
    controls = d["controls"]
    assert set(s["seed"]) == {
        i for i, v in lots.items() if v["reason"] == "missing road tiles"
    }
    for tag, reason in [
        ("proofs", "corridor unproven"),
        ("gaps", "unresolved (no DEM1A)"),
    ]:
        assert s[tag] == {
            str(i): x["members"]
            for i, x in enumerate(prior["rows"])
            if x["status"] == reason
        }
    assert set(s["residual"]) == {
        k for k, x in prior["blockBounds"].items() if "over five" in x["status"]
    }
    assert [len(s[k]) for k in ("seed", "proofs", "residual", "gaps", "groups")] == [
        6948,
        169,
        48,
        11,
        55,
    ]
    assert set(s["lanes"]) == {"12", "13", "14"} and not s["laneIntersection"]
    assert all(x["town"].startswith("01") for x in a["evidence"].values())
    assert len(a["archives"]) == 10 and len(a["coarsePins"]) == 6
    assert len(s["noRemainder"]) == 15 and set(s["noRemainder"]) == set(
        s["pool"]
    ) - set(graph["ids"])
    assert set(s["ring"]) == set(s["seed"]).union(*s["proofs"].values())
    for k, v in a["evidence"].items():
        if v["stops"]:
            assert v["area"] == 0 and "empty remainder" in v["stops"]
        if v.get("lost"):
            assert any(
                max(t["width_m"], t["depth_m"]) > 5 for t in v["sources"].values()
            )
            assert "remainder" in v
            if v["area"] and k in s["pool"]:
                assert k in graph["membership"]
    assert len(graph["blocks"]) == 366
    assert graph["membership"] == {
        i: j for j, b in enumerate(graph["blocks"]) for i in b
    }
    assert d["blocks"] == a["rows"] and d["log"] == a["log"]
    eligible = {k for k, x in a["rows"].items() if x["reason"] == "road proof"}
    assert len(eligible) == 6
    for k in eligible:
        x = a["rows"][k]
        assert (
            x["bound"] >= 140
            and x["maximum"] >= 159.41
            and x["length"] >= 300
            and not x["missing"]
        )
        assert (x["roadStatus"] == "inside") == (x["observed"] <= 1000)
    assert len({x["key"] for x in d["log"]}) == len(d["log"]) == 147
    assert all(x["key"] in a["pins"] and x["forBlock"] in eligible for x in d["log"])
    assert set().union(*(x["complete"] for x in d["log"])) == eligible
    assert sum(map(len, d["native"].values())) == 186
    assert all(float(x.split()[-1].removesuffix("Gi")) >= 6 for x in a["disk"])
    for tag in ("groups", "gaps"):
        assert set(s[tag]) == set(a["holds"][tag])
        assert all(
            x["status"] == "unresolved (no DEM1A)" and "lo" not in x
            for x in a["holds"][tag].values()
        )
    for k, x in a["continued"].items():
        assert sum(x["batches"]) == len(x["pairs"]) == sum(x["counts"].values())
        assert max(x["batches"]) <= 200 and x["fitting"] == 0
        assert all(
            p[-1] <= 1000 and p[3] in ("pitch", "cross", "clearance")
            for p in x["pairs"]
        )
    assert set(a["continued"]) | set(a["subsets"]) == {
        k for k in eligible if a["rows"][k]["roadStatus"] == "inside"
    }
    counts = sum(
        (verify_subsets(k, v, a["trials"]) for k, v in a["subsets"].items()), Counter()
    )
    assert counts == d["subsetCounts"] and sum(counts.values()) == 49608
    assert counts["profile"] == len(a["trials"]) == 845
    assert (
        set(d["vertical"]) == {k for k, v in a["trials"].items() if v["vertical"]}
        and len(d["vertical"]) == 109
    )
    assert (
        controls["date"]["length_m"] == 322.8203834952186
        and controls["date"]["gain_m"] == 136.30673982238034
    )
    assert (
        controls["hb"] == 120.2129897380309
        and controls["otaru"] == 179.4794851945877
        and controls["otaruRoad"] == 256.86534506392366
    )
    assert controls["O1-4-1474"][:2] == [135.88, 947.7023150044594]
    assert controls["growth/358"][:2] == [144.69, 726.2565236926323]
    assert all(
        controls[k][0] == prior["discretion"]["cases"][k]["relief"]
        for k in prior["replay"]
    )
    assert len({x["id"] for x in d["cards"]}) == 20
    for x in d["cards"]:
        y = x["trial"]
        t = a["trials"][x["key"]]
        assert x["point"] == y["point"] == x["snow"]["point"] and len(x["travel"]) == 7
        assert (
            abs(y["road"] - t["road"]) < 1e-6 and abs(y["actual"] - t["actual"]) < 1e-6
        )
        assert y["status"] == "cross" and y["actual"] > 8 and y["road"] <= 1000
        assert x["count"] == len(x["members"]) <= 5
    assert d["roadReviews"] == prior["roadReviews"]


if __name__ == "__main__":
    verify(read(inp.R162), read(LEDGER))
    assert not changes(inp.R162)
    check_r162()
    print(
        "Run 162 confirmed · 49,608 subsets, 845 trials, 109 vertical reviews, no pass"
    )
