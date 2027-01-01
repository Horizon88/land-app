"""Offline controls, closed-window reconstruction, non-overlap, and public product stamp."""

from snowrecon_b71_r16_page import P, render
from collections import Counter, defaultdict
from hashlib import sha256
from pathlib import Path
import gzip, json, re


def check():
    stamp = sha256()
    for path in (P.with_suffix(".html"), P):
        data = path.read_bytes()
        assert not re.search(
            r"所有者|氏名|登記名義|住所|代表者|owner|mailing_address|proprietor|KEYCODE|/Users/|/tmp/|¥|Edmund",
            data.decode(),
            re.I,
        )
        stamp.update(data)
    assert stamp.hexdigest() == "5b3a4db744bef02f5c5e182a8d927b08f7365bf83991c529db358f5595129dec"
    d = json.loads(data)
    assert render(d) == P.with_suffix(".html").read_text()
    raw = Path("docs/snowrecon_b71_r15.json").read_bytes()
    assert sha256(raw).hexdigest() == d["parent"]
    a = json.loads(raw)
    assert all(d[k] == a[k] for k in ["controls", "snow", "land", "five"])
    assert len(d["survey"]) == 3 and all(
        x == a["survey"][h] and x["k"] == "15225" for h, x in d["survey"].items()
    )
    assert d["five"]["lift"]["gain_m"] == 146.97567428745015
    assert d["controls"]["uonuma"][1] == [193.4740179638953, 741.1037581603414]
    assert [243.46110005610427, 411.703177909207] in d["controls"]["north"].values()
    assert 150 - 149.53646655763794 == 0.4635334423620634
    assert len({x["url"] for x in d["public"]}) == len(d["public"]) <= 20
    z = d["zone"]
    assert len(z["roots"]) == 13 and len(z["controls"]) == 9
    assert {1389.9351109571348, 1408.190665126377} <= {x[1] for x in z["controls"].values()}
    assert all(
        [a["survey"][h]["replay"], a["survey"][h]["distance"]] == r for h, r in z["controls"].items()
    )
    assert len(z["groups"]) == len(z["components"]) == len(z["results"]) == 961
    assert set(z["roadKeys"]) <= set(d["roadPins"])
    assert len(z["land"]) == 42 and all(r["ordinal"] is not None for r in z["land"].values())
    for (group, parents), parts, (h, why, margin) in zip(z["groups"], z["components"], z["results"]):
        assert parents and len(group) == len(set(group)) <= 5 and h in parts and margin > 0
        for key in parts:
            t = z["info"][key]
            if t.get("valid"):
                f = t["fit"]
                assert f["proof"]["m"] <= 1000 and f["reason"] in ("pitch", "cross", "clearance")
                assert f["margin"] == abs(f["actual"] - f["limit"]) > 0
            elif t["count"]:
                assert min(t["distance"], t["unseen"]) > 1000
        assert (why == "road") == all(not z["info"][key].get("valid") for key in parts)
    assert Counter(r[1] for r in z["results"]) == z["counts"]
    assert len(d["roadLog"]) == len(set(d["roadLog"])) <= 200 and set(d["roadLog"]) <= set(d["roadPins"])
    assert set(d["rings"]["rows"]) == set(a["incompleteRoads"])
    for h, r in d["rings"]["rows"].items():
        assert r["lower"] >= r["before"] > 1000 and r["lower"] == min(t["lower"] for t in r["roads"])
        if r["distance"] is not None:
            assert (
                r["verdict"] == "road review"
                and r["distance"] == r["lower"]
                and r["penalty"] == r["distance"] - 1000
            )
            assert any(t["exact"] and t["m"] == r["distance"] for t in r["roads"])
        else:
            assert r["verdict"] == "unresolved (road)" and r["penalty"] is None
    assert set(d["towns"]) == set(a["towns"])
    hashes = set(z["land"])
    counts = Counter()
    plan = d["plan"]
    users = defaultdict(set)
    needed = {}
    labels = set()
    for k, x in d["towns"].items():
        assert not k.startswith("01")
        raw = Path("docs/snowrecon_b71_r12_" + k + ".json.gz").read_bytes()
        assert sha256(raw).hexdigest() == a["pins"][k]
        hashes.update(json.loads(gzip.decompress(raw))["members"].values())
        g = a["towns"][k]
        expected = {
            i for i, c in enumerate(g["final"]) if g["labels"][c][0] == "unresolved (native coverage)"
        }
        assert {i for rows in x["outcomes"].values() for i in rows} == expected
        assert sum(map(len, x["outcomes"].values())) == len(expected)
        assert {s: len(rows) for s, rows in x["outcomes"].items()} == x["counts"]
        counts.update(x["counts"])
        for state, rows in x["outcomes"].items():
            for i in rows:
                name = k + "/" + str(i)
                keys = set()
                results = []
                for _, j in g["pieces"][str(i)]:
                    h, win = g["pool"][j][:2]
                    b, label, r = x["pool"][str(j)]
                    results.append(label)
                    assert (b[-1] is None and not b[6]) or b[-1] == b[-2] - b[-3]
                    if b[1] < 300:
                        assert label == "span"
                    elif b[-1] is None:
                        assert label == "coarse gap"
                    elif b[-1] < 140:
                        assert label == "relief"
                    else:
                        assert b[0] and name in plan["belts"]
                        window = {g["keys"][u] for u in g["windows"][win]}
                        keys.update(window)
                        assert (label == "pending keys") == any(u not in d["receipts"] for u in window)
                        if label == "fail":
                            assert r["margin"] > 0
                        if label == "unresolved (road)":
                            labels.add(h)
                            assert d["pending"][h]["replay"] == r["replay"]
                assert state in results and (state != "fail" or set(results) == {"fail"})
                if keys:
                    needed[name] = {u for u in keys if plan["cache"][u] in ("missing", "error")}
                    for u in needed[name]:
                        users[u].add(name)
    assert counts == d["counts"] and sum(counts.values()) == 246595
    assert labels == set(d["pending"]) and len(labels) == 156
    single = next(x for x in d["pending"].values() if len(x["group"]) == 1)
    assert (
        single["group"] == [45832] and single["median"] == 186.21161417736135 and single["votes"] == 16
    )
    assert sum(45832 in x["group"] for x in d["pending"].values()) == 154
    assert all(
        len(x["travel"]) == 7 and all(not r["exact"] for r in x["roads"]) for x in d["pending"].values()
    )
    assert (
        sum(
            1
            for x in d["towns"].values()
            for b, l, r in x["pool"].values()
            if b[0] and 140 <= b[-1] < 145
        )
        == 1175
    )
    assert sum(1 for x in d["towns"].values() for b, l, r in x["pool"].values() if r) == 13245
    assert len(plan["belts"]) == 42168 and len(plan["ranked"]) == 4401
    assert Counter(d["receipts"][t["key"]][0] for t in plan["log"]) == {
        "complete": 981,
        "partial": 244,
        "empty": 275,
    }
    assert len(plan["log"]) <= 1500 and set(needed) == set(plan["belts"])
    for t in plan["log"]:
        u = t["key"]
        assert plan["cache"][u] == "missing" and u in d["receipts"]
        hits = users.pop(u)
        assert len(hits) == t["demand"]
        for name in hits:
            needed[name].remove(u)
        assert sum(not needed[name] for name in hits) == t["completed"]
    assert plan["ranked"] == sorted(
        [[u, sum(len(needed[name]) == 1 for name in hits), len(hits)] for u, hits in users.items()],
        key=lambda x: (-x[1], -x[2], x[0]),
    )
    excluded = set(a["scope"]["hashes"]) | set(d["scope"]["lots165"])
    assert len(d["scope"]["lots165"]) == 93 and not hashes & excluded and d["scope"]["intersection"] == 0
    assert len(hashes) == d["scope"]["honshu"]
    assert len(d["frontier"]) == 20
    for i, x in enumerate(d["frontier"]):
        assert len(x["travel"]) == 7 and x["margin"] > 0 and (i >= 10 or x["replay"])
    print("Honshu 16 OK", counts)


if __name__ == "__main__":
    check()
