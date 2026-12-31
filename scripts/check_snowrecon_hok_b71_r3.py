"""CI replay of gap classifications, exclusion, cover and road accounting."""

from collections import Counter
from pathlib import Path
import snowrecon_hok_b71_r3 as r
from snowrecon_stale import changes
from check_snowrecon_privacy import check_hok_b71, check_hok_b71_r2, check_hok_b71_r3


def check():
    for privacy in (check_hok_b71, check_hok_b71_r2, check_hok_b71_r3):
        privacy()
    for f in (r.OUT3, r.LEDGER3):
        assert changes(f) == []
    d, l, base, c = map(r.read, (r.OUT3, r.LEDGER3, r.prev.LEDGER, r.CENSUS))
    frozen = r.read(r.frozen_scope.FILE)
    for path, sha in frozen["prior"].items():
        assert r.m.digest(path) == sha
    holds = set(frozen["contacts"]) | set(frozen["members"]) | set(frozen["strict"])
    assert all(0 <= v <= 5 for v in frozen["contacts"].values())
    assert [len(frozen[k]) for k in ("members", "contacts", "strict")] == [65, 98, 1743]
    ids = r.eligible(c)
    kept = set(ids) - r.isolation(c).keys()
    assert len(kept) == 92760 and not kept.intersection(holds)
    for n, sha in frozen["pins"].items():
        path = Path("docs/snowrecon_r" + n + ".json")
        if path.exists():
            assert r.m.digest(path) == sha
    assert l["controls"] == base["zone"]["control"] and l["controls"]["nearest"][0] == 1987.3910462802137
    assert l["replay"] == base["replay"] and len(l["replay"]) == 165
    assert set(l["gaps"]) == {k for k, x in base["measured"].items() if x["stage"] == "void"}
    assert {x["id"] for x in d["cards"]} == set(l["gaps"]) and len(d["cards"]) == 29
    assert (
        Counter(x["status"] for x in d["cards"])
        == d["stages"]
        == {"snow": 7, "unresolved (void on route)": 22}
    )
    for card in d["cards"]:
        key = card["id"]
        row = base["measured"][key]
        assert card["lots"] == [ids[i] for i in row["row"]] and set(card["lots"]) <= kept
        assert card["contacts"] and all(v["gap"] <= 5 for v in card["contacts"].values())
        assert len(card["travel"]) == 7 and card["voidPolygons"]
        x = l["gaps"][key]
        assert x["status"] == card["status"] and x["coverage"] == row["coverage"]
        assert x["uncached"] == 0 and set(x["keys"]) <= base["pins"].keys()
        assert set(map(int, x["witnesses"])) == set(row["triples"])
        if x["coverage"] == 0:
            assert "trial" not in card and x["tracks"] == [None] * 16
            assert all(w["base"][1] and w["track"][1] for w in x["witnesses"].values())
            continue
        t = x["trials"][x["selected"]]
        assert t == card["trial"] and t["tracks"] == [0] * 16 and t["votes"] == 16
        assert t["baseVoid"] == t["lineVoid"] == t["corridorVoid"] == 0
        assert r.old.check_return(t["median"], t["p25"], t["votes"]) == "pass"
        assert t["base"]["mesh"]["G02-12"] == 91 < t["base"]["required"] == 159.409882813857
        assert t["status"] == "snow" and t["base"]["live"] == "fail"
    seq = r.order(base)
    assert seq == l["order"] and len(seq) == 10923 and set(seq) == set(map(int, l["profiles"]))
    assert Counter(x["status"] for x in l["profiles"].values()) == d["counts"]
    for j in seq:
        assert base["covers"][j]["reason"] == "no clearable cover"
        x = l["profiles"][str(j)]
        assert x["status"] == (
            "uncached at budget"
            if "missingKeys" in x
            else "void samples" if x["missing"] else "no clearable cover"
        )
    assert d["newDEM"] <= 3000 and d["newRoad"] == len(l["newRoadKeys"]) <= 300
    assert set(l["newRoadKeys"]) <= l["pins"].keys() and all(len(v) == 64 for v in l["pins"].values())
    assert set(l["deferred"]) == {k for k, x in base["zone"]["cells"].items() if x["m"] > 1300}
    assert d["reopened"] == sum(v is not None and v <= 1300 for v in l["deferred"].values()) == 0
    blocks = d["blockers"]
    assert blocks["top"] == sorted(seq, key=lambda j: -base["triples"][j]["bound"])[:50]
    for j in blocks["top"]:
        b = blocks["rows"][str(j)]
        assert b["uncoveredHa"] == base["covers"][j]["uncovered_m2"] / 1e4 > 0
        assert b["hoan"]["ha"] > 0 and b["kokuyu"]["ha"] > 0 and b["overFiveHa"] == 0
    assert [int(x["id"]) for x in d["frontier"]] == r.top(base)
    for x in d["frontier"]:
        road = x["road"]
        assert x["bound"] == base["triples"][int(x["id"])]["bound"]
        assert road["key"] in l["pins"] and road["kind"] in ("国道", "都道府県道", "市町村道")
        assert road["exact"] == (not road["missing"]) and 1000 < road["lower"] <= road["m"]
        assert len(x["travel"]) == 7 and x["label"] == r.old.label(x["base"])
    print("B71 continuation, zero shared lots", d["stages"], d["counts"])


if __name__ == "__main__":
    check()
