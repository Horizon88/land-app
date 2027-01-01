"""Check frozen membership and geometry bounds without network or private caches."""

from collections import Counter
from check_snowrecon_r147 import inp, read, changes
from check_snowrecon_privacy import check_r157


def verify(d):
    scope = read("scripts/snowrecon_r157_scope.json")
    blocks = read("scripts/snowrecon_r157_subsets.json")
    prior = read(inp.R156)
    growth = {
        k: x["lots"]
        for k, x in prior["sets"].items()
        if x["gate"] == "gain"
        and x["margin"] <= 15
        or x["gate"] == "clearance"
        and x["actual"] >= 5
    }
    assert scope["growth"] == growth and len(growth) == 1395
    assert len(prior["discretion"]) == 83
    rows = d["rows"]
    assert len(rows) == 7684 and len(d["order"]) == len(set(d["order"])) == 44
    assert Counter(x["status"] for x in rows.values()) == {
        "fail": 7226,
        "unresolved": 458,
    }
    assert d["holds"] == prior["holds"] and len(d["holds"]) == 171
    assert d["archiveDecision"] == prior["archiveDecision"]
    assert d["reserve"] == blocks["reserve"] and min(d["reserve"].values()) > 3000
    assert not d["intersection"] and not d["lane9"]["intersection"]
    assert (
        d["lane9"]["checked"] == len(d["parcels"]) == 302
        and d["lane9"]["windows"] == 86
    )
    assert d["lane9"]["head"] == "ab2e541e0b4486580a78673b77f689722f545aa6"
    assert len(d["downloads"]["17"]) == 16 and len(d["downloads"]["16"]) == 2
    for names in d["downloads"].values():
        for name in names:
            assert name.split(".")[0].replace("-", "/") in d["pins"]
    c = d["controls"]
    for i, gain in [
        ("date", 136.30673982238034),
        ("otaruLift", 140.18571173047624),
        ("biei", 150.5350269591135),
    ]:
        assert c[i]["gain_m"] == gain and max(map(abs, c[i]["fixedDelta"])) < 1e-6
    assert c["hb"] == 120.2129897380309
    assert (
        c["8003"]["margin"] == 8.450908233540588
        and c["1518"]["margin"] == 18.030728306888733
    )
    for name, n, best in [
        ("growth", 1395, 71.70400952253198),
        ("8003", 853, 74.68800021420164),
        ("1518", 5436, 63.07610036783487),
    ]:
        sets = growth if name == "growth" else blocks["blocks"][name]["sets"]
        assert len(sets) == n
        assert max(rows[k].get("component", {}).get("gain", 0) for k in sets) == best
        for k, lots in sets.items():
            x = rows[k]
            assert (
                x["group"] == name
                and x["lots"] == lots
                and 1 <= len(set(lots)) == len(lots) <= 5
            )
            assert all(i in d["edges"] and not d["parcels"][i]["stops"] for i in lots)
            assert x["status"] == ("unresolved" if x["voids"] else "fail")
            assert "candidate" not in x and x["crb"] == "untested · no lift"
            if name == "growth":
                assert abs(x["coarse"]["gain"] - prior["sets"][k]["actual"]) < 1e-7
            for layer in ("coarse", "fine", "component"):
                if layer in x:
                    assert x[layer]["first"] and len(x[layer]["line"]) == 2
            if "component" in x:
                p = x["component"]
                assert (
                    300 <= p["length"] <= 1200
                    and x["limit"] == "gain"
                    and x["margin"] == 80 - p["gain"] > 5
                )
            elif x.get("diameter", 0) < 300:
                assert x["limit"] == "inset diameter" and x["margin"] == 300 - x.get(
                    "diameter", 0
                )
            else:
                assert x["eligiblePairs"] == 0
    for v in d["edges"].values():
        for k, y in v.items():
            assert k in d["parcels"] and 0 <= y["gap"] <= 5
    first = rows[d["order"][0]]
    assert (
        first["coarse"]["gain"] == 79.87178526543269
        and first["fine"]["gain"] == 83.73184810582035
    )
    assert (
        first["fine"]["clearance"] == 0 and first["fine"]["cross"] == 30.41331598650385
    )
    for k in d["order"]:
        x = rows[k]
        assert not x["voids"] and len(x["travel"]) == 7 and x["road"]["exact"]
        assert 0 <= x["steepShare"] <= 1 and x["longestM"] >= 0


if __name__ == "__main__":
    verify(read(inp.R157))
    assert not changes(inp.R157)
    check_r157()
    print("Run 157 verified · 7,684 shapes · 44 replays · zero lane 9 overlap")
