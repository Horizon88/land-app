"""Offline reconstruction of subset coverage, base joins and road-review invariants."""

from itertools import combinations
from statistics import median, quantiles
import math
from check_snowrecon_r147 import read, inp, changes


def check():
    from check_snowrecon_privacy import check_r149

    check_r149()
    assert changes(inp.R149) == []
    d, a, p = map(read, (inp.R149, inp.R148, inp.R147))
    assert (
        d["status"] == "road review"
        and d["registry"] == "pending"
        and d["gate"] == "fail"
    )
    assert d["documentedForest"] is None and d["prior"] == {
        "小樽": "wait",
        "伊達": "hold",
    }
    rows = d["configurations"]
    assert len(rows) == 216 and {r["site"] for r in rows.values()} == {"1548986"}
    assert len(a["stations"]) == 3097
    groups = set()
    seen = set()
    for x in a["rows"]:
        k = x["id"]
        v = rows[k]
        lots = sorted(p["graph"]["ids"][i] for i in p["cases"][k]["group"])
        assert (
            v["group"] == lots and v["gate"] == "fail" and v["status"] == "road review"
        )
        for n in (1, 2, 3):
            groups.update(combinations(lots, n))
        seen.update(q[0] for q in x["pairs"])
        n, m, q, _, _ = min(
            x["pairs"], key=lambda y: (a["stations"][y[0]]["road"]["m"], -y[1])
        )
        assert (n, m, q) == (v["base"], v["median"], v["p25"])
        assert v["public"] == a["stations"][n]["road"]["m"] > 1000
        assert v["deltaM"] == v["public"] - d["confirmedDistance"]
    assert seen == set(range(3097))
    assert rows["3555243"]["median"] == 158.31492343749014
    assert round(rows["3553623"]["median"], 2) == 157.13
    assert rows["3553623"]["public"] == 1940.3272448240143
    assert a["stations"][rows["3553623"]["base"]]["road"]["osm"] == 225.231593633236
    assert len(d["trials"]) == len(groups) == 1234
    assert groups == {tuple(x["lots"]) for x in d["trials"]}
    assert all(
        x["reason"] and not x.get("capped") and ("margin" in x or "best" in x)
        for x in d["trials"]
    )
    assert [x["lots"] for x in d["trials"] if x["reason"] == "road review"] == [
        d["lots"]
    ]
    assert d["lots"] == rows["3555227"]["group"] and len(d["lots"]) == 3
    assert len(d["ways"]) == 40 and d["ways"].keys() == a["ways"].keys()
    for k, x in d["ways"].items():
        assert x["status"] == "unknown" and x["winter"] == "unknown"
        assert x["overall"]["m"] == a["ways"][k]["nearest"]
        assert x["small"]["id"] == "3555227" and x["delta"] >= 0
        if x["within"]:
            assert x["small"]["m"] == a["ways"][k]["within"][str(x["small"]["station"])]
    assert d["ways"]["226243551"]["overall"]["m"] == 13.275576229457231
    assert d["confirmedDistance"] == rows["3555227"]["public"] == 2155.870057157733
    assert d["choices"]["b"]["distance"] == 34.73858198664333
    assert len(d["neighbours"]) == 14 and len(d["ring"]) == 65
    assert set(d["ring"]) == {k for x in rows.values() for k in x["group"]}
    other = read(inp.HOK_B71_CENSUS)["lots"]
    assert d["overlap"] == 0 and all(
        other[k]["stop"] for k in other.keys() & d["parcels"].keys()
    )
    assert (
        set(d["ring"])
        <= read("scripts/snowrecon_hok_b71_exclusions.json")["lots"].keys()
    )
    for i, contacts in d["ring"].items():
        for j, v in contacts.items():
            assert j in d["parcels"] and 0 <= v["gap"] <= 5 and v["strip"]
    assert all(
        d["parcels"][i]["kind"] == "clearable" and not d["parcels"][i]["m2"]["hoan"]
        for i in d["lots"]
    )
    assert math.isclose(sum(d["parcels"][i]["area"] for i in d["lots"]), d["area"])
    for k, x in d["choices"].items():
        st = a["stations"][x["base"]]
        assert (
            st["road"] == x["road"]
            and x["point"] == st["point"] == x["line"]["line"][0]
        )
        assert (
            x["snow"] == [st[t] for t in ("difference", "lower", "lapse")]
            and min(x["snow"]) >= 159.41
        )
        assert x["median"] == median(x["values"]) >= 150
        assert (
            math.isclose(x["p25"], quantiles(x["values"], method="inclusive")[0])
            and x["p25"] >= 135
        )
        assert (
            len(x["values"]) == 16
            and x["votes"] == sum(z > 0 for z in x["values"]) >= 12
        )
        assert 15 <= x["grade"]["mean"] <= 25
        assert d["counts"][k]["yen"] == 330 * d["counts"][k]["lookups"]
        assert all(
            set(y["parcels"]) <= d["parcels"].keys() for y in d["crossed"][k].values()
        )
        ex = d["a4"]["exposure"][k]
        assert set(ex) == {"lift", "descent", "runout", "base", "approach", "road"}
        assert all(
            not y["edge"]
            and not y["void_contact"]
            and not y["missing"]
            and y["release_m2"] == 9 * len(y["cells"])
            for y in ex.values()
        )
    assert len(d["travel"]) == 7 and all(
        name and km > 0 for name, km in d["travel"].values()
    )
    assert len(d["resort"]["areas"]) == 4 and all(
        0 < m <= 15000 and n and not area for m, n, area in d["resort"]["areas"]
    )
    assert not d["resort"]["aerialway"] and not d["resort"]["piste:type"]
    assert all(
        d["sources"][f"aka{i}"]["finding"] == "No matching dataset" for i in range(1, 7)
    )
    print("216 configurations · 3097 bases · 1234 subsets · one three-lot road review")
    return d


if __name__ == "__main__":
    check()
