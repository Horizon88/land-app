"""Check the published graph, native trials and absence of B72 parcel reuse offline."""

from collections import Counter
from pathlib import Path
import numpy as np
from scipy.sparse import coo_matrix
from scipy.sparse.csgraph import connected_components
import snowrecon_hok_b71_r4 as r
from snowrecon_stale import changes
from check_snowrecon_privacy import check_hok_b71_r4


def check():
    check_hok_b71_r4()
    paths = (r.C4, r.m.inp.HOK_B71_R4_LEDGER, r.OUT4)
    for path in paths:
        assert changes(path) == [], (path, changes(path))
    d, l, out = map(r.read, paths)
    ids = d["ids"]
    assert len(ids) == len(set(ids)) == 305622 and not set(ids) & r.frozen.excluded()
    scope = r.read(r.frozen.FILE)
    for run, key, count in [(149, "approach", 191), (150, "access150", 52)]:
        p = Path(f"docs/snowrecon_r{run}.json")
        assert len(set(scope[key])) == count
        if p.exists():
            assert set(r.read(p)["parcels"]) <= set(scope[key])
    assert len(d["towns"]) == 37 and sum(t["whole"] for t in d["towns"].values()) == 1392508
    assert all(t["outside"] + sum(t["counts"].values()) == t["whole"] for t in d["towns"].values())
    a, b = np.array(d["edges"]).T
    n, labels = connected_components(
        coo_matrix((np.ones(len(a)), (a, b)), shape=(len(ids),) * 2), directed=False
    )
    assert n == len(d["groups"]) == len(d["rows"]) == 13690
    assert sorted(j for g in d["groups"] for j in g) == list(range(len(ids)))
    for i, group in enumerate(d["groups"]):
        assert np.all(labels[group] == i)
        row = d["rows"][str(i)]
        reason = "area" if row["area"] < 30000 else "inset diagonal" if row["diagonal"] < 300 else None
        assert row.get("stop") == reason
    assert (
        sorted(
            (k for k, x in d["rows"].items() if not x.get("stop")), key=lambda k: r.order4(d["rows"][k])
        )
        == d["queue"]
    )
    assert list(l["rows"]) + l["deferred"] == d["queue"] and len(l["rows"]) == 402
    assert set(l["cacheOnlyFits"]) <= set(l["deferred"])
    assert (
        len(l["newDEM"]) == 3000
        and len(l["newRoad"]) == 177
        and set(l["newDEM"] + l["newRoad"]) <= l["pins"].keys()
    )
    assert all(len(v) == 64 for v in l["pins"].values())
    c = d["controls"]
    assert c["prescreen"] == r.read(r.CENSUS)["controls"]
    assert all(
        x["relief"] >= 145 and x["gain"] >= 80 and x["length"] >= 300
        for x in [*c["prescreen"]["bounds"].values(), c["roadBounds"]]
    )
    native = c["prescreen"]["native"]
    assert (
        native["date"]["length_m"] == 322.8203834952186
        and native["date"]["gain_m"] == 136.30673982238034
    )
    assert native["hb"] == 120.2129897380309 and native["otaru"] == 179.4794851945877
    assert c["road"][0] == 1987.3910462802137 and c["prior193"] == 193.99702364375156
    assert (
        len(c["snow91"]) == 7
        and min(c["snow91"]) == 189.08493894308512
        and max(c["snow91"]) == 210.3272144184482
    )
    assert len(l["edges"])==sum(x["edges"] for x in d["towns"].values())==1692
    assert set(l["warnings"])==set(l["rows"])
    assert all(set(x)==set(r.WARN) for x in l["warnings"].values())
    misses = []
    choices = set()
    for i, x in l["rows"].items():
        assert set(d["rows"][i]["keys"]) <= l["pins"].keys()
        f = x["fit"]
        assert not f.get("capped")
        if "pending" in f:
            assert x["status"] == "unresolved"
        elif "lines" not in f:
            assert f["margin"] > 0 and "limit" in f
        else:
            assert sorted(j for t in x["trials"] for j in t["indices"]) == list(range(len(f["lines"])))
            for t in x["trials"]:
                assert (
                    len(t["drops"]) == 16
                    and np.median(t["drops"]) == t["median"]
                    and np.percentile(t["drops"], 25) == t["p25"]
                )
                assert t["votes"] == sum(v > 0 for v in t["drops"])
                assert r.old.check_return(t["median"], t["p25"], t["votes"]) == t["status"]
            top = x["trials"][0]
            if top["status"] == "return":
                misses.append((-top["margin"], i))
            for t in x.get("options", []):
                for v in t["options"].values():
                    assert len(v["choices"]) <= 4
                    choices.update(tuple(row) for row in v["choices"])
    assert l["replay"]["returns"] == {
        i: l["rows"][i]["trials"][0]["drops"] for _, i in sorted(misses)[:10]
    }
    assert out["stages"] == Counter(x["status"] for x in l["rows"].values())
    assert choices == {tuple(x["group"]) for x in out["covers"]}
    assert Counter(x["status"] for x in out["covers"]) == {"road review": 7, "return and road": 2}
    for x in out["covers"]:
        t = x["trial"]
        road = x["road"]
        assert len(x["travel"]) == 7 and all(v["gap"] <= 5 for v in x["contacts"].values())
        assert x["lots"] == [ids[j] for j in x["group"]] and len(x["lots"]) <= 5
        assert set(x["group"]) <= set(d["groups"][int(x["block"])])
        assert all(v["count"] == 0 for v in x["mapped"].values())
        assert road["exact"] and road["key"] in l["pins"] and road["m"] == road["lower"] > 1000
        assert road["kind"] in ("国道", "都道府県道", "市町村道")
        assert t["base"]["live"] == "pass" and t["label"] == r.old.label(t["base"])
        for v in x["native"]:
            assert v["drops"] == next(y["drops"] for y in x["trials"] if v["index"] in y["indices"])
        assert not any(t["tracks"]) and t["baseVoid"] == t["corridorVoid"] == t["lineVoid"] == 0
        assert (r.old.check_return(t["median"], t["p25"], t["votes"]) == "pass") == (
            x["status"] == "road review"
        )
        if x["status"] == "road review":
            h = x["terrain"]
            assert h["cat"]["feasible"] and not h["contacts"]["cat"] and not h["contacts"]["return"]
            assert not any(v["edge"] or v["void_contact"] for v in h["segments"].values())
    assert [
        len(next(x for x in out["covers"] if x["id"] == c["id"])["group"]) for c in out["cards"]
    ] == [1, 4, 5]
    print("B71 land first · zero B72 overlap", out["stages"])


if __name__ == "__main__":
    check()
