"""Offline Run 165 accounting and route audits. No network or terrain cache."""

from collections import Counter
from statistics import median, quantiles
import shapely as sh
from check_snowrecon_r147 import changes, read, inp
from check_snowrecon_privacy import check_r165

FULL = "docs/snowrecon_r165_ledger.json"


def check_return(r):
    grids = r["grids"]
    assert len(grids) == r["measured"] == 16
    assert len({(t["step"], tuple(t["offset"])) for t in grids}) == 16
    drops = [t["drop"] for t in grids]
    assert all(t["valid"] and t["baseValid"] for t in grids)
    assert r["votes"] == sum(v > 0 for v in drops) >= 12
    assert abs(median(drops) - r["median"]) < 1e-8
    assert abs(quantiles(drops, n=4, method="inclusive")[0] - r["p25"]) < 1e-8
    assert r["medianGap"] == 150 - r["median"] > 5 and r["p25Gap"] == 135 - r["p25"]


def check_mask(x):
    # The exact pixel masks are used during replay. This independent test
    # also fails if a published route intersects the displayed void layer.
    holes = sh.geometry.shape(x["voids"])
    assert not holes.is_empty
    sh.prepare(holes)
    assert holes.disjoint(sh.geometry.shape(x["corridor"]))
    assert holes.disjoint(sh.geometry.shape(x["line"]))
    for side in x["samples"]:
        assert holes.disjoint(sh.LineString(side))
    for grid in x["crb"]["grids"]:
        assert holes.disjoint(sh.LineString(grid["track"]))
        assert holes.disjoint(sh.MultiPoint(grid["track"]))


def verify(d, a):
    prior = read("docs/snowrecon_r164_ledger.json")
    previous = read("docs/snowrecon_r163_ledger.json")
    assert a["proof"]["controls"] == read(inp.R164)["controls"]
    assert a["proof"]["intersection"] == 0 and set(a["proof"]["lanes"]) == set(
        map(str, range(12, 17))
    )
    assert a["proof"]["lanes"]["15"]["count"] == 131857
    assert not any(a[k] for k in ("passes", "reviews", "newDEM", "newRoad"))
    assert not any(a["untestedByBand"].values())
    rows = a["rows"]
    assert rows.keys() == prior["subsets"].keys() == previous["subsets"].keys()
    assert len(rows) == 28180 and len(a["order"]) == 27897
    assert len(a["order"]) + 9 + 9 + 10 < 30000
    assert Counter(v["stage"] for v in rows.values()) == d["counts"]
    assert a["order"] == sorted(
        (k for k, x in rows.items() if x["range"] >= 75 or x["span"] >= 300),
        key=lambda k: (
            rows[k]["range"] < 75,
            rows[k]["band"],
            not rows[k]["clear"],
            -rows[k]["range"],
            k,
        ),
    )
    assert sum(x["range"] >= 75 for x in rows.values()) == 1509
    assert sum(x["status"] == "fail" for x in rows.values()) == 355
    for k, x in rows.items():
        old = prior["subsets"][k]
        assert x["range"] == old["observedRange"] and x["span"] == old["lift"]["span"]
        b = next(p for p in previous["members"] if k.startswith(p + "-"))
        parts = [
            a["lots"][previous["members"][b][int(i)]]
            for i in k[len(b) + 1 :].split("-")
        ]
        assert 1 <= len(parts) <= 5
        assert x["bound"] == max(t[1] for t in parts) - min(t[0] for t in parts)
        assert (
            0 < x["missing"] < x["pixels"]
            and x["share"] == (x["pixels"] - x["missing"]) / x["pixels"]
        )
        assert x["status"] == (
            "fail" if x["span"] < 300 else "unresolved (DEM1A gaps)"
        )
        assert x["margin"] == abs(x["limit"] - x["actual"]) > 0
        if x["stage"] == "native range":
            assert x["actual"] == x["bound"] < 75
        if x["stage"] == "corridor":
            assert not x["roadBases"] and x["actual"] > 1000
        if x["stage"] == "gain":
            assert x["actual"] < 75
        if x["stage"] in ("prior span", "span"):
            assert x["actual"] == x["span"] < 300
        assert x["returnTested"] == (k in a["stations"]) == bool(x.get("validLines"))
        if x["returnTested"]:
            for v in x["validLines"]:
                assert (
                    v["gain"] >= 75
                    and v["clearance"] >= 10 - 1e-7
                    and v["road"] <= 1000
                )
                assert 300 <= v["length"] <= 1200 and 8 <= v["average"] <= 27
                assert v["cross"] <= 8 and 0 <= min(v["pitch"]) <= max(v["pitch"]) <= 30
                t = a["stations"][k][str(v["base"])]
                assert (
                    t["road"] == v["road"]
                    and t["snow"]["point"] == t["point"]
                    and len(t["travel"]) == 7
                )
                check_return(t["crb"])
    assert len(d["cards"]) == len(a["stations"]) == 9
    assert sum(map(len, a["stations"].values())) == 15
    assert len(a["proof"]["checks"]) == 9 and all(
        x["rejected"] == ["corridor", "track", "sample"] for x in a["proof"]["checks"]
    )
    for x in d["cards"]:
        diag = prior["subsets"][x["key"]]["nativeDiagnostic"]
        assert x["context"] == diag["context"] and x["travel"] == diag["travel"]
        assert x["line"] == diag["best"]["line"] and x["base"] == x["snow"]["point"]
        assert x["status"] == "unresolved · measured return short" and x["road"] <= 1000
        assert x["corridorValid"] and x["voidDistance"] > 10
        assert x["clearance"] >= 10 - 1e-7 and x["gain"] >= 80 and x["cross"] <= 8
        assert len(x["reduced"]["members"]) == len(x["cover"]["smallest"]) <= 3
        assert x["reduced"]["area"] >= 30000 and x["reduced"]["median"] < 145
        check_return(x["crb"])
        check_mask(x)
    assert (
        len(d["frontier"]) == 20
        and list(d["frontier"]) == a["ranking"]
        and a["replay"] == a["ranking"][:10]
    )
    assert all(x["status"] == rows[k]["status"] for k, x in d["frontier"].items())
    assert all(len(x["travel"]) == 7 for x in d["frontier"].values())
    assert d["roadReviews"] == read(inp.R164)["roadReviews"]


if __name__ == "__main__":
    verify(read(inp.R165), read(FULL))
    check_r165()
    assert not changes(inp.R165)
    print("Run 165 · 27,897 sets, nine original lifts, 15 bases, zero pass")
