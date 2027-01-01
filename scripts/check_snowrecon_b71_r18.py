"""Offline acceptance. Requires the pinned Run 167 git object or census file."""

from snowrecon_b71_r18_page import P, render
from collections import Counter
from hashlib import sha256
from pathlib import Path
import subprocess, gzip, json, re


def check():
    stamp = sha256()
    for path in (P.with_suffix(".html"), P):
        raw = path.read_bytes()
        assert not re.search(
            r"所有者|氏名|登記名義|住所|代表者|owner|mailing_address|proprietor|KEYCODE|/Users/|/tmp/|¥|Edmund",
            raw.decode(),
            re.I,
        )
        stamp.update(raw)
    assert stamp.hexdigest() == "70a75fb9480cab4c3f1fc114972ee4c6132bb34a42812f2646dc551e5d13385d"
    z = json.loads(raw)
    assert render(z) == P.with_suffix(".html").read_text()
    raw = Path("docs/snowrecon_b71_r17.json").read_bytes()
    assert sha256(raw).hexdigest() == z["parent"]
    p = json.loads(raw)
    parent = json.loads(Path("docs/snowrecon_b71_r15.json").read_bytes())
    native = json.loads(Path("docs/snowrecon_b71_r16.json").read_bytes())
    for key in ("five", "north", "controls"):
        assert z[key] == p[key]
    assert z["controls"]["uonuma"] == [
        [167.80808415296764, 739.0042026762428],
        [193.4740179638953, 741.1037581603414],
    ]
    assert {1389.9351109571348, 1408.190665126377} <= {r[1] for r in z["north"].values()}
    assert z["pitch"] == 0.003233041377612267
    s = z["site"]
    assert Counter(t["verdict"] for t in p["rows"].values()) == {"survey pass": 28, "road review": 126}
    assert all(45832 in t["group"] for t in p["rows"].values())
    assert s["primary"] == p["rows"][p["ranked"][0]] and s["single"] == p["rows"][p["single"]]
    x = s["primary"]
    assert (
        x["distance"],
        x["lift"]["gain_m"],
        x["lift"]["length_m"],
        x["median"],
        x["p25"],
        x["votes"],
        x["discretion"],
    ) == (
        898.8555183403163,
        80.01492673661039,
        353.9901128562774,
        184.21240226193476,
        184.09348303332706,
        16,
        0,
    )
    assert x["snow"]["cm"] == 220 and x["snow"]["required"] == 182.7093405229941
    x = s["single"]
    assert (x["median"], x["p25"], x["distance"]) == (
        186.21161417736135,
        185.80530832330598,
        1050.026420778848,
    )
    assert s["mapped"]["areas"][0][0] == 624.1580166313023 and len(s["parcels"]) == 6
    assert s["land"]["route"]["metres"] == 1973.4800946510065
    assert [t["metres"] for t in s["segments"][-2:]] == [115.85731764297863, 1.0740069226426643]
    assert Counter(t["legal"] for t in s["segments"]) == {"unknown": 5, "public": 2}
    assert all(t["winter"] == "unknown" for t in s["segments"])
    assert len(z["public"]) == len({t["url"] for t in z["public"]}) == 30
    assert all(len(t["sha256"]) == 64 for t in z["public"])
    assert all(
        set(c["sources"]) <= {t["name"] for t in z["public"] + z["priorPublic"]}
        for c in s["checks"].values()
    )
    scope = z["scope"]
    file = Path("docs/snowrecon_r167_census.json")
    raw = (
        file.read_bytes()
        if file.exists()
        else subprocess.check_output(["git", "show", scope["commit"] + ":" + str(file)])
    )
    assert sha256(raw).hexdigest() == scope["sha256"]
    b72 = set(json.loads(raw)["ids"])
    ids = set(s["land"]["lots"])
    for k in parent["towns"]:
        assert not k.startswith("01")
        data = Path(f"docs/snowrecon_b71_r12_{k}.json.gz").read_bytes()
        assert sha256(data).hexdigest() == parent["pins"][k]
        ids.update(json.loads(gzip.decompress(data))["members"].values())
    extra = set().union(*(t["lots"] for t in z["surveys"].values()))
    assert len(ids) == scope["honshu"] == 131859 and len(b72) == 38438 and len(extra) == 92
    assert not b72.intersection(ids | extra) and scope["intersection"] == 0
    assert (
        len(z["roadLog"]) == len(set(z["roadLog"])) == 34 and set(z["roadLog"]) <= z["roadPins"].keys()
    )
    assert z["roadLog"][:2] == ["16/58258/25169", "16/58259/25170"]
    assert all(len(pin) == 64 for pin in z["roadPins"].values())
    original = z["groups"]["original"]
    assert set(z["older"]) == {h for h, x in p["six"].items() if x["distance"] is None}
    assert sorted(original["results"][h]["distance"] for h in z["older"]) == [3915.230805437521] * 2 + [
        4002.4448628007926
    ]
    assert len(original["roots"]) == 35 and len(z["groups"]["more"]["roots"]) == 2
    for f in z["groups"].values():
        for h, a in f["results"].items():
            assert len(a["replay"]) == 64 and not a["k"].startswith("01") and 1 <= len(a["group"]) <= 5
            d = min(t["lower"] for t in a["roads"])
            assert all(set(t["tested"]) <= z["roadPins"].keys() for t in a["roads"])
            assert any(
                t["index"] == a["best"]
                and t["exact"]
                and t["m"] == d
                and t["base"] == a["base"]["point"]
                for t in a["roads"]
            )
            assert a["distance"] == d and a["penalty"] == max(0, d - 1000)
            assert a["verdict"] == ("survey pass" if d <= 1000 else "road review")
            assert (
                a["votes"] >= 12
                and a["base"]["live"] == "pass"
                and a["base"]["cm"] >= a["base"]["required"]
            )
            lift = a["lift"]
            assert (
                lift["length_m"] >= 300
                and lift["gain_m"] >= 80
                and lift["max_deg"] <= 30
                and lift["cross_deg"] <= 8
                and lift["clearance_m"] >= 10
            )
            gap = max(0, 150 - a["median"], 135 - a["p25"])
            assert a["discretion"] == a["gap"] == gap <= 5
            if gap:
                assert (
                    d <= 1000 and gap == 0.8052340839412295 and a["base"]["cm"] > a["base"]["required"]
                )
    priority = [
        "survey pass",
        "road review",
        "unresolved (road)",
        "pending keys",
        "coarse gap",
        "unresolved (void)",
        "unresolved (search cap)",
        "unresolved (gain profile)",
        "relief",
        "span",
        "fail",
    ]
    for name, key, count in [("northRows", "unresolved (road)", 36), ("outcomes", "pending keys", 6416)]:
        rows = z[name]
        assert len(rows) == count and set(rows) == set(p["outcomes"]["pending keys"][key])
        for label, t in rows.items():
            k, i = label.split("/")
            town = parent["towns"][k]
            parts = {}
            for _, j in town["pieces"][i]:
                h = town["pool"][j][0]
                status = native["towns"][k]["pool"][str(j)][1]
                for table in [p["measured"], original["results"], z["measured"]]:
                    if h in table:
                        status = table[h]["verdict"]
                parts[h] = status
            assert t["parts"] == parts and t["verdict"] == min(parts.values(), key=priority.index)
    assert Counter(t["verdict"] for t in z["northRows"].values()) == {
        "survey pass": 17,
        "road review": 19,
    }
    assert Counter(t["verdict"] for t in z["outcomes"].values()) == {
        "pending keys": 3068,
        "fail": 1986,
        "unresolved (void)": 1318,
        "relief": 24,
        "coarse gap": 17,
        "survey pass": 2,
        "span": 1,
    }
    assert z["inheritedVoidHolds"] == 5863 and len(z["measured"]) == 2927
    keys = set(z["nativeLog"])
    assert len(keys) == len(z["nativeLog"]) == 800 and keys == z["receipts"].keys()
    order = [t[0] for t in p["queue"]["ranked"]]
    log = z["queue"]["log"]
    left = z["queue"]["ranked"]
    assert [u for u, _ in log] == [u for u in order if u in keys] and len(log) == 777
    assert {u for u, _, _ in left} == set(order) - keys and len(left) == 2453
    assert left == sorted(left, key=lambda t: (-t[1], -t[2], t[0]))
    done = [i for _, items in log for i in items]
    assert len(done) == len(set(done)) == 3348 and set(done) == {
        i for i, t in z["outcomes"].items() if t["verdict"] != "pending keys"
    }
    assert len(z["frontier"]) == 20 and all(t["replay"] for t in z["frontier"][:10])
    assert z["frontier"][0]["margin"] == 0.006377673328373135
    assert set(z["surveys"]) == {"06322", "15225"}
    for site in [s, *z["surveys"].values()]:
        assert site["verdict"] == "survey pass, rule-10 registry check pending"
        for t in site.get("lots", s["parcels"]).values():
            for clip in t["clips"].values():
                assert clip["accepted"] == (max(clip["width_m"], clip["depth_m"]) <= 5)
            if all(c["accepted"] for c in t["clips"].values()):
                assert not t["trimmed"]
        if site is s:
            assert not any(t["mapped"]["inside"] for t in s["parcels"].values())
            plots = [dict(s["land"], flow=s["flow"])]
        else:
            assert not any(t["inside"] for t in site["accessScreen"].values())
            assert not any(t["mapped"]["inside"] for t in site["variants"].values())
            plots = [site["variants"][h] for h in site["picks"]]
            assert len(plots) == 3
        for t in plots:
            assert set(t["travel"]) == {"strip", "public", "airline", "major", "centre", "50k", "100k"}
            assert all(
                r["place"] and r["km"] >= 0 and (r["mapped"] is not None or r["reason"])
                for r in t["travel"].values()
            )
            assert t["flow"]["cat"]["feasible"] and not t["flow"]["cat"]["outside"]
            assert all(not t["flow"]["segments"][r]["sustained"] for r in ("cat", "descent"))
    print("Honshu 18 offline controls, scope, gates, proofs, queue, dossiers and privacy OK")


if __name__ == "__main__":
    check()
