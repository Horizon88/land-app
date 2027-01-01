"""Offline acceptance. No network, secrets, scratch data or workflow required."""

from snowrecon_b71_r17_page import P, render
from collections import Counter
from hashlib import sha256
from pathlib import Path
import gzip, json, re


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
    assert stamp.hexdigest() == "69a562321e927c846de038090d5a891ae16e821f86f0a403a293a8b062b18892"
    z = json.loads(raw)
    assert render(z) == P.with_suffix(".html").read_text()
    raw = Path("docs/snowrecon_b71_r16.json").read_bytes()
    assert sha256(raw).hexdigest() == z["parent"]
    p = json.loads(raw)
    a = json.loads(Path("docs/snowrecon_b71_r15.json").read_bytes())
    assert (
        z["controls"] == p["controls"] and z["five"] == p["five"] and z["priorDocuments"] == p["public"]
    )
    assert z["controls"]["uonuma"] == [
        [167.80808415296764, 739.0042026762428],
        [193.4740179638953, 741.1037581603414],
    ]
    assert z["five"]["lift"]["gain_m"] == 146.97567428745015
    assert z["north"] == p["zone"]["controls"] and {1389.9351109571348, 1408.190665126377} <= {
        t[1] for t in z["north"].values()
    }
    assert z["pitch"] == [0.06453123700984544, 0.0013504935161463652]
    assert z["baseline"] == [186.21161417736135, 185.80530832330598, 16]
    assert z["roadLog"][0] == "16/58302/24646" and len(set(z["roadLog"])) == len(z["roadLog"]) == 150
    assert set(z["roadLog"]) <= z["roadPins"].keys()
    assert len(z["public"]) <= 30 and len(set(t["name"] for t in z["public"])) == len(z["public"])
    assert (
        z["public"][-1]["sha256"] == "b6d54351e39449edd8937b2b480c209879501d169892e41ec35087e57d6b1d79"
    )
    for h, t in z["proofs"].items():
        assert h == sha256(json.dumps(t, sort_keys=True).encode()).hexdigest()
        assert set(t["tested"]) <= z["roadPins"].keys()
        if t["exact"]:
            assert t["key"] in t["tested"] and t["lower"] == t["m"]
    rows = z["rows"]
    assert len(rows) == 154 and all(45832 in x["group"] and x["k"] == "02321" for x in rows.values())
    assert len(set(z["extra"]) & set(p["pending"])) == 2 and len(z["extra"]) == 3
    assert set(rows) | (set(z["extra"]) & set(p["pending"])) == set(p["pending"])
    assert set(z["six"]) == {h for h, t in p["rings"]["rows"].items() if t["distance"] is None}
    assert len(z["six"]) == 6 and sum(x["distance"] is None for x in z["six"].values()) == 3
    assert Counter(x["verdict"] for x in rows.values()) == {"survey pass": 28, "road review": 126}
    assert z["ranked"] == sorted(
        rows, key=lambda h: (rows[h]["distance"], -rows[h]["median"], len(rows[h]["group"]), h)
    )
    best = rows[z["ranked"][0]]
    assert best["distance"] == 898.8555183403163 and rows[z["single"]]["distance"] == 1050.026420778848
    for h, x in rows.items():
        assert x["delta"] == [
            x["distance"] - best["distance"],
            x["median"] - best["median"],
            len(x["group"]) - len(best["group"]),
        ]
        assert all(z["proofs"][key]["exact"] for i, key in x["proof"])
    for family in [rows, z["extra"], z["six"]]:
        for h, x in family.items():
            assert 1 <= len(set(x["group"])) == len(x["group"]) <= 5 and not x["k"].startswith("01")
            rr = [z["proofs"][key] for i, key in x["proof"]]
            low = min(t["lower"] for t in rr)
            if x["distance"] is None:
                assert x["lower"] == low and x["excess"] is None and x["verdict"] == "unresolved (road)"
                assert not any(t["exact"] and t["m"] == low for t in rr)
            else:
                assert x["distance"] == low and any(t["exact"] and t["m"] == low for t in rr)
                assert x["verdict"] == ("road review" if low > 1000 else "survey pass")
                assert x["excess"] == max(0, low - 1000)
            if family is not z["six"]:
                assert (
                    x["replay"]
                    and x["snow"]["live"] == "pass"
                    and x["snow"]["cm"] >= x["snow"]["required"]
                )
                assert (
                    x["votes"] >= 12 and x["median"] >= 150 and x["p25"] >= 135 and x["discretion"] == 0
                )
                assert x["lift"]["gain_m"] >= 80 and x["lift"]["length_m"] >= 300
                assert z["proofs"][dict(x["proof"])[x["best"]]]["base"] == x["snow"]["point"]
    d = z["site"]
    l = d["land"]
    f = d["flow"]
    assert (
        len(l["travel"]) == 7
        and len(l["lots"]) == 24
        and sum(t["gap"] is not None for t in l["lots"].values()) == 23
    )
    assert [l["lots"][h]["lot"] for h in d["hashes"]] == ["42", "43", "1-5"]
    assert not d["mapped"]["inside"] and len(d["mapped"]["areas"]) == 2
    assert f["cat"]["feasible"] and not f["cat"]["outside"] and not f["missingKeys"]
    assert len(f["segments"]) == 5 and all(
        not any(t[k] for k in ("edge", "void", "missing")) for t in f["segments"].values()
    )
    for t in l["lots"].values():
        for clip in t["clips"].values():
            assert clip["accepted"] == (max(clip["width_m"], clip["depth_m"]) <= 5)
        if all(c["accepted"] for c in t["clips"].values()):
            assert not t["trimmed"]
    hashes = set(l["lots"])
    for k in a["towns"]:
        assert not k.startswith("01")
        raw = Path("docs/snowrecon_b71_r12_" + k + ".json.gz").read_bytes()
        assert sha256(raw).hexdigest() == a["pins"][k]
        hashes.update(json.loads(gzip.decompress(raw))["members"].values())
    s = z["scope"]
    assert len(hashes) == s["honshu"] and len(set(s["lots166"])) == 104 and s["intersection"] == 0
    assert not hashes.intersection(s["lots166"] + p["scope"]["lots165"] + a["scope"]["hashes"])
    b = Path("docs/snowrecon_r166.json")
    if b.exists() and sha256(b.read_bytes()).hexdigest() == s["digest166"]:
        data = json.loads(b.read_bytes())
        assert set(s["lots166"]) == set(data["shapes"]) | {
            h for k in ("holds", "frontier") for t in data[k].values() for h in t["members"]
        }
    log = z["queue"]["log"]
    ranked = [x[0] for x in p["plan"]["ranked"]]
    catchment = set(f["pins"]) & set(z["nativeLog"])
    assert len(catchment) == 35 and [u for u in z["nativeLog"] if u not in catchment] == ranked[:1165]
    assert [u for u, _ in log] == [u for u in ranked if u in z["receipts"]]
    assert len(z["nativeLog"]) == len(z["receipts"]) == 1200 and set(z["nativeLog"]) == set(
        z["receipts"]
    )
    assert set(u for u, _ in log) <= set(z["receipts"])
    assert set(t[0] for t in z["queue"]["ranked"]) == set(ranked) - set(z["receipts"])
    for old, out in z["outcomes"].items():
        ids = [i for group in out.values() for i in group]
        assert len(ids) == len(set(ids)) == p["counts"][old]
        assert set(ids) == {
            f"{k}/{i}" for k, t in p["towns"].items() for i in t["outcomes"].get(old, [])
        }
    done = [i for _, ids in log for i in ids]
    assert len(done) == len(set(done)) == 20494
    assert set(done) == {
        i for k, ids in z["outcomes"]["pending keys"].items() if k != "pending keys" for i in ids
    }
    assert len(z["caps"]) == 34 and len(z["voids"]) == 30
    for t in z["caps"].values():
        count = 1000
        for b in t["batches"]:
            assert b["start"] == count and 0 < b["count"] <= 200 and not b["candidates"]
            count += b["count"]
        assert count == min(3000, t["fit_count"])
    assert sum(b["count"] for t in z["caps"].values() for b in t["batches"]) == 30888
    assert sum(b["tested"] for t in z["caps"].values() for b in t["batches"]) == 5394
    expected = set()
    ready = set(p["receipts"]) | set(z["receipts"])
    for k, t in p["towns"].items():
        old = a["towns"][k]
        for j, (_, s, _) in t["pool"].items():
            if s != "pending keys":
                continue
            h, w = old["pool"][int(j)][:2]
            if all(old["keys"][i] in ready for i in old["windows"][w]):
                expected.add(h)
    assert set(z["measured"]) == expected and len(expected) == 17950
    for x in z["measured"].values():
        if x["verdict"] in ("survey pass", "road review"):
            assert x["replay"] and x["snow"]["live"] == "pass" and x["gap"] <= 5
            assert x["verdict"] == "survey pass" or x["gap"] == 0
    assert len(z["frontier"]) == 20 and all(t["replay"] for t in z["frontier"][:10])
    assert [t["relative"] for t in z["frontier"]] == sorted(
        t["relative"] for t in z["measured"].values() if t["verdict"] == "fail"
    )[:20]
    print("Honshu 17 OK", Counter(t["verdict"] for t in z["measured"].values()))


if __name__ == "__main__":
    check()
