"""Local acceptance against #739, Run 170, published routes and survey targets."""

import base64, json, re
from collections import Counter
from hashlib import sha256
from snowrecon_b71_r20_page import P, render
from snowrecon_b71_r19_packet import prior, rules
from snowrecon_dossiers import OUT, SOURCES, honshu20
from check_snowrecon_privacy import check_dossiers


def check():
    stamp = sha256()
    for path in (P.with_suffix(".html"), P):
        raw = path.read_bytes()
        assert not re.search(
            r"所有者|氏名|住所|登記名義|代表者|owner|mailing_address|proprietor|KEYCODE|/Users/|/tmp/|¥",
            raw.decode(),
            re.I,
        )
        stamp.update(raw)
    assert stamp.hexdigest() == "9ed2fc813703942895d85516435c435afc0f92c9da50b0376045d6b74770aab0"
    z = json.loads(raw)
    html = P.with_suffix(".html").read_text()
    assert render(z) == html
    old = prior(19)
    s = z["scope"]
    b = s["run170"]
    assert b["region"] == "Hokkaido" and b["newGeometry"] == b["intersection"] == 0
    assert b["sha256"] == sha256(P.with_name("snowrecon_b71_r19.json").read_bytes()).hexdigest()
    raw = P.with_name("snowrecon_r167_census.json").read_bytes()
    assert sha256(raw).hexdigest() == s["baseline"] == old["scope"]["prior"]
    assert not set(s["additional"]).intersection(json.loads(raw)["ids"])
    assert old["frontier"][0]["margin"] == 0.0014600214696045555
    assert '"actual": 21.036873804593963' in json.dumps(old["bounds"])
    assert z["ranked"] == old["queue"]["ranked"] and len(z["ranked"]) == 982
    assert list(z["receipts"]) == [u for u, _, _ in z["ranked"]]
    batches = Counter()
    for r in z["disk"]:
        if r["free"] < 6 * 2**30:
            assert r["phase"] in ("peakreview", "resumeOffline")
            continue
        assert 0 <= r["count"] <= 60
        batches[r["phase"]] += r["count"]
    assert batches["keys17"] == 982 and batches["keys16"] == len(z["roadLog"]) == 45
    assert len(z["public"]) <= 20
    for r in z["public"]:
        assert batches[r["name"]] == 1 and r.get("bytes", 0) < 5000000
    for k, q in z["peaks"].items():
        r = next(r for r in z["public"] if r["name"] == "peak" + k)
        assert sha256(base64.b64decode(q["jpeg"])).hexdigest() == r["sha256"]
    pending = {
        i: t for i, t in old["outcomes"]["pending keys"].items() if t["verdict"] == "pending keys"
    }
    assert pending.keys() == z["outcomes"].keys() and len(pending) == 421
    assert {h for t in pending.values() for h, v in t["parts"].items() if v == "pending keys"} == z[
        "measured"
    ].keys()
    for i, t in pending.items():
        assert not i.startswith("01")
        parts = {
            h: z["measured"][h]["verdict"] if v == "pending keys" else v for h, v in t["parts"].items()
        }
        assert parts == z["outcomes"][i]["parts"]
    assert Counter(x["verdict"] for x in z["outcomes"].values()) == {
        "fail": 277,
        "unresolved (void)": 139,
        "relief": 2,
        "coarse gap": 2,
        "road review": 1,
    }
    assert all(1 <= len(t["group"]) <= 5 and not t["k"].startswith("01") for t in z["measured"].values())
    nearest = sorted((t["relative"], h) for h, t in z["measured"].items() if t["verdict"] == "fail")
    assert nearest[:20] == [(r["relative"], r["shape"]) for r in z["frontier"]]
    assert all(len(x["replay"]) == 64 for x in z["frontier"][:10])
    p = z["proofs"]
    assert len(p["roots"]) == 1 and len(p["results"]) == 2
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
        assert d > 1000 and z["sites"][h]["verdict"] == "road review · no lead"
    sites = z["sites"]
    for k, median, road in [
        ("15225", 154.049869919029, 668.3247652219577),
        ("alternate", 154.04900136087468, 668.324765066697),
        ("06322", 152.47386004050816, 621.1624855852402),
        ("02321", 184.21240226193476, 898.8555183403163),
    ]:
        assert (sites[k]["median"], sites[k]["distance"]) == (median, road)
    assert sites["alternate"]["route"]["connectors"] == [182.0898287202075, 1.3966562310469517]
    u = sites["15225"]
    assert (
        u["mapped"]["areas"][0][0] == 1102.1348679988441
        and u["risk"]["segments"]["access"]["missing"] == 1031
    )
    a = z["access"]
    assert a["osm"]["avoid"] == a["rdcl"]["avoid"] == None and a["rdcl"]["shortest"] is None
    m = a["osm"]["minimum"]
    assert m["parcels"] == 6 and m["hits"] == list(range(5)) and m["metres"] == 2979.525715529675
    assert {r["way"] for r in a["features"]} == {r["way"] for r in z["approach"][u["id"]]["hits"]}
    assert all(t["status"] == "unknown" and t["inventory"] == "operating" for t in a["features"])
    check_dossiers()
    assert json.loads((OUT / "reports.json").read_bytes())["b71_r20"] == "b71_r20"
    assert honshu20(SOURCES["b71_r20"]) == json.loads((OUT / "b71_r20.json").read_bytes())
    targets = json.loads((OUT / "targets.json").read_bytes())["targets"]
    for r in z["frontier"]:
        uid = "D-b71_r20-" + r["shape"]
        assert (
            targets[uid] == "dossier-b71_r20"
            and f"index.html?plot={uid}#snowrecon-dossier-b71_r20" in html
        )
    for t in sites.values():
        assert 1 <= len(t["lots"]) <= 3 and t["rules"] == rules(t)
        assert t["risk"]["cat"]["feasible"] and all(
            not t["risk"]["segments"][k]["sustained"] for k in ("cat", "descent")
        )
        assert not t["mapped"]["inside"] and t["base"]["live"] == "pass"
        uid = "D-b71_r20-" + t["id"]
        assert (
            targets[uid] == "dossier-b71_r20"
            and f"index.html?plot={uid}#snowrecon-dossier-b71_r20" in html
        )
    print("Honshu 20 · controls, privacy, routing, reconciliation, road proofs and 26 map targets OK")


if __name__ == "__main__":
    check()
