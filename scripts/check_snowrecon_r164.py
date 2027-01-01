"""Verify offline accounting, evidence limits, source identity and native holds."""

from collections import Counter
from check_snowrecon_r163 import read, inp, changes, DETAIL
from check_snowrecon_privacy import check_r164

AUDIT = "docs/snowrecon_r164_ledger.json"


def verify_row(x):
    assert x["native"] == "unresolved (no DEM1A)"
    h = x["bound"]
    assert x["returnCeiling"] == h
    if x["unobserved"]:
        assert h is None and not any(
            k in x for k in ("returnGap", "gainGap", "reliefGap", "p25Gap")
        )
    else:
        assert (
            h == x["hi"] - x["lo"]
            and x["returnGap"] == 150 - h
            and x["p25Gap"] == 135 - h
            and x["reliefGap"] == 145 - h
            and x["gainGap"] == 80 - h
        )
    if x["reason"] == "inset span":
        assert x["lift"]["span"] < 300 and x["spanGap"] == 300 - x["lift"]["span"]
    elif x["reason"] == "relief":
        assert h is not None and h < 140
    elif x["reason"] == "return median":
        assert h is not None and 140 <= h < 145
    else:
        assert x["reason"] == "native void" and (h is None or h >= 145)
    assert x["label"].startswith(
        "final:" if x["reason"] != "native void" else "unresolved:"
    )
    for tag in ("nativeDiagnostic", "lift"):
        best = x.get(tag, {}).get("best")
        if best:
            assert (
                300 <= best["length"] <= 1200
                and best["road"] <= 1000
                and best["gain"] >= 75
                and best["clearance"] >= 10 - 1e-7
            )
            assert 8 <= best["average"] <= 27 and best["excessDegrees"] == max(
                0, -best["pitch"][0], best["pitch"][1] - 30, best["cross"] - 8
            )


def verify(d, a):
    old = read(DETAIL)
    p = read(inp.R163)
    assert d["pins"] == a["pins"] and len(a["pins"]) <= 400
    assert not a["passes"] and not a["nativeRequests"] and not a["roadRequests"]
    assert not a["intersection"] and a["replay"] == old["replay"]
    assert all(
        p[k] == d[k]
        for k in (
            "cards",
            "controls",
            "screen",
            "roadReviews",
            "atlas",
            "vertical",
            "blocks",
        )
    )
    assert max(x["relief"] for x in d["screen"].values() if x["ha"]) == 124.4853515625
    assert set(a["voidParents"]) == set(old["sourceVoidKeys"])
    for k, t in a["voidParents"].items():
        _, i, j = map(int, k.split("/"))
        assert t == f"15/{i//4}/{j//4}" and a["pins"][t]["pixels"] == 0
    assert all(
        k.startswith("15/") and len(v["digest"]) == 64 for k, v in a["pins"].items()
    )
    for k, x in a["lots"].items():
        assert (
            x["void"] == sum(old["lots"][k]["void"].values())
            and set(x["parents"]) <= a["pins"].keys()
        )
    assert d["legacy"] == a["legacy"] and d["counts"] == a["counts"]
    for tag, n in [("subsets", 28180), ("endpoints", 3), ("groups", 55), ("gaps", 11)]:
        group = a["subsets"] if tag == "subsets" else a["legacy"][tag]
        assert len(group) == n and group.keys() == old[tag].keys()
        assert Counter(x["label"] for x in group.values()) == a["counts"][tag]
        for k, x in group.items():
            verify_row(x)
            if tag != "subsets":
                continue
            prefix = next(t for t in old["members"] if k.startswith(t + "-"))
            indices = k[len(prefix) + 1 :].split("-")
            parts = [a["lots"][old["members"][prefix][int(i)]] for i in indices]
            assert (
                1 <= len(parts) <= 5
                and x["unobserved"] == sum(v["unobserved"] for v in parts) > 0
            )
            assert x["observedRange"] == max(
                v["hi"] for v in parts if v["hi"] is not None
            ) - min(v["lo"] for v in parts if v["lo"] is not None)
            assert ("nativeDiagnostic" in x) == (x["observedRange"] >= 75)
    assert d["closed"] == sum(
        x["reason"] == "inset span" for x in a["subsets"].values()
    )
    assert sum(x["count"] for x in d["examples"].values()) == 28180
    r = a["recovery"]
    f = read(inp.R155)["archives"]
    assert len(r["blocks"]) == len(set(r["order"])) == 1638
    assert list(r["towns"])[0] == "01459" and len(r["towns"]) == 14
    assert d["recovery"]["towns"] == r["towns"]
    for k, x in f["blocks"].items():
        b = r["blocks"][k]
        assert (
            x["missing"] == b["missing"]
            and x["drop"] == b["relief"]
            and x["band"] == b["band"]
        )
    for code, t in r["towns"].items():
        assert code.startswith("01") and t["status"] in ("mismatch", "not found")
        assert set(f["towns"][code]["files"]) <= t["archives"].keys()
        for name, v in t["archives"].items():
            assert v["pins"] == f["inventory"].get(name, {}).get("pins", [])
            for copy in v["copies"]:
                assert not copy["verified"] and not any(
                    all(copy[i] == pin[i] for i in ("sha256", "size"))
                    for pin in v["pins"]
                )


if __name__ == "__main__":
    verify(read(inp.R164), read(AUDIT))
    assert not changes(inp.R164)
    check_r164()
    print(
        "Run 164 · 28,180 evidence records, 69 referrals, 1,638 archive holds, no promotion"
    )
