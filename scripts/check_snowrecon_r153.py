"""Offline reconciliation against the frozen census and the Run 152 survey."""

from collections import Counter
from statistics import median
from check_snowrecon_r147 import inp, read, changes
from check_snowrecon_privacy import check_r153


def verify(d, c):
    s = read("scripts/snowrecon_r153_scope.json")
    prior = read(inp.R152)
    assert len(s["pending"]) == 122 and sum(d["archiveGaps"].values()) == 1638
    assert c["lane6"]["head"] == s["publishedLane6"]
    assert c["lane6"]["reserved"] == len(set(d["reserved"])) == 409
    assert len(d["hokHashes"]) == 27146
    assert not set(d["reserved"]).intersection(c["ids"] + d["hokHashes"])
    assert not c["lane6"]["intersection"]
    assert len(c["ids"]) == 8959 and set(c["ids"]) == {
        k for k, x in c["lots"].items() if not x.get("stop")
    }
    assert all(x.get("source") for x in c["lots"].values() if x.get("stop") == "prior")
    assert len(c["towns"]) == 98
    assert sum(x["status"] == "verified" for x in c["towns"].values()) == 14
    assert sum(x["stop"] == "qualified" for x in c["cells"].values()) == 2075
    for x in c["cells"].values():
        if x["stop"] == "qualified":
            assert (
                x["cm"] >= 172 + 10.709340522994108
                and x["share"] >= 0.3
                and x["reliefLower"] >= 150
            )
    assert len(c["groups"]) == 751 and sorted(
        j for g in c["groups"] for j in g
    ) == list(range(len(c["ids"])))
    assert len(c["queue"]) == 66 and set(c["queue"]) == {
        i for i, x in c["rows"].items() if not x.get("reason")
    }
    for i, x in c["rows"].items():
        if x.get("reason"):
            assert (
                x["margin"]
                == x["limit"] - x["area" if x["reason"] == "area" else "diagonal"]
                > 0
            )
    rows = d["results"]
    assert set(rows) == {"H" + i for i in s["pending"]} | {"T" + i for i in c["queue"]}
    assert (
        Counter(x["status"] for x in rows.values())
        == d["summary"]
        == {"fail": 14, "unresolved": 174}
    )
    ranks = []
    for k, z in rows.items():
        if k.startswith("H"):
            assert not z["uncached"] and z["fit"] == prior["results"][k[1:]]["fit"]
        assert all(j in d["pins"] for j in z["keys"])
        if z["status"] == "fail":
            assert z["margin"] > 0 and z["limit"] > 0 and not z["fit"].get("pending")
            for t in z.get("samples", []) + z.get("traces", []):
                assert not any(t[j] for j in ("baseVoid", "lineVoid", "corridorVoid"))
        if z.get("traces"):
            for t in z["traces"]:
                assert (
                    median(t["drops"]) == t["median"] < 145 and t["tracks"] == [0] * 16
                )
            t = z["traces"][z["index"]]
            assert z["margin"] == 150 - t["median"]
            ranks.append(
                (
                    max(
                        z["margin"] / 150,
                        (135 - t["p25"]) / 135,
                        (12 - t["votes"]) / 12,
                    ),
                    k,
                )
            )
        elif z["margin"] is not None:
            ranks.append((z["margin"] / (z["limit"] or 30), k))
    assert sorted(ranks)[:20] == [(x["normalized"], x["block"]) for x in d["frontier"]]
    assert d["replayed"] == [x["block"] for x in d["frontier"][:10]]
    assert len(d["cards"]) == 4
    for x in d["frontier"] + d["cards"]:
        assert len(x["travel"]) == 7 and x["road"]["lower"] > 0
        z = rows[x["block"]]
        if "normalized" in x:
            assert (
                x["margin"] == z["margin"]
                and x["outcome"] == z["status"]
                and x["snow"]["point"] == x["point"]
            )
        else:
            assert x["median"] == z["traces"][z["index"]]["median"]
    assert all(x.removesuffix(".png").replace("-", "/") in d["pins"] for x in d["new"])
    assert Counter(x[:2] for x in d["new"]) == {"17": 90, "16": 300}
    assert d["controls"] == prior["controls"]
    assert d["tsukioka"] == dict(
        tiles=32,
        relief_m=281.250395591783,
        return_m=165.6226249382113,
        median_m=151.20971710564777,
        p25_m=145.4875212716246,
    )


if __name__ == "__main__":
    check_r153()
    for p in (inp.R153_CENSUS, inp.R153):
        assert not changes(p), changes(p)
    verify(read(inp.R153), read(inp.R153_CENSUS))
    print(
        "Run 153 verified · 188 outcomes, zero lane 6 overlap, 20 frontier measurements"
    )
