"""Reconcile every open case and independently replay greedy selection offline."""

from collections import Counter, defaultdict
from pathlib import Path
from hashlib import sha256
import json, re

P = "docs/snowrecon_b71_r14"


def load(name):
    return json.loads(Path(name + ".json").read_bytes())


def greedy(d):
    missing = {k for k, t in d["before"].items() if t[0] == "never requested"}
    groups = {h: set(x["keys"]) & missing for h, x in d["rows"].items()}
    assert all(groups.values())
    former = {h: g.copy() for h, g in groups.items() if d["rows"][h]["belt"] == "former"}
    assert len(former) == 65 and all(d["rows"][h]["k"] == "05207" for h in former)
    seed = d["meta"]["seedBases"]["05207"]
    assert seed["cm"] == 199 > seed["required"] and seed["code"] == "58403443"
    assert d["corrected"][61:] == d["log"][:1437]
    for row in d["corrected"][:61]:
        demand = Counter(k for g in former.values() for k in g)
        last = Counter(next(iter(g)) for g in former.values() if len(g) == 1)
        key = min(demand, key=lambda k: (-last[k], -demand[k], k))
        assert row == dict(key=key, demand=demand[key], completed=last[key], belt="former")
        assert key not in d["responses"]
        for g in former.values():
            g.discard(key)
    assert not any(former.values()) and sum(x["completed"] for x in d["corrected"]) == 2564
    by = defaultdict(set)
    done = set()
    last = Counter()
    for h, r in d["rows"].items():
        if r["belt"] != "Iwate":
            continue
        assert r["k"].startswith("03")
        for key in groups[h]:
            by[key].add(h)
        if len(groups[h]) == 1:
            last[next(iter(groups[h]))] += 1
    for t in d["log"]:
        key = min(by, key=lambda u: (-last[u], -len(by[u]), u))
        hits = by.pop(key)
        assert t == dict(belt="Iwate", key=key, demand=len(hits), completed=last[key])
        for h in hits:
            groups[h].remove(key)
            if not groups[h]:
                done.add(h)
            elif len(groups[h]) == 1:
                last[next(iter(groups[h]))] += 1
    assert done == set(d["results"]) and len(done) == 2539
    demand = Counter(u for group in groups.values() for u in group)
    one = Counter(next(iter(g)) for g in groups.values() if len(g) == 1)
    assert [
        [u, n, one[u]] for u, n in sorted(demand.items(), key=lambda item: (-item[1], item[0]))
    ] == d["remainingKeys"]


def check():
    stamp = sha256()
    for suffix in [".html", ".json"]:
        raw = Path(P + suffix).read_bytes()
        assert not re.search(
            r"所有者|氏名|登記名義|住所|代表者|owner|mailing_address|proprietor|KEYCODE|/Users/|/tmp/|¥|Edmund",
            raw.decode(),
            re.I,
        )
        stamp.update(raw)
    assert stamp.hexdigest() == "7c1104f4189bde667f24d42af5e41942f173641c58ec6d451f457852dc89290b"
    d = load(P)
    p = load(P[:-1] + "3")
    for f, t in d["pins"].items():
        assert sha256(Path(f).read_bytes()).hexdigest() == t
    assert d["snow"] == p["snow"] and d["minimumFreeBytes"] >= 6 * 2**30
    assert d["field102"] == "64c045a9873a3a2849670dba585c3f51fb3cbef56b9decbcd1379d4a921d623d"
    assert d["run161"]["intersection"] == 0 and d["run161"]["pins"] == p["scope"]["pins"]
    old = {t["shape"]: t for t in p["rows"] if t["verdict"] == "unresolved"}
    assert len(old) == 28829 and len(d["rows"]) == 27910 and len(d["remainingVoids"]) == 919
    assert set(old) == set(d["rows"]) | set(d["remainingVoids"])
    for h, r in d["rows"].items():
        assert r["k"] == old[h]["k"] and not r["k"].startswith("01") and 0 < len(r["group"]) <= 5
        assert r["group"] == old[h]["group"] and old[h]["reason"] == "native budget"
        assert r["before"] == "never requested"
        labels = {d["responses"].get(u, d["before"][u])[0] for u in r["keys"]}
        assert r["after"] == (
            "never requested"
            if "never requested" in labels
            else "complete" if labels == {"complete"} else "empty or partial"
        )
    assert len(d["responses"]) == len(d["log"]) + 2 == 1500
    assert set(d["responses"]) == {x["key"] for x in d["log"]} | set(d["redo"])
    assert sorted(d["redo"]) == sorted(p["sites"][0]["hazard"]["missingKeys"])
    assert all(d["responses"][u][0] == "empty" for u in d["redo"])
    assert len(d["roads"]) <= 100 and set(d["roads"]) <= d["roadPins"].keys()
    greedy(d)
    assert Counter(t["verdict"] for t in d["results"].values()) == {
        "fail": 946,
        "unresolved (no DEM1A)": 1593,
    }
    for x in d["results"].values():
        if x["verdict"] == "fail":
            assert x["margin"] == abs(x["actual"] - x["limit"]) > 0
        if x["reason"] == "gain" and x["margin"] <= 5:
            assert x["review"]["otherMisses"]
        if "whole" in x:
            assert x["whole"]["verdict"] == x["verdict"]
    assert {h for h, t in d["results"].items() if "whole" in t} == p["correction"][
        "superseded"
    ].keys() & d["results"].keys()
    assert sum("whole" in x for x in d["results"].values()) == 81
    assert d["top"] == [
        h for _, h in sorted((x["relative"], h) for h, x in d["results"].items() if "relative" in x)[:20]
    ]
    for i, h in enumerate(d["top"]):
        x = d["results"][h]
        assert len(x["travel"]) == 7 and "lower" in x["road"] and "snow" in x
        if i < 10:
            assert x["replay"]
    assert Counter(t["gate"] for t in d["vertical"].values()) == {
        "median": 1,
        "gain": 250,
        "native relief ceiling": 1074,
    }
    for t in d["vertical"].values():
        assert not t["k"].startswith("01") and 0 < len(t["group"]) <= 5
        assert (
            t["margin"]
            == dict(median=150, gain=80, **{"native relief ceiling": 145})[t["gate"]] - t["actual"]
        )
        assert 0 < t["margin"] <= 5
        if t["gate"] == "gain":
            assert t["checks"]["otherMisses"] and t["status"] == "not eligible"
        if t["gate"] == "native relief ceiling":
            assert t["returnShortfallAtLeast"] > 5 and t["status"] == "not eligible"
        if t["gate"] == "median":
            assert t["margin"] == 0.4635334423620634 and t["status"] == "already applied"
    c = d["controls"]
    assert c["uonuma"] == p["controls"]["uonuma"] and c["legacy"] == p["controls"]["legacy"]
    assert c["cuts"]["protection"]["width"] == 2.837257811503391
    assert c["north"][p["sites"][0]["id"]] == [243.46110005610427, 411.703177909207]
    assert c["closest"]["otherMisses"]["cross"] == 3.961632424146986
    assert d["vertical"][p["frontier"][0]]["margin"] == 0.08199247826877354
    urls = {t["url"] for t in d["public"]}
    assert len(urls) == len(d["public"]) <= 40
    previous = {x[1] for x in load("docs/snowrecon_b71_r10_free")["sources"]}
    previous.update(t["url"] for t in p["public"] + load(P[:-1] + "2")["evidence"]["log"])
    assert urls.isdisjoint(previous)
    assert all("error" in t or "sha256" in t for t in d["public"])
    assert len(d["sites"]) == 5
    for x in d["sites"]:
        assert (
            x["segments"]
            and len(x["group"]) <= 5
            and len(x["travel"]) == 7
            and x["status"].startswith("survey pass")
        )
        assert all(t["access"] == t["winter"] == "unresolved" for t in x["segments"])
        assert all(t["sources"] for t in x["checks"])
    for lots in list(d["land"].values()) + [x["overlaps"] for x in d["sites"]]:
        for lot in lots.values():
            for b in lot["cuts"].values():
                assert b["accepted"] == (b["width_m"] <= 5 and b["depth_m"] <= 5)
            assert lot["whole"] == all(b["accepted"] for b in lot["cuts"].values())
    print("28,829 reconciled · 946 fail · 27,883 unresolved · zero Run 161 intersection")


if __name__ == "__main__":
    check()
