"""Offline checks including measured parcel disjointness and a native witness."""

from collections import Counter
from statistics import median
import json
from pathlib import Path
import numpy as np
import shapely as sh
from snowrecon_b71_r7_scope import seeds, fingerprint, read, sha, SCOPE
from snowrecon_stale import changes
from check_snowrecon_privacy import check_b71_r7
import snowrecon_inputs as inp


def check():
    check_b71_r7()
    for p in [inp.B71_R7_LEDGER, inp.B71_R7]:
        assert not changes(p), changes(p)
    a, d, l, s = map(read, [inp.B71_R7_ARCHIVES, inp.B71_R7, inp.B71_R7_LEDGER, SCOPE])
    assert a["commit"] == s["base"]
    for p, h in s["pins"].items():
        assert sha(Path(p).read_bytes()) == h, p
    assert len(a["files"]) == 77 and sum(map(len, a["files"].values())) == 242
    for f, files in a["files"].items():
        for t in files:
            assert t["matches"] == [
                pin["file"]
                for pin in a["pins"][f]
                if (pin["sha256"], pin["size"]) == (t["sha256"], t["size"])
            ]
    assert len(a["towns"]) == 119 and len(d["rows"]) == len(s["windows"]) == 193
    assert [r["id"] for r in d["rows"]] == list(s["windows"])
    assert {x["id"]: fingerprint(x["window"]) for x in seeds()} == s["windows"]
    for code, t in a["towns"].items():
        options = [f for f in a["files"] if f.startswith(code + "-")]
        status = (
            "now usable"
            if any(v["matches"] for f in options for v in a["files"][f])
            else "cached but unpinned" if options else "not cached"
        )
        assert t["status"] == status
    assert (
        Counter(x["archive"] for x in d["rows"])
        == a["counts"]
        == {"now usable": 45, "cached but unpinned": 7, "not cached": 141}
    )
    assert (
        Counter(x["verdict"] for x in d["rows"])
        == d["counts"]
        == {
            "terrain-ready: pass pending lot cover": 1,
            "fail": 17,
            "unresolved (mapped footprint limit)": 130,
            "unresolved (void)": 15,
            "no remaining footprint": 30,
        }
    )
    assert len(l["new"]) == 1407 and sum(k.startswith("16-") for k in l["new"]) == 300
    assert set(l["new"].values()) <= set(l["pins"].values())
    assert set(d["ranking"][:11]) == set(l["replay"])
    assert len(l["reserved"]) == s["held"] == 36105 and fingerprint(l["reserved"]) == s["heldHash"]
    cover = l["cover"]
    assert cover["name"] == "15461-1106-2026.zip" and cover["count"] == 23949
    assert len(cover["lots"]) == 394 and not set(l["reserved"]) & set(cover["lots"])
    for k, t in cover["lots"].items():
        g = sh.geometry.shape(t["geometry"])
        assert k == sha(sh.to_wkb(sh.normalize(sh.transform(g, lambda p: np.round(p, 6))), byte_order=1))
        assert t["gap"] <= 5
    assert sum(t["member"] for t in cover["lots"].values()) == 278
    assert sum(t["member"] and not t["stop"] for t in cover["lots"].values()) == 274
    for x, q in zip(seeds(), d["rows"]):
        k = q["id"]
        land = q["land"]
        road = q["road"]
        vote = q.get("vote")
        assert (
            len(x["travel"]) == 7
            and q["archive"] == a["towns"][q["code"]]["status"]
            and k in a["towns"][q["code"]]["ids"]
        )
        # Test the partition in the source CRS. Projecting split edges changes
        # their straight-line lengths and therefore the sum of projected areas.
        original = sh.make_valid(sh.geometry.shape(x["window"]))
        parts = [
            sh.geometry.shape(z["geometry"]) for z in [land, *land["layers"].values()] if z["geometry"]
        ]
        merged = sh.union_all(parts)
        assert original.symmetric_difference(merged).area < 1e-13, k
        assert abs(sum(z.area for z in parts) - merged.area) < 1e-13, k
        assert (
            land["projectionResidualM2"]
            == (land["original"] - land["ha"] - sum(t["ha"] for t in land["layers"].values())) * 10000
        )
        assert set(q["keys"]) <= l["pins"].keys()
        assert road in l["roads"][k] and len(q["historic"]) == len(x["lifts"])
        assert road["base"] == (vote["base"] if vote else q["reference"])["point"]
        for r in l["roads"][k]:
            assert set(r["tested"]) <= l["pins"].keys() and r["lower"] >= 0
            if r["exact"]:
                assert r["m"] == r["lower"] and r["kind"] in ("国道", "都道府県道", "市町村道")
            else:
                assert r["lower"] <= r.get("m", float("inf"))
        if vote:
            assert (
                len(vote["drops"]) == 16
                and median(vote["drops"]) == vote["median"]
                and np.percentile(vote["drops"], 25) == vote["p25"]
            )
            assert q["lift"]["line"][0] == vote["base"]["point"]
        limited = q["basis"] == "mapped centre" and q.get("maxLengthBound", 300) < 300
        assert limited == (q["verdict"] == "unresolved (mapped footprint limit)")
        if limited:
            assert q["actual"] == q["maxLengthBound"] and q["margin"] == 300 - q["actual"]
        elif q["verdict"] == "fail":
            assert q["margin"] == abs(q["actual"] - q["limit"]) > 0 and q["relative"] > 0
        elif q["verdict"] == "no remaining footprint":
            assert land["ha"] == 0 and not land["geometry"]
        elif q["verdict"] == "unresolved (void)":
            assert q["pixels"] > q["valid"] or any(
                t["metrics"]["status"].startswith("unresolved") for t in l["trials"][k]
            )
        else:
            assert q["cover"]["status"] == "fail" and q["archive"] == "now usable"
            assert road["exact"] and road["m"] == 439.0838892584623
            assert (
                vote["median"] == 166.8848729421398
                and vote["p25"] == 166.86163867312857
                and vote["votes"] == 16
            )
            assert vote["base"]["cm"] == 212 and vote["base"]["live"] == "pass"
            eligible = {
                e["metrics"]["index"] for e in l["trials"][k] if e["metrics"]["status"] == "road pending"
            }
            assert len(eligible) == 595 and eligible == {e["index"] for e in cover["gaps"]} == {
                r["index"] for r in l["roads"][k]
            }
            assert min(t["outsideAllM"] for t in cover["gaps"]) == 436.62746193329804
            for i in eligible:
                t = l["trials"][k][i]["metrics"]
                assert not any(t["tracks"]) and not any(
                    t[f] for f in ["baseVoid", "lineVoid", "corridorVoid"]
                )
                assert (
                    t["votes"] >= 12
                    and t["median"] >= 150
                    and t["p25"] >= 135
                    and t["base"]["live"] == "pass"
                )
    print("193 windows, 595 qualifying alignments, zero covers, no Run 153 overlap")


if __name__ == "__main__":
    check()
