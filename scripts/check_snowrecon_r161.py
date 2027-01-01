"""Offline checks of Run 161 growth, prior holds and measured frontier."""

from collections import Counter
from check_snowrecon_r147 import inp, read, changes
from check_snowrecon_privacy import check_r161


def verify(d):
    c = read("docs/snowrecon_r161_census.json")
    old = read(inp.R160)
    g = d["growth"]
    assert g["controls"] == c["controls"]
    for key in old["replay"]:
        x = old["trials"][key]
        assert (
            abs(g["controls"][key][0] - x["road"]) < 1e-6
            and g["controls"][key][1] == x["actual"]
        )
    for key in ("date", "otaru", "otaruRoad", "hb"):
        assert g["controls"][key] == old["controls"][key]
    assert len(g["origins"]) == 146 and len(g["rows"]) == 1238
    assert len({tuple(x["members"]) for x in g["rows"]}) == 1238
    focus = [v for v in g["rows"] if "O1-4-1474" in v["parents"]]
    assert len(focus) == 6 and max(x["bound"] for x in focus) == 139.38
    assert Counter(x["status"] for x in g["rows"]) == {
        "native relief ceiling": 1123,
        "gain": 70,
        "length": 23,
        "clearance": 20,
        "pitch": 1,
        "unresolved (no DEM1A)": 1,
    }
    for x in g["rows"]:
        members = set(x["members"])
        assert len(members) == len(x["members"]) <= 5
        for parent in x["parents"]:
            reached = set(g["origins"][parent])
            assert reached < members
            while reached != members:
                more = {
                    v
                    for k in reached
                    for v, t in g["contacts"][k].items()
                    if v in members - reached and t["eligible"] and t["joined"]
                }
                assert more
                reached.update(more)
        if "resolution" in x:
            assert d["rows"][x["resolution"]]["status"] == x["status"]
    assert len(c["cases"]) == len(d["rows"]) == 2447
    assert len(c["blocks"]) == len(d["blockBounds"]) == 80
    assert set(d["sourceOutcomes"]) == {
        k
        for k, v in old["results"].items()
        if v["status"] in ("snow hold", "native coverage unresolved")
    }
    assert Counter(x["before"] for x in d["sourceOutcomes"].values()) == {
        "snow hold": 359,
        "native coverage unresolved": 1857,
    }
    assert (
        sum(
            x["area"] < 30000 and x["before"] == "native coverage unresolved"
            for x in d["sourceOutcomes"].values()
        )
        == 59
    )
    for x, y in zip(c["cases"], d["rows"]):
        assert (
            x["members"] == y["members"]
            and len(x["members"]) <= 5
            and x["town"].startswith("01")
        )
        assert y["status"] not in ("pass", "lead", "inside")
        if "cells" in y:
            assert y["baseRoad"] <= 1000 and not y["missing"]
            assert sum(y["cells"].values()) == y["bases"]
            assert y["snowPassBases"] == sum(
                n for k, n in y["cells"].items() if (y["depths"][k] or 0) >= 159.41
            )
    assert (
        len(d["cards"]) == 21
        and len(d["replay"]) == 10
        and d["order"][:10] == d["replay"]
    )
    for x in d["cards"]:
        t = d["trials"][x["key"]]
        assert (
            x["count"] <= 5
            and len(x["travel"]) == 7
            and x["point"] == t["point"]
            and t["road"] <= 1000
        )
        assert abs(t["actual"] - t["limit"]) == t["margin"] > 0
    assert len(d["roadReviews"]) == 246
    for k, v in d["roadReviews"].items():
        assert (
            v["road"] == old["reviews"][k]["road"]
            and v["penalty"] == v["road"] - 1000 > 0
        )
    assert len(c["newRoad"]) <= 200 and len(d["newDEM"]) <= 1200
    assert (
        set(c["newRoad"]) <= c["pins"].keys() and set(d["newDEM"]) <= d["pins"].keys()
    )
    assert all(float(x.split()[-1].removesuffix("Gi")) >= 6 for x in d["disk"])
    for v in d["atlas"].values():
        assert 0 <= v["measuredM2"] <= v["snowM2"] + 1e-6 <= v["m2"] + 1e-5


if __name__ == "__main__":
    verify(read(inp.R161))
    assert not changes(inp.R161)
    check_r161()
    print("Run 161 · 146 seeds, 1238 growth sets, 2216 original holds, 21 diagnostics")
