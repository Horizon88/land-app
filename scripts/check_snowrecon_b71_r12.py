"""Offline public-product invariants. No private archive or GIS dependencies."""

from collections import Counter
from hashlib import sha256
import gzip, math
import json
from pathlib import Path
import re

P = "docs/snowrecon_b71_r12"


def digest(path):
    return sha256(Path(path).read_bytes()).hexdigest()


def load(path):
    return json.loads(Path(path).read_bytes())


PRIVATE = (
    r"所有者|氏名|登記名義|住所|代表者|owner|mailing_address|proprietor|KEYCODE|/Users/|/tmp/|¥|Edmund"
)


def check_delta(data, forest, reserved):
    correction = data["correction"]
    totals = Counter()
    outcomes = Counter()
    assert correction["pins"].keys() == forest.keys()
    for k, rows in forest.items():
        name = P + "_" + k + ".json.gz"
        assert digest(name) == correction["pins"][k]
        raw = gzip.decompress(Path(name).read_bytes()).decode()
        assert not re.search(PRIVATE, raw, re.I)
        graph = json.loads(raw)
        restored = set()
        changed = set()
        assert reserved.isdisjoint(graph["members"].values())
        for h, t in list(rows.items()) + list(graph["prior"].items()):
            for c in t["clips"].values():
                assert c["area_m2"] > 0
                assert c["accepted"] == (max(c["width_m"], c["depth_m"]) <= 5)
            assert t["trimmed"] == any(not c["accepted"] for c in t["clips"].values())
            assert 0 <= t["retained_m2"] <= t["original_m2"] + 1e-5
            if not t["trimmed"]:
                assert t["retained_m2"] == t["original_m2"]
            i = t["ordinal"]
            if h in rows:
                totals["clips"] += len(t["clips"])
                assert t["admitted"] == (t["retained_m2"] > 0)
                if not t["wasAdmitted"]:
                    totals["returned" if t["admitted"] else "empty"] += 1
                    if t["admitted"]:
                        restored.add(i)
                elif t["trimmed"]:
                    totals["revised"] += 1
            else:
                totals["extra"] += 1
                totals["extraTrim"] += int(t["trimmed"])
            if (not t["wasAdmitted"] or t["trimmed"]) and t["retained_m2"]:
                changed.add(i)
                assert graph["members"][str(i)] == h
        assert changed == set(map(int, graph["edges"]))
        seen = set()

        def record(t, why):
            assert 1 <= len(t) <= 5 and t == sorted(set(t)) and changed.intersection(t)
            assert tuple(t) not in seen and all(str(i) in graph["members"] for i in t)
            seen.add(tuple(t))
            totals["sets"] += 1
            totals["newSets"] += int(bool(restored.intersection(t)))
            outcomes[why] += 1

        for t, reason, value in graph["stops"]:
            record(t, reason)
            if reason in ("box", "span"):
                assert value < 300
            if reason == "area":
                assert value < 6000 + 100 * math.pi
            if reason == "contributor":
                assert value < 150
        for q in graph["cases"]:
            record(q["group"], q["verdict"])
            assert q["verdict"] != "road pending"
            missing = sum(graph["tiles"][key] is None for key in q["keys"])
            assert missing == q.get("missing", 0)
            if q.get("reason") == "gain" and q["margin"] <= 5:
                assert "pending" in q["verdict"]
        assert all((i,) in seen for i in changed)
        assert graph["lost"] == {h: t for h, t in graph["superseded"].items() if tuple(t) not in seen}
        totals["superseded"] += len(graph["superseded"])
        totals["lost"] += len(graph["lost"])
    assert totals == correction["counts"] and outcomes == correction["outcomes"]
    assert totals["returned"] + totals["empty"] == 45584
    assert totals["revised"] > 0 and totals["newSets"] > 0
    assert totals["returned"] == 30078 and totals["revised"] == 45 and totals["extraTrim"] == 27
    assert totals["clips"] == 69984
    assert len(correction["survivors"]) == outcomes["survey pass"] + outcomes["road review"]
    for x in correction["survivors"]:
        if x["k"] == "15225":
            assert len(x["group"]) == 5 and set(
                load("docs/snowrecon_b71_r10.json")["rows"][0]["group"]
            ) < set(x["group"])
        else:
            assert x["k"] == "06322" and len(x["group"]) == 3 and len(x["perimeter"]) == 31
            assert Counter(q.get("verdict", q.get("reason")) for q in x["subsets"]) == {
                "fail": 5,
                "disconnected": 1,
            }
            assert x["median"] == 152.47375057566785 and x["road"] == 624.4473542890081
        assert x["hazard"]["stats"] and x["gate"]["connectors"]

        assert x["exact"] and x["road"] <= 1000 and len(x["travel"]) == 7
        assert len(x["replay"]) == 64 and x["perimeter"] and not x["mapped"]["inside"]
    control = correction["control"]["protection"]
    assert control["accepted"] and control["depth_m"] == 2.8151348372564033
    assert control["width_m"] == 2.8372670453559046


def audit_forest(data, ledger, reserved):
    summary = data["forest"]
    for suffix, pin in summary["pins"].items():
        assert digest(P + "_" + suffix + ".json") == pin
    forest = load(P + "_forest.json")["towns"]
    growth = load(P + "_growth.json")
    assert forest.keys() == growth["towns"].keys() == ledger["towns"].keys()
    count = 0
    outcomes = Counter()
    assert sum(map(len, forest.values())) == summary["checked"] == 56883
    for k, items in forest.items():
        g = growth["towns"][k]
        assert (
            not k.startswith("01")
            and reserved.isdisjoint(items)
            and reserved.isdisjoint(g["members"].values())
        )
        for h, t in items.items():
            assert t["previous"] in t["clips"] and set(t["clips"]) <= {"protection", "national", "A45"}
            if t["wasAdmitted"]:
                count += 1
                i = str(t["ordinal"])
                assert g["members"][i] == h and i in g["new"]
        for row in g["cases"]:
            assert any(str(i) in g["new"] for i in row["group"])
            assert all(str(i) in g["members"] for i in row["group"])
            assert row.get("verdict") != "road pending"
            outcomes[row.get("verdict", row["reason"])] += 1
    check_delta(data, forest, reserved)
    assert outcomes == summary["outcomes"] and sum(outcomes.values()) == 77225
    assert count == summary["admitted"] == 11299
    assert len(growth["swaps"]) == summary["swaps"] == 528
    assert Counter(t["verdict"] for t in growth["swaps"]) == {"pass": 1, "fail": 527}
    assert summary["expansions"] == [t for t in growth["swaps"] if t["verdict"] == "pass"]
    x = summary["expansions"][0]
    assert x["boundary"]["protection"]["width"] == 2.837257811503391
    assert len(x["replay"]) == 64 and not x["mapped"]["inside"]
    assert set(ledger["results"][x["minimal"]]["group"]) < set(x["group"])


def check():
    page = " ".join(Path(P + ".html").read_text().split())
    assert "including lift gain, qualifies for discretion if every other gate clears" in page
    assert "no gain shortfall qualifies" not in page.lower()
    stamp = sha256()
    for ext in (".json", "_ledger.json", ".html", "_forest.json", "_growth.json"):
        raw = Path(P + ext).read_bytes()
        assert not re.search(
            PRIVATE,
            raw.decode(),
            re.I,
        ), ext
        stamp.update(raw)
    assert stamp.hexdigest() == "6ead333d247d17a1309991b3a7acb1765083706b6660e30e5cc336aa1884ce40"
    data = load(P + ".json")
    assert data["ledger"] == digest(P + "_ledger.json")
    ledger = load(P + "_ledger.json")
    for path, pin in data["sources"].items():
        assert digest(path) == pin
    assert data["minimumFreeBytes"] >= 6 * 2**30
    for z, cap in [("16", 100), ("17", 1500)]:
        keys = ledger["attempted"][z]
        assert len(set(keys)) == len(keys) <= cap
        assert all(k.startswith(z + "/") and k in ledger["pins"] for k in keys)
    e = data["evidence"]
    assert len(e["log"]) <= 60 and all(len(t["sha256"]) == 64 or t.get("error") for t in e["log"])
    assert len(e["imagery"]) == 24
    assert all(
        set(t) == {"key", "years", "visible", "status"} and t["visible"] in ("unclear", "unavailable")
        for t in e["imagery"]
    )
    assert all(
        t["status"] in ("resolved", "unresolved") and t["sources"] and t["reason"] for t in e["checks"]
    )
    c = e["controls"]
    assert c["tsukioka"] == load("docs/snowrecon_r153.json")["tsukioka"]
    assert (
        c["B71-R6-571aa8673811"] == 457.70834165679526 and c["B71-R6-3c8ed6f366d6"] == 280.32945373339004
    )
    base = load("docs/snowrecon_b71_r10.json")["rows"][0]
    assert c[base["id"]] == base["vote"]["median"] == 167.80808415296764
    assert base["road"]["m"] == 739.0042026762428 and base["gate"]["metres"] == 2057.352510155123
    assert (
        [t["m"] for t in e["gaps"]]
        == base["gate"]["connectors"]
        == [138.80645868691155, 6.980401429316462]
    )
    assert all(t["winter"] == "unresolved" for t in e["segments"] + e["gaps"])
    assert len(e["segments"]) == len(base["gate"]["segments"])
    assert next(t for t in e["zones"] if t["layer"] == "Urban planning")["m2"] == 47238.234735906204
    assert sum(ledger["carriedVoids"].values()) == 9418
    scope = ledger["run160"]
    assert scope["census"] == "417abc1b07572e9214a95d74f3b3fab74e3ad996428462744619fcd6a0604215"
    assert len(scope["ids"]) == 17546
    members = {h for t in ledger["members"].values() for h in t.values()}
    assert members.isdisjoint(scope["ids"])
    audit_forest(data, ledger, set(scope["ids"]))
    live = Path("docs/snowrecon_r160_census.json")
    if live.exists():
        assert members.isdisjoint(load(live)["ids"])
    rows = ledger["results"]
    assert Counter(t["verdict"] for t in rows.values()) == data["counts"]
    towns = ledger["towns"]
    prior = load("docs/snowrecon_b71_r10_census.json")["towns"]
    assert len(towns) == 26
    for k, t in towns.items():
        assert not k.startswith("01") and ledger["archives"][k] == prior[k]["sha256"]
        assert (
            t["examined"]
            == t["unproved"] + t["coarse"]
            == sum(t["outcomes"].values()) + sum(t["pending"].values())
        )
        assert (
            Counter(
                r["verdict"]
                for r in rows.values()
                if r["k"] == k and (r["also"] or r["source"] in ("room", "unresolved"))
            )
            == t["outcomes"]
        )
    assert data["alternateCounts"] == Counter(
        t["verdict"] for t in rows.values() if t["source"] == "alternate"
    )
    assert sum(data["alternateCounts"].values()) == 14491
    caps = [t for t in rows.values() if t["source"] == "cap"]
    assert len(caps) == 103 and all(
        t["k"] == "02204" and 1000 < t["tested"] <= min(3000, t["available"]) for t in caps
    )
    top = ledger["top"]
    assert top == [
        h for _, h in sorted((r["relative"], h) for h, r in rows.items() if r["verdict"] == "fail")[:20]
    ]
    for h, r in rows.items():
        assert r["k"] in towns and 1 <= len(set(r["group"])) == len(r["group"]) <= 5
        assert all(str(i) in ledger["members"][r["k"]] for i in r["group"])
        if r["verdict"] == "fail":
            assert r["margin"] >= 0 and r["reason"]
        if r["reason"] == "gain" and r["margin"] <= 5:
            assert r["verdict"] == "discretion candidate, pending"
        if h in top:
            assert len(r["travel"]) == 7 and "road" in r and "snow" in r
        if h in top[:10] or r["verdict"] in ("pass", "road review"):
            assert len(r["replay"]) == 64
        if r["verdict"] in ("pass", "road review"):
            assert r["votes"] >= 12 and max(0, 150 - r["median"], 135 - r["p25"]) == r["discretion"] <= 5
            assert r["median"] >= 150 or r["p25"] >= 135
            assert len(r["travel"]) == 7
            assert not r["mapped"]["inside"] and not r["mapped"]["buildings"][0]
            assert all(a["gap"] <= 5 for a in r["perimeter"].values())
            if r["k"] == "06322":
                assert not r["mapped"]["inside"] and all(
                    max(item["width_m"], item["depth_m"]) <= 5 for item in r["boundary"].values()
                )
            assert (r["road"] is not None and r["road"] <= 1000) == (r["verdict"] == "pass")
            assert set(rows[r["minimal"]]["group"]) <= set(r["group"])
    cards = data["sites"] + data["otherSites"]
    assert len(cards) == 6 and len(data["sites"]) <= 2
    assert {base["shape"]} | {s["id"] for s in cards} == {
        r["minimal"] for r in rows.values() if "minimal" in r and r["k"] == "15225"
    }
    assert 1 <= len(data["north"]) <= 3
    for s in data["north"]:
        assert s["name"] == "西川町" and len(s["travel"]) == 7
        assert not s["rule10"]["inside"] and s["hazard"]["cat"]["feasible"]
        assert s["boundary"] == rows[s["id"]]["boundary"]
        assert s["road"]["m"] <= 1000 and len(s["land"]["lots"]) >= len(s["group"])
    for s in cards:
        assert not s["rule10"]["inside"] and not s["rule10"]["buildings"][0]
        assert s["hazard"]["cat"]["feasible"] and not s["hazard"]["cat"]["outside"]
        assert s["road"]["m"] > base["road"]["m"] and s["gate"]["metres"] > base["gate"]["metres"]
        assert s["gate"]["connectors"][0] > base["gate"]["connectors"][0]
        assert len(s["travel"]) == 7 and s["routes"].keys() >= s["travel"].keys()
        assert not any(s["land"]["overlap"].values())
    print(len(rows), data["counts"], "Run 160 overlap 0", len(members), "distinct members")


if __name__ == "__main__":
    check()
