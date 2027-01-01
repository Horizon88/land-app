"""Check the archive decision list, unchanged controls and native replay ledger."""

from collections import Counter
from check_snowrecon_r147 import inp, read, changes
from check_snowrecon_privacy import check_r155


def verify(d):
    prior, src, old = map(read, (inp.R152, inp.R153, inp.R154))
    a = d["archives"]
    assert a["base"] == "5b925f5f3ca1f0c1f2faa2c4d9cbc1de01ba2196"
    gaps = {
        i: x
        for i, x in prior["results"].items()
        if x.get("reason") == "no verified archive"
    }
    assert len(gaps) == len(a["order"]) == 1638 and set(gaps) == set(
        a["blocks"]
    ) == set(a["order"])
    assert (
        a["counts"]
        == Counter(x["status"] for x in a["blocks"].values())
        == {"not cached": 1308, "cached but unpinned": 326, "partially usable": 4}
    )
    for name, f in a["inventory"].items():
        for copy in f["copies"]:
            assert copy["matched"] == any(
                p["file"]
                and p["size"] == copy["size"]
                and p["sha256"] == copy["sha256"]
                for p in f["pins"]
            )
    assert {k for k, t in a["towns"].items() if t["extra"]} == {
        "01402",
        "01393",
        "01224",
        "01231",
        "01392",
    }
    for k, t in a["towns"].items():
        assert set(t["files"]) == {
            n
            for n in a["inventory"]
            if n.startswith(k + "-") and n.endswith("-2026.zip")
        }
        copies = [c for n in t["files"] for c in a["inventory"][n]["copies"]]
        assert t["status"] == (
            "now usable"
            if any(c["matched"] for c in copies)
            else "cached but unpinned" if copies else "not cached"
        )
        if t["extra"]:
            assert t["status"] != "now usable"
        ids = [i for i in a["order"] if k in a["blocks"][i]["missing"]]
        assert t["blocks"] == ids and t["best"] == max(
            (a["blocks"][i]["drop"] for i in ids), default=None
        )
        assert t["primary"] == sum(k == a["blocks"][i]["missing"][0] for i in ids)
    for i, x in a["blocks"].items():
        assert all(x[k] == gaps[i][k] for k in ("towns", "band", "lots", "area"))
        states = [a["towns"][k]["status"] for k in x["towns"]]
        assert x["missing"] and x["missing"] == [
            k for k in x["towns"] if a["towns"][k]["status"] != "now usable"
        ]
        assert x["status"] == (
            "partially usable"
            if "now usable" in states
            else (
                "cached but unpinned"
                if "cached but unpinned" in states
                else "not cached"
            )
        )
    q = old["results"]
    target = {i for i, x in q.items() if x["cause"] == "incomplete coverage"}
    held = {i for i, x in q.items() if x["cause"] == "no DEM1A"}
    assert (
        len(target) == 78
        and len(held) == 92
        and set(d["results"]) == target | held | {"H7767"}
    )
    z = d["lane8"]
    assert (
        not z["intersection"]
        and z["windows"] == 193
        and z["catchments"] == 153
        and z["bufferM"] == 2000
    )
    assert (
        set(z["excluded"])
        == {i for i in target if z["clearanceM"][i] <= 0}
        == {"T211", "T279", "T45"}
    )
    assert len(d["replayed"]) == 75 and set(d["replayed"]) == target - set(
        z["excluded"]
    )
    assert d["nativePins"] == {k: src["pins"][k] for i in target for k in q[i]["keys"]}
    for i, x in d["results"].items():
        assert x["status"] == "unresolved" and all(
            x[k] == q[i][k] for k in ("keys", "empty", "towns", "coverage")
        )
        if i in z["excluded"]:
            assert x["cause"] == "lane 8 reservation" and "missingPixels" not in x
            continue
        assert x["samples"] == q[i]["samples"]
        if i in held or i == "H7767":
            assert x["cause"] == q[i]["cause"] and "missingPixels" not in x
            continue
        assert z["windowGapM"][i] > 0 and x["diagnostic"] == q[i]["diagnostic"]
        assert x["cause"] == ("no DEM1A" if x["empty"] else "partial DEM1A")
        assert (
            set(x["missingPixels"]) <= set(x["keys"])
            and min(x["missingPixels"].values(), default=0) > 0
        )
        assert (x["pixels"] - sum(x["missingPixels"].values())) / x["pixels"] == x[
            "coverage"
        ]
    assert all(d[k] == old[k] for k in ("controls", "bounds", "tsukioka", "kuroishi"))
    assert d["closed"] == {
        "H1946": 78.65745592870354,
        "H9862": 54.88534159542668,
        "H12631": 28.872763982947504,
    }
    assert len(d["newRoads"]) <= 300 and all(
        k.replace("-", "/") in d["roadPins"] for k in d["newRoads"]
    )
    ranked = sorted(
        (x["margin"] / (x["limit"] or 30), i)
        for i in d["replayed"]
        for x in [src["results"][i]]
        if x["margin"] is not None
    )
    assert [(x["normalized"], x["block"]) for x in d["cards"]] == ranked[:20]
    for x in d["cards"]:
        y = src["results"][x["block"]]
        assert x["outcome"] == "unresolved" and x["reason"] == y["fit"]["reason"]
        assert all(x[k] == y[k] for k in ("margin", "line", "limit", "view"))
        assert (
            len(x["travel"]) == 7 and x["snow"]["point"] == x["point"] == x["line"][0]
        )
        assert (
            x["road"]["exact"]
            and x["road"]["key"] in d["roadPins"]
            and x["road"]["m"] == x["road"]["lower"]
        )


if __name__ == "__main__":
    verify(read(inp.R155))
    assert not changes(inp.R155)
    check_r155()
    print(
        "Run 155 verified · 1,638 archive gaps · 78 incomplete · 92 held · H7767 · 20 diagnostics"
    )
