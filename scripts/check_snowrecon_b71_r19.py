"""Offline controls for the published packet and the differential search ledger."""

import gzip, json, re, subprocess
from collections import Counter
from hashlib import sha256
from pathlib import Path
from snowrecon_b71_r19_page import P, render
from snowrecon_b71_r19_packet import rules, key, prior


def check():
    stamp = sha256()
    for p in [P.with_suffix(".html"), P]:
        b = p.read_bytes()
        assert not re.search(
            r"所有者|氏名|登記名義|住所|代表者|owner|mailing_address|proprietor|KEYCODE|/Users/|/tmp/|¥|Edmund",
            b.decode(),
            re.I,
        )
        stamp.update(b)
    assert stamp.hexdigest() == "d33ae39b70234787bc298e249c20478aa20ca89cce0336768f6a7bc25c858e35"
    z = json.loads(b)
    assert render(z) == P.with_suffix(".html").read_text()
    for i, pin in z["parents"].items():
        assert sha256(Path(f"docs/snowrecon_b71_r{i}.json").read_bytes()).hexdigest() == pin
    old = prior(18)
    prev = prior(17)
    s = z["scope"]
    file = Path("docs/snowrecon_r169.json")
    raw = (
        file.read_bytes()
        if file.exists() and sha256(file.read_bytes()).hexdigest() == s["sha256"]
        else subprocess.check_output(["git", "show", s["commit"] + ":" + str(file)])
    )
    assert sha256(raw).hexdigest() == s["sha256"]
    north = json.loads(raw)
    assert north["census"] == "blocked" and north["matched"] == north["newPins"] == s["newLots169"] == 0
    assert len(north["rows"]) == 10 and all(
        r["file"].startswith("01") and r["status"] == "unavailable" for r in north["rows"]
    )
    assert sorted(r["pin"]["sha256"] for r in north["rows"]) == s["archives"]
    assert not set(s["local"]).intersection(s["archives"])
    baseline = Path("docs/snowrecon_r167_census.json").read_bytes()
    assert (
        sha256(baseline).hexdigest() == north["_inputs"]["docs/snowrecon_r167_census.json"] == s["prior"]
    )
    local = set(old["site"]["land"]["lots"])
    for site in old["surveys"].values():
        local.update(site["lots"])
    a = prior(15)
    for k in a["towns"]:
        assert not k.startswith("01")
        raw = Path(f"docs/snowrecon_b71_r12_{k}.json.gz").read_bytes()
        assert sha256(raw).hexdigest() == a["pins"][k]
        local.update(json.loads(gzip.decompress(raw))["members"].values())
    assert len(local) == s["lots"] and s["intersection"] == 0
    assert not (local | set(s["additional"])).intersection(json.loads(baseline)["ids"])
    keys = z["nativeLog"]
    q = z["queue"]
    order = [u for u, _, _ in old["queue"]["ranked"]]
    assert len(keys) == len(set(keys)) == 1500 and set(keys) == z["receipts"].keys()
    assert keys[:1250] == order[:1250]
    coarse = {u for t in z["bounds"].values() for u in t["keys"]}
    assert set(keys[1250:1285]) <= coarse
    assert keys[1285:] == [u for u in order if u not in set(keys[:1285])][:215]
    assert [u for u, _ in q["log"]] == [u for u in order if u in set(keys)]
    assert len(q["log"]) == 1471 and len(q["ranked"]) == 982
    assert {u for u, _, _ in q["ranked"]} == set(order) - set(keys)
    assert q["ranked"] == sorted(q["ranked"], key=lambda x: (-x[1], -x[2], x[0]))
    done = [i for _, rows in q["log"] for i in rows]
    assert len(done) == len(set(done)) == 2647
    assert set(done) == {
        i for i, t in z["outcomes"]["pending keys"].items() if t["verdict"] != "pending keys"
    }
    assert len(z["public"]) == len({r["url"] for r in z["public"]}) == 11
    assert all(len(r["sha256"]) == 64 and r["status"] == 200 for r in z["public"])
    assert not {r["url"] for r in z["public"]}.intersection(
        r["url"] for r in old["public"] + old["priorPublic"]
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
    for source, count in [("pending keys", 3068), ("coarse gap", 17), ("unresolved (void)", 1318)]:
        rows = z["outcomes"][source]
        assert len(rows) == count and set(rows) == {
            i for i, r in old["outcomes"].items() if r["verdict"] == source
        }
        for i, r in rows.items():
            parts = {
                h: z["measured"].get(h, {}).get("verdict", v)
                for h, v in old["outcomes"][i]["parts"].items()
            }
            assert r == dict(parts=parts, verdict=min(parts.values(), key=priority.index))

    def shapes(label):
        return {
            h
            for r in old["outcomes"].values()
            if r["verdict"] == label
            for h, v in r["parts"].items()
            if v == label
        }

    assert set(z["voids"]) == shapes("unresolved (void)") and len(z["voids"]) == 1266
    assert old["inheritedVoidHolds"] == 5863
    for d in z["voids"].values():
        assert d["share"] == (d["valid"] / d["pixels"] if "pixels" in d else 0)
        assert not any(t.get("safe") for t in d["parts"])
    assert set(z["bounds"]) == shapes("coarse gap") and len(z["bounds"]) == 9
    for h, d in z["bounds"].items():
        assert d["observed"] == d["maximum"] - d["minimum"]
        if d["pixels"] != d["valid"]:
            assert d["pixels"] - d["valid"] == 6 and z["measured"][h]["verdict"] == "unresolved (void)"
    assert len(z["frontier"]) == 20 and all(len(t["replay"]) == 64 for t in z["frontier"][:10])
    assert z["frontier"][0]["reason"] == "pitch" and z["frontier"][0]["margin"] == 0.0014600214696045555
    p = z["proofs"]
    assert len(set(z["roadLog"])) == len(z["roadLog"]) == 48
    assert set(z["roadLog"]) <= z["roadPins"].keys() and all(
        len(v) == 64 for v in z["roadPins"].values()
    )
    assert Counter(p["results"][h]["verdict"] for h in p["roots"]) == {
        "survey pass": 4,
        "road review": 18,
    }
    for h, t in p["results"].items():
        assert len(t["replay"]) == 64 and t["k"] == "15225" and 1 <= len(t["group"]) <= 5
        assert t["support"] == dict(lineVoid=0, baseVoid=0, corridorVoid=0, tracks=[0] * 16)
        assert (
            t["votes"] >= 12 and t["base"]["live"] == "pass" and t["base"]["cm"] >= t["base"]["required"]
        )
        a = t["lift"]
        assert (
            a["gain_m"] >= 80
            and a["length_m"] >= 300
            and a["max_deg"] <= 30
            and a["min_deg"] >= 0
            and a["cross_deg"] <= 8
            and a["clearance_m"] >= 10
        )
        assert t["gap"] == t["discretion"] == 0 and t["median"] >= 150 and t["p25"] >= 135
        d = min(r["lower"] for r in t["roads"])
        assert all(set(r["tested"]) <= z["roadPins"].keys() for r in t["roads"])
        assert any(r["base"] == t["base"]["point"] and r["exact"] and r["m"] == d for r in t["roads"])
        assert t["distance"] == d and t["penalty"] == max(0, d - 1000)
        assert t["verdict"] == ("survey pass" if d <= 1000 else "road review")
    assert set(z["packet"]) == {"02321", "06322", "15225"}
    for k, site in z["packet"].items():
        rows = site["drawings"]
        assert rows == sorted(rows, key=key) and site["selected"] == [r["id"] for r in rows[:3]]
        for r in rows:
            assert (
                r["rules"] == rules(r)
                and len(r["rules"]) == 10
                and r["unknown"] == sum(t["status"] == "unknown" for t in r["rules"])
            )
            assert 1 <= len(r["lots"]) <= 3 and all(t["gap"] <= 5 for t in r["neighbours"].values())
            assert set(r["travel"]) == {"strip", "public", "airline", "major", "centre", "50k", "100k"}
            assert all(t["place"] and t["km"] >= 0 for t in r["travel"].values())
            assert (
                not r["mapped"]["inside"]
                and r["verdict"] == "survey pass, rule-10 registry check pending"
            )
            assert r["base"]["live"] == "pass" and r["votes"] >= 12 and r["distance"] <= 1000
            assert r["gap"] == max(0, 150 - r["median"], 135 - r["p25"]) <= 5
            if r["gap"]:
                assert r["base"]["cm"] > r["base"]["required"]
            assert r["risk"]["cat"]["feasible"] and not r["risk"]["cat"]["outside"]
            assert not any(r["risk"]["segments"][v]["sustained"] for v in ("cat", "descent"))

    def clips(t):
        if isinstance(t, dict):
            if "accepted" in t and "depth_m" in t:
                assert t["accepted"] == (max(t["width_m"], t["depth_m"]) <= 5)
            for v in t.values():
                clips(v)
        elif isinstance(t, list):
            for v in t:
                clips(v)

    clips(z["packet"])
    new = {t["id"] for t in z["packet"]["15225"]["drawings"] if t["source"] == 19}
    assert (
        new
        == set(z["approach"])
        == {h for h, t in p["results"].items() if t["verdict"] == "survey pass"}
    )
    for x in z["approach"].values():
        assert (
            len(x["crossed"]) == 6
            and sum(bool(t["lift"]) for t in x["hits"]) == 2
            and sum(bool(t["piste"]) for t in x["hits"]) == 3
        )
    assert Counter(t["verdict"] for t in prev["rows"].values()) == {
        "survey pass": 28,
        "road review": 126,
    }
    a = z["packet"]["02321"]["drawings"][0]
    assert (a["median"], a["distance"], a["route"]["connectors"], a["mapped"]["areas"][0][0]) == (
        184.21240226193476,
        898.8555183403163,
        [115.85731764297863, 1.0740069226426643],
        624.1580166313023,
    )
    assert Counter(t["verdict"] for t in old["northRows"].values()) == {
        "survey pass": 17,
        "road review": 19,
    }
    n = z["packet"]["06322"]["drawings"]
    assert {(181.1309252501173, 710.7987153022758), (243.46110005610427, 411.703177909207)} <= {
        (t["median"], t["distance"]) for t in n
    }
    c = z["controls"]
    assert sorted(c["older"]) == [3915.230805437521] * 2 + [4002.4448628007926]
    u = z["packet"]["15225"]["drawings"]
    assert u[0]["id"].startswith("f226383c") and len(u[0]["lots"]) == 1
    html = P.with_suffix(".html").read_text()
    for town in z["packet"].values():
        for drawing in town["drawings"]:
            assert f'index.html?plot=D-b71_r19-{drawing["id"]}#snowrecon-dossier-b71_r19' in html
    assert any(
        t["median"] == 164.23157497933633
        and t["distance"] == 748.2125504257115
        and t["route"]["connectors"][0] == 744.4510736663456
        for t in u
    )
    assert any(
        t["gap"] == 0.8052340839412295
        and t["base"]["cm"] == 308
        and t["base"]["required"] == 182.7093405229941
        for t in u
    )
    assert (
        c["strict"]["median"] == 150.65099130508008 and c["five"]["lift"]["gain_m"] == 146.97567428745015
    )
    assert c["uonuma"] == [
        [167.80808415296764, 739.0042026762428],
        [193.4740179638953, 741.1037581603414],
    ]
    print("Honshu 19 controls, key order, outcomes, site packet, privacy and Run 169 comparison OK")


if __name__ == "__main__":
    check()
