"""Reconcile the immutable census, native gap audit and diagnostic frontier."""

from collections import Counter
from check_snowrecon_r147 import inp, read, changes
from check_snowrecon_privacy import check_r154


def verify(d, c):
    old = read(inp.R153)
    pending = {i: x for i, x in old["results"].items() if x["status"] == "unresolved"}
    assert len(pending) == 174 and sum(k.startswith("H") for k in pending) == 120
    assert set(d["results"]) == set(pending) | set(c["queue"])
    assert (
        d["controls"] == old["controls"]
        and d["bounds"] == old["bounds"]
        and d["tsukioka"] == old["tsukioka"]
    )
    assert (
        d["kuroishi"]
        == old["results"]["T145"]["trials"][0]["median"]
        == 137.1378731895062
    )
    assert d["lane7"]["count"] == 193 and not d["lane7"]["intersection"]
    assert (
        set(d["lane7"]["bufferedGapM"]) == set(d["results"])
        and min(d["lane7"]["bufferedGapM"].values()) > 0
    )
    assert Counter(x["status"] for x in c["towns"].values()) == {
        "verified": 27,
        "prior": 14,
        "no usable archive": 206,
    }
    counts = Counter()
    for code, x in c["towns"].items():
        if x["status"] != "verified":
            continue
        q = x["extract"]
        assert (
            x["size"] > 0
            and len(x["sha"]) == 64
            and x["contacts"] == x["prior"] + x["belowHalf"] + x["checked"]
        )
        assert x["prior"] == len(q["excludedPrior"]) and (
            not x["prior"] or q["priorSource"]
        )
        assert x["belowHalf"] == len(q["small"]) and all(
            0 <= r[1] < 0.5 for r in q["small"]
        )
        counts.update({k: x[k] for k in ("contacts", "prior", "belowHalf", "checked")})
    assert counts == dict(contacts=307040, prior=304970, belowHalf=2068, checked=2)
    assert sum(x["stop"] == "qualified" for x in c["cells"].values()) == 4605
    for x in c["cells"].values():
        if x["stop"] == "qualified":
            assert (
                x["cm"] >= 172 + 10.709340522994108
                and x["share"] >= 0.3
                and x["relief"] >= 150
            )
    (k,) = c["queue"]
    lot = c["lots"][k]
    assert (
        not lot["stop"]
        and "protection" in lot["review"]
        and lot["layers"]["protection"]["widthM"][1] <= 5
    )
    x = d["results"][k]
    assert (
        x["fit"]["coverage"] == 1
        and x["fit"]["profiled"] == 24541
        and not x["fit"]["fit_count"]
        and x["fit"]["margin"] == x["diagnostic"]["cross_deg"] - 8 > 0
        and len(x["neighbors"]) == 10
    )
    assert not any(x["samples"][0][j] for j in ("baseVoid", "lineVoid", "corridorVoid"))
    ranks = []
    for i, prior in pending.items():
        z = d["results"][i]
        assert z["keys"] == prior["keys"] and z["empty"] == prior["empty"]
        assert all(old["pins"][key] == d["pins"][key] for key in z["keys"])
        assert z["samples"] == prior.get("samples", [])
        assert (
            z["evidence"]["label"] == "held: DEM1A required / accept_bounded_voids off"
        )
        if z["status"] == "fail":
            b = z["bound"]
            assert (
                z["coverage"] == 1
                and not b["missing"]
                and b["actual"] == b["high"] - b["low"]
                and b["margin"] == 80 - b["actual"] > 0
            )
        else:
            assert z["status"] == "unresolved"
        if not z["coverage"]:
            assert z["cause"] == "no DEM1A" and z["empty"]
        if any(
            v[j] for v in z["samples"] for j in ("baseVoid", "lineVoid", "corridorVoid")
        ):
            assert z["cause"] == "void on route"
        q = z.get("bound", prior)
        if q["margin"] is not None:
            ranks.append((q["margin"] / (q["limit"] or 30), i))
    assert sorted(ranks)[:20] == [(x["normalized"], x["block"]) for x in d["frontier"]]
    assert [i for _, i in sorted(ranks)[:10]] == d["replayed"]
    assert (
        Counter(x["status"] for x in d["results"].values())
        == d["summary"]
        == {"unresolved": 171, "fail": 4}
    )
    assert len({x["id"] for x in d["cards"]}) == 24
    for x in d["cards"]:
        assert (
            len(x["travel"]) == 7
            and x["road"]["exact"]
            and x["road"]["lower"] == x["road"]["m"]
        )
    assert Counter(k[:2] for k in d["new"]) == {"17": 37, "16": 53, "15": 346, "14": 4}
    for key in d["new"]:
        assert (
            key in d["dem5a"]
            or key in c["coarsePins"]
            or key.removesuffix(".png").replace("-", "/") in d["pins"]
        )


if __name__ == "__main__":
    check_r154()
    for p in (inp.R154_CENSUS, inp.R154):
        assert not changes(p), changes(p)
    verify(read(inp.R154), read(inp.R154_CENSUS))
    print(
        "Run 154 · 174 replays and 1 new native check · 171 unresolved, 4 failed · lane 7 clear"
    )
