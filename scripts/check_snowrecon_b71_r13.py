"""Offline reconciliation against both lane 12 ledgers, including pending gain misses."""

from collections import Counter
from hashlib import sha256
from pathlib import Path
import re, json

P = "docs/snowrecon_b71_r13"


def load(name):
    return json.loads(Path(name + ".json").read_bytes())


def audit(d):
    import gzip

    delta = d["correction"]
    assert delta["memberHashes"] == 131857 and delta["overlap"] == 0
    before = load(P[:-1] + "2")["correction"]
    old = {r["shape"]: r for r in d["rows"]}
    assert delta["updates"].keys() == before["pins"].keys()
    counts = Counter()
    touched = set()
    for k, h in before["pins"].items():
        data = Path(P[:-1] + "2_" + k + ".json.gz").read_bytes()
        assert sha256(data).hexdigest() == h
        town = json.loads(gzip.decompress(data))
        touched.update(town["superseded"].keys() & old.keys())
        extra = delta["updates"][k]
        assert set(extra) <= {q["shape"] for q in town["cases"] if q.get("missing")}
        for q in town["cases"]:
            if q["shape"] in extra:
                assert all(d["pins"][u] for u in q["keys"])
            counts[extra.get(q["shape"], q)["verdict"]] += 1
    assert counts == delta["outcomes"]
    assert touched == delta["superseded"].keys() and len(touched) == 136
    assert Counter(r["verdict"] for r in delta["superseded"].values()) == {
        "unresolved (native coverage)": 98,
        "unresolved (void)": 11,
        "fail": 27,
    }
    assert all(
        (old[h]["verdict"] == "fail") == (r["verdict"] == "fail") for h, r in delta["superseded"].items()
    )
    for site in d["sites"]:
        for c in site["boundary"].values():
            assert c["accepted"] and max(c["depth_m"], c["width_m"]) <= 5
        for lot in site["land"]["lots"].values():
            assert 0 <= lot["retained_m2"] <= lot["original_m2"] + 1e-5
            if lot["member"]:
                assert lot["retained_m2"] == lot["original_m2"]


def check():
    stamp = sha256()
    for ext in (".html", ".json"):
        raw = Path(P + ext).read_bytes()
        assert not re.search(
            r"所有者|氏名|登記名義|住所|代表者|owner|mailing_address|proprietor|KEYCODE|/Users/|/tmp/|¥|Edmund",
            raw.decode(),
            re.I,
        )
        stamp.update(raw)
    assert stamp.hexdigest() == "c474d158f39e15bde552e9a30d47cfec3d2b936b2b726b39ef6567b0cee55a2f"
    d = load(P)
    audit(d)
    for p, h in d["sources"].items():
        assert sha256(Path(p).read_bytes()).hexdigest() == h
    assert d["minimumFreeBytes"] >= 6 * 2**30 and len(d["public"]) <= 60
    assert all("sha256" in t or "error" in t for t in d["public"])
    for z, b in [("17", 1200), ("16", 100)]:
        keys = d["attempted"][z]
        assert len(keys) == len(set(keys)) <= b and all(
            k.startswith(z + "/") and k in d["pins"] for k in keys
        )
    assert d["scope"]["intersection"] == 0 and d["scope"]["members"] > 0
    assert not any(k.startswith("01") for k in d["towns"])
    ctrl = d["controls"]
    assert ctrl["uonuma"] == [
        [167.80808415296764, 739.0042026762428],
        [193.4740179638953, 741.1037581603414],
    ]
    assert ctrl["cuts"]["protection"]["width"] == 2.837257811503391
    assert ctrl["legacy"]["tsukioka"] == load("docs/snowrecon_r153")["tsukioka"]
    assert sorted(ctrl["legacy"][k] for k in ctrl["legacy"] if k.startswith("B71-R6")) == [
        280.32945373339004,
        457.70834165679526,
    ]
    base = load(P[:-1] + "2_ledger")["results"]
    cards = d["sites"]
    assert len(cards) == 12 and cards[-1]["discretion"] == 0.4635334423620634
    assert {x["id"] for x in cards[:-1]} == {
        h
        for h, t in base.items()
        if t["k"] == "06322" and t.get("minimal") == h and t["verdict"] == "pass"
    }
    assert sorted(t["road"]["m"] for t in cards)[:3] == [
        257.4813302976696,
        264.18181307969456,
        266.51626713029765,
    ]
    assert cards[:-1] == sorted(
        cards[:-1],
        key=lambda c: (c["unresolved"], -c["vote"]["median"], c["road"]["m"], len(c["group"]), c["id"]),
    )
    for x in cards:
        b = base[x["id"]]
        assert x["group"] == b["group"] and len(x["group"]) <= 3 and x["lift"] == b["lift"]
        assert (
            x["road"]["m"] == b["road"] and x["road"]["exact"] and x["vote"]["base"]["cm"] == b["snow"]
        )
        assert all(x["vote"][i] == b[i] for i in ("median", "p25", "votes"))
        assert not x["mapped"]["inside"] and not x["mapped"]["buildings"][0]
        assert x["verdict"] == "survey pass, rule-10 registry check pending"
        assert (
            set(x["travel"])
            == set(x["routes"])
            == {"strip", "airline", "public", "major", "centre", "50k", "100k"}
        )
        assert x["images"] and x["gate"]["segments"]
        assert len(x["checks"]) == 15 and all(
            t["sources"] and t["status"] in ("resolved", "unresolved") for t in x["checks"]
        )
        assert x["unresolved"] == sum(t["status"] == "unresolved" for t in x["checks"])
        assert set(x["hazard"]["segments"]) == {"lift", "base", "descent", "cat", "access"}
        assert all(t["open"] is not None for t in x["hazard"]["segments"].values())
        assert set(b["perimeter"]) <= x["land"]["lots"].keys()
        for t in x["land"]["lots"].values():
            for key, cut in t["cuts"].items():
                assert cut["area_m2"] > 0 and cut["accepted"] == (
                    max(cut["depth_m"], cut["width_m"]) <= 5
                )
                if cut["accepted"]:
                    assert t["eligibility"] != key
    expected = {
        h: (r["k"], r["group"], "gain")
        for h, r in base.items()
        if r["verdict"] == "discretion candidate, pending"
    }
    for k, t in load(P[:-1] + "2_growth")["towns"].items():
        for q in t["cases"]:
            if (
                q["reason"] in ("native budget", "unproved chord")
                or q.get("verdict") == "unresolved (void)"
            ):
                expected[q["shape"]] = (k, q["group"], q.get("verdict", q["reason"]))
    rows = {x["shape"]: x for x in d["rows"]}
    assert len(rows) == len(d["rows"]) == 30547
    assert {h: (r["k"], r["group"], r["source"]) for h, r in rows.items()} == expected
    counts = {k: Counter() for k in d["towns"]}
    for h, x in rows.items():
        assert 1 <= len(x["group"]) <= 5 and x["verdict"] in ("fail", "unresolved")
        counts[x["k"]][x["verdict"] + " · " + x["reason"]] += 1
        if x["source"] == "unproved chord":
            assert "chord" in x
        if x["source"] == "gain":
            assert x["margin"] == base[h]["margin"] and x["native"]
        if x["verdict"] == "fail":
            assert x["margin"] == abs(x["actual"] - x["limit"]) > 0
            if x["reason"] == "gain" and x["margin"] <= 5:
                assert x["gainReview"]["otherMisses"]
    assert counts == {k: t["outcomes"] for k, t in d["towns"].items()}
    assert d["frontier"] == [
        h for _, h in sorted((x["relative"], h) for h, x in rows.items() if "relative" in x)[:20]
    ]
    for i, h in enumerate(d["frontier"]):
        r = rows[h]
        assert len(r["travel"]) == 7 and "lower" in r["road"] and "snow" in r
        if i < 10:
            assert r["replay"]
    print(len(rows), Counter(t["verdict"] for t in rows.values()), "Run 161 intersection 0")


if __name__ == "__main__":
    check()
