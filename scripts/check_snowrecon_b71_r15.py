"""Offline checks for the Honshu gate audit and its mobile summary."""

from pathlib import Path
from hashlib import sha256
from collections import Counter, defaultdict
import re, gzip, json
from snowrecon_b71_r15_page import P, render


def prior(suffix):
    return json.loads(Path("docs/snowrecon_b71_r" + suffix + ".json").read_bytes())


def check():
    stamp = sha256()
    for p in [P.with_suffix(".html"), P]:
        data = p.read_bytes()
        assert not re.search(
            r"所有者|氏名|登記名義|住所|代表者|owner|mailing_address|proprietor|KEYCODE|/Users/|/tmp/|¥|Edmund",
            data.decode(),
            re.I,
        )
        stamp.update(data)
    assert stamp.hexdigest() == "cf4322b77c9460aefc5cf6e5b49b7554674133d77cd1ec178f2559638b244586"
    d = json.loads(data)
    assert render(d) == P.with_suffix(".html").read_text()
    f = prior("14")
    b = prior("12")
    c = prior("13")
    assert d["pins"] == b["correction"]["pins"]
    assert d["snow"] == f["snow"] and d["controls"] == f["controls"]
    assert d["land"] == f["field102"]
    assert d["scope"]["intersection"] == 0
    excluded = set(d["scope"]["hashes"])
    assert len(excluded) == d["scope"]["excluded"] >= 37272
    actual = set()
    before = Counter()
    after = Counter()
    reached = Counter()
    log = d["log"]
    chosen = {x["key"]: i for i, x in enumerate(log)}
    assert len(chosen) == len(log) <= 1500 and len(d["roadKeys"]) <= 100
    assert list(chosen) == list(d["responses"])
    assert [{k: x[k] for k in y} for x, y in zip(log, f["corrected"][:61])] == f["corrected"][:61]
    assert len(d["yuzawa"]["rows"]) == 65
    assert len(set(d["roadKeys"])) == len(d["roadKeys"])
    assert sha256(Path("scripts/snowrecon_field102.py").read_bytes()).hexdigest() == d["land"]
    assert all(x["accepted"] for t in d["yuzawa"]["land"].values() for x in t["cuts"].values())
    assert all(x["whole"] for x in d["yuzawa"]["land"].values())
    assert d["remaining"] == sorted(d["remaining"], key=lambda x: (-x[2], -x[1], x[0]))
    assert not set(chosen).intersection(x[0] for x in d["remaining"])
    assert sum(x["completed"] for x in log[:61]) == 65
    assert len(d["incompleteRoads"]) == sum(
        r["verdict"] == "unresolved (road)" for r in d["roads"].values()
    )
    for h, x in d["incompleteRoads"].items():
        assert (
            len(x["travel"]) == 7
            and x["replay"]
            and x["lower"] == min(r["lower"] for r in d["roads"][h]["roads"])
        )
        if x["status"].startswith("road review"):
            assert x["lower"] > 1000 and not d["roads"][h]["shortfall"]
    assert all(x["replay"] for x in d["survey"].values())
    assert all(q["k"] == "05207" and 1 <= len(q["group"]) <= 5 for q in d["yuzawa"]["rows"].values())
    count = Counter()
    finishes = Counter()
    for k, pin in d["pins"].items():
        assert not k.startswith("01")
        blob = Path("docs/snowrecon_b71_r12_" + k + ".json.gz").read_bytes()
        assert sha256(blob).hexdigest() == pin
        g = json.loads(gzip.decompress(blob))
        actual.update(g["members"].values())
        a = d["towns"][k]
        n = len(g["stops"])
        assert n == a["stops"] and len(a["final"]) == a["count"] == len(a["prior"]) == n + len(
            g["cases"]
        )
        assert all(1 <= len(x[0]) <= 5 for x in g["stops"])
        assert all(1 <= len(x["group"]) <= 5 for x in g["cases"])
        initial = Counter(
            dict(zip(["complete", "offline", "needs keys"], [a["prior"].count(t) for t in "COK"]))
        )
        assert +initial == Counter(a["before"])
        votes = Counter(a["labels"][s][0] for s in a["final"])
        gates = Counter(a["labels"][s][1] for s in a["final"])
        assert votes == Counter(a["after"]) and gates == Counter(a["gate"])
        before.update(initial)
        after.update(votes)
        reached.update(gates)
        part = Counter(x[0] for x in a["bounds"])
        for i, (_, why, v) in enumerate(g["stops"]):
            if why == "unresolved disconnected parts":
                assert part[i] + len(a["pieces"].get(str(i), [])) == v
            elif why == "unresolved chord":
                assert str(i) in a["pieces"]
            else:
                assert a["prior"][i] == "C"
        unknown = set(a["missing"])
        for i, refs in a["pieces"].items():
            keys = {u for _, j in refs for u in a["windows"][a["pool"][j][1]]}
            pos = [chosen[a["keys"][u]] for u in keys if a["keys"][u] in chosen]
            count.update(pos)
            if pos and not keys & unknown:
                finishes[max(pos)] += 1
            r = a["pool"][refs[a["choice"].get(i, 0)][1]][3]
            if a["prior"][int(i)] != "C":
                assert (r["verdict"] if r else "unresolved (native coverage)") == a["labels"][
                    a["final"][int(i)]
                ][0]
        for h, indices, offline, x in a["pool"]:
            if not x:
                assert unknown.intersection(a["windows"][indices])
                continue
            if x["verdict"] == "fail" and "margin" in x:
                assert abs(abs(x["actual"] - x["limit"]) - x["margin"]) < 1e-7
                if x["reason"] == "gain" and x["margin"] <= 5:
                    assert x["review"]["otherMisses"]

    assert not actual & excluded and len(actual) == 131857
    for name, counts in [("before", before), ("after", after), ("gate", reached)]:
        assert sum(counts.values()) == 655757 and counts == Counter(d["totals"][name])
    for i, x in enumerate(log):
        assert x["censusDemand"] == count[i] and x["censusCompleted"] == finishes[i], (
            i,
            x,
            count[i],
            finishes[i],
        )
    assert sum(finishes.values()) == 16310
    assert Counter(x[0] for x in d["responses"].values()) == {
        "complete": 728,
        "empty": 525,
        "partial": 247,
    }
    assert after["survey pass"] == 3 and after["road review"] == 13
    reviews = [x for x in d["survey"].values() if x["verdict"] == "road review"]
    assert len(reviews) == 9 and len({x["minimal"] for x in reviews}) == 2
    assert len(d["incompleteRoads"]) == 13
    assert all(x["lower"] > 1000 for x in d["incompleteRoads"].values())
    assert all(
        x["minimal"] == d["trio"]["id"] for x in d["survey"].values() if x["verdict"] == "survey pass"
    )
    assert len(d["frontier"]) == 20
    for i, x in enumerate(d["frontier"]):
        assert x["margin"] > 0 and len(x["travel"]) == 7 and (i >= 10 or x["replay"])
    for h, r in d["roads"].items():
        if r["verdict"] in ("survey pass", "road review"):
            x = d["survey"][h]
            assert len(x["travel"]) == 7 and x["replay"]
            assert 1 <= len(x["retained"]) <= 5 and x["minimal"] in d["survey"]
            assert r["shortfall"] <= 5 and (not r["shortfall"] or r["distance"] <= 1000)
            assert (r["distance"] <= 1000) == (x["verdict"] == "survey pass")
            if h == x["minimal"]:
                assert x["hazard"]["stats"] and x["mapped"] and x["registry"]["cost"] == "not requested"
                for q in x["perimeter"].values():
                    for clip in q["clips"].values():
                        assert clip["accepted"] == (max(clip["width_m"], clip["depth_m"]) <= 5)
    a = d["five"]
    assert (
        a["median"] == 193.4740179638953
        and a["road"] == 741.1037581603414
        and round(a["lift"]["gain_m"], 2) == 146.98
    )
    assert a["boundary"]["protection"] == dict(width=2.837257811503391, m2=167.4247231352381)
    assert d["trio"]["median"] == 167.80808415296764 and d["trio"]["road"] == 739.0042026762428
    assert all(
        len(site["travel"]) == 7
        and all(r["winter"] == r["access"] == "unresolved" for r in site["segments"])
        for site in [a, d["trio"]]
    )
    old = {x[1] for x in prior("10_free")["sources"]} | {
        x["url"] for x in b["evidence"]["log"] + c["public"] + f["public"]
    }
    urls = {x["url"] for x in d["public"]}
    assert len(urls) == len(d["public"]) <= 40 and not urls & old
    assert all(r["sources"] for r in d["notes"])
    print("655,757 reconciled", before, after)


if __name__ == "__main__":
    check()
