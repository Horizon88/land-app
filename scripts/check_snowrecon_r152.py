"""Offline reconciliation of frozen reservations, outcomes and gate evidence."""

from collections import Counter
import hashlib
from pathlib import Path
from statistics import median
from check_snowrecon_r147 import inp, read, changes
from check_snowrecon_privacy import check_r152


def verify(d):
    f = Path("scripts/snowrecon_r152_scope.json")
    s = read(f)
    assert d["scope"] == hashlib.sha256(f.read_bytes()).hexdigest()
    assert s["intersection"] == d["lane5"]["intersection"] == []
    assert s["count"] == 202964 and len(s["blocked"]) == 52
    assert set(s["order"]) == set(d["results"]) and len(s["order"]) == 2024
    assert d["prior"] + len(d["results"]) == 2426
    q = d["controls"]
    assert q["hb"] == 120.2129897380309 and q["otaru"] == 179.4794851945877
    assert (q["date"]["length_m"], q["date"]["gain_m"]) == (
        322.8203834952186,
        136.30673982238034,
    )
    assert (
        len(q["covers"]) == 9
        and [175.44901958286454, 1992.5262592543108] in q["covers"]
    )
    prior = read(inp.R151)
    assert {i for i, x in prior["results"].items() if x["status"] == "pending"} == set(
        d["outer"]
    )
    assert Counter(x["status"] for x in d["outer"].values()) == {
        "pending": 62,
        "fail": 4,
    }
    for i, x in d["outer"].items():
        assert not x["uncached"]
        for t in x["samples"]:
            assert len(t["tracks"]) == 16
            if x["status"] == "fail":
                assert not any(t[k] for k in ("baseVoid", "lineVoid", "corridorVoid"))
                assert t["tracks"] == [0] * 16 and t["median"] < 145
    for z, n in [("17", 3000), ("16", 300)]:
        assert sum(k.startswith(z + "-") for k in d["new"]) <= n
    assert all(k.removesuffix(".png").replace("-", "/") in d["pins"] for k in d["new"])
    assert Counter(x["status"] for x in d["results"].values()) == d["summary"]
    assert (
        sum(sum(row.values()) for row in d["remainder"].values())
        == 2024 - d["summary"]["fail"]
    )
    for i, z in d["results"].items():
        if i in s["blocked"]:
            assert z["reason"] == "reserved" and z["reservation"] == s["blocked"][i]
        if z["status"] == "unmeasured":
            assert "fit" not in z and (i in s["blocked"] or z["missingCodes"])
        elif z["status"] == "fail":
            assert (
                z["margin"] > 0
                and z["limit"] is not None
                and not z["fit"].get("pending")
            )
        else:
            assert z["status"] == "pending" and z["reason"]
    assert len(d["cards"]) == len({x["id"] for x in d["cards"]}) == 5
    for card in d["cards"]:
        z = d["results"][card["block"]]
        t = z["traces"][z["index"]]
        assert len(card["travel"]) == 7 and len(t["drops"]) == 16
        assert median(t["drops"]) == card["median"] == t["median"]
        assert card["point"] == t["base"]["point"] and card["track"] == t["reference"]
    x = d["results"]["12763"]
    t = x["traces"][0]
    assert x["reason"] == "live snow" and t["base"]["mesh"]["G02-12"] == 76
    assert x["margin"] == t["base"]["required"] - 76 and t["road"]["exact"]
    assert t["road"]["m"] == 2578.9081214753755 and not d["append"]
    option = t["cover"]["options"][0]
    assert len(option["lots"]) == 2 and option["trial"]["median"] == 152.529827125468
    assert len(d["frontier"]) == 20
    last = 0
    for j, x in enumerate(d["frontier"]):
        assert x["normalized"] >= last and x["medianGap"] == 150 - x["median"]
        assert x["normalized"] == max(
            x["medianGap"] / 150, x["p25Gap"] / 135, x["voteGap"] / 12
        )
        assert len(x["travel"]) == 7 and x["road"]["lower"] >= 0
        if j < 10:
            assert median(x["replay"]) == x["median"]
        last = x["normalized"]


def check():
    check_r152()
    assert not changes(inp.R152), changes(inp.R152)
    d = read(inp.R152)
    verify(d)
    print(
        "Run 152", d["summary"], "zero lane 5 intersection, no passes or road reviews"
    )


if __name__ == "__main__":
    check()
