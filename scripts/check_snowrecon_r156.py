"""Offline checks for Run 156. Require complete membership, not just counts."""

from collections import Counter
from check_snowrecon_r147 import inp, read, changes
from check_snowrecon_privacy import check_r156


def verify(data):
    scope = read("scripts/snowrecon_r156_scope.json")
    source = read(inp.R155)
    census = read(inp.R145_CENSUS)
    ids = sorted(i for i, x in census["lots"].items() if not x["stop"])
    ledger = read(inp.R146)["ledger"]
    assert data["anchors"] == [
        x for x in source["cards"] if x["block"] in ("H8003", "H1518")
    ]
    assert [(x["count"], x["margin"]) for x in data["anchors"]] == [
        (17, 8.450908233540588),
        (64, 18.030728306888733),
    ]
    assert data["holds"] == {
        i: dict(reason="no DEM1A at source", prior=x["cause"], coverage=x["coverage"])
        for i, x in source["results"].items()
    }
    assert (
        len(data["holds"]) == 171
        and data["archiveDecision"] == source["archives"]["towns"]
    )
    assert data["controls"] == source["controls"] and data["closed"] == source["closed"]
    assert (
        len(scope["stopped"]) == 1910
        and not scope["intersection"]
        and not data["intersection"]
        and data["reserved"] == 274
    )
    assert all(
        not v["copies"]
        for n, v in source["archives"]["inventory"].items()
        if n.startswith(("01401-", "01409-"))
    )
    assert scope["archive"] == census["towns"]["01404"]["sha"]
    rows, sets, parcels = data["rows"], data["sets"], data["parcels"]
    assert len(rows) == len(data["order"]) == 99 and set(rows) == set(
        scope["seeds"]
    ) == set(data["order"])
    assert len(sets) == 4878 and len(parcels) == 204
    assert len(data["newRoads"]) <= 200 and all(
        k.replace("-", "/") in data["pins"] for k in data["newRoads"]
    )
    assert len([k for k in data["pins"] if k.startswith("17/")]) == 39
    assert sum(len(x["contacts"]) for x in rows.values()) == 5945
    assert sum(len(x["growth"]) for x in rows.values()) == 9022
    assert set(sets) == {k for x in rows.values() for k in x["growth"]}
    assert (
        data["summary"]
        == Counter(x["gate"] for x in sets.values())
        == dict(gain=2819, average=314, land=1730, short=15)
    )

    def score(k):
        x = sets[k]
        return (x["margin"] / x["limit"], len(x["lots"]), k)

    assert data["replayed"] == sorted(sets, key=score)[:10]
    assert sum(x["previous"] is not None for x in sets.values()) == 2246
    assert set(data["discretion"]) == {
        k for k, t in sets.items() if t["gate"] == "gain" and t["margin"] <= 5
    }
    assert len(data["discretion"]) == 83
    for k, t in sets.items():
        if k in data["discretion"]:
            p = data["discretion"][k]
            assert abs(p["gain"] - t["actual"]) < 1e-8 and len(p["drops"]) == 16
            assert p["votes"] == sum(v > 0 for v in p["drops"])
            assert p["road"]["exact"] and p["snow"]["point"] == p["line"][0]
            assert all(
                p["failures"].get(name, 0) == max(0, gap)
                for name, gap in {
                    "median": 150 - p["median"],
                    "p25": 135 - p["p25"],
                    "votes": 12 - p["votes"],
                    "cross": p["cross"] - 8,
                    "pitch": max(-p["pitchMin"], p["pitchMax"] - 30),
                    "average": max(8 - p["average"], p["average"] - 27),
                    "clearance": 10 - p["clearance"],
                    "short": 300 - p["length"],
                    "long": p["length"] - 1200,
                }.items()
            )
            if t["status"] == "fail":
                assert p["failures"] and (
                    p["median"] < 150
                    or p["p25"] < 135
                    or p["cross"] > 8
                    or p["clearance"] < 10
                    or p["votes"] < 12
                )
            else:
                assert t["status"] == "discretion case" and not p["failures"]
        assert len(set(t["lots"])) == len(t["lots"]) <= 5
        assert all(not parcels[i]["stops"] for i in t["lots"])
        assert (
            (t["status"] == "fail" or k in data["discretion"])
            and t["margin"] > 0
            and abs(t["limit"] - t["actual"] - t["margin"]) < 1e-10
        )
        assert (
            t["limit"]
            == {"gain": 80, "average": 8, "land": 10, "short": 300}[t["gate"]]
        )
        assert 0 <= t["steepShare"] <= 1 and t["longestM"] >= 0
        assert t["voidPixels"] == sum(parcels[i]["missing"] for i in t["lots"])
        if t.get("line"):
            ref = data["diagnostics"][t["diagnosticRef"]]
            assert ref["point"] == t["line"][0] == ref["snow"]["point"]
            assert ref["snow"]["z"] == t["base_m"] and len(ref["travel"]) == 7
        else:
            assert t["previous"] is not None
        if t["previous"] is not None:
            old = ledger[t["previous"]]
            assert sorted(ids[j] for j in old[0]) == t["lots"] and old[4:6] == [
                t["gate"],
                t["margin"],
            ]
    for h, x in rows.items():
        assert all(x[k] == v for k, v in scope["seeds"][h].items())
        old = ledger[int(x["source"].split("/")[1])]
        assert (
            old[4:6] == [x["gate"], x["margin"]]
            and [ids[j] for j in old[0]] == x["lots"]
        )
        assert x["km"] <= 40 and len(x["lots"]) < 5 and x["missing"] == 0
        assert len(x["travel"]) == 7 and x["best"] == min(x["growth"], key=score)
        for y in (x, sets[x["best"]]):
            assert y["snow"]["live"] == "pass" and y["snow"]["point"] == y["line"][0]
            assert (
                y["road"]["exact"]
                and y["road"]["key"] in data["pins"]
                and y["road"]["m"] <= 1000
            )
        singles = {v[0] for v in x["growth"].values() if len(v) == 1}
        for i, t in x["contacts"].items():
            assert 0 <= t["gap"] <= 5 and t["overlap"] >= 0 and t["edge"] >= 0
            assert t["eligible"] == (not parcels[i]["stops"])
            assert (i in singles) == (t["eligible"] and t["connected"])
            assert (
                t["above"] == parcels[i]["high"] - x["high"]
                and t["below"] == x["low"] - parcels[i]["low"]
            )
        for k, add in x["growth"].items():
            assert (
                1 <= len(add) <= 2
                and singles.intersection(add)
                and sorted(x["lots"] + add) == sets[k]["lots"]
            )


if __name__ == "__main__":
    verify(read(inp.R156))
    assert not changes(inp.R156)
    check_r156()
    print("Run 156 verified · 99 sets · 5,945 contacts · 4,878 unique growths")
