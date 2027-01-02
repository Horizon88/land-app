"""Offline controls on the published graph, individual native routes, ledger and viewer."""

import gzip, json, shutil, re, tempfile
import numpy as np
from collections import Counter
from hashlib import sha256
from pathlib import Path
from snowrecon_b71_r28_page import P, render
from snowrecon_dossiers import OUT, SOURCES, honshu20
from check_snowrecon_privacy import check_dossiers


def load(p):
    return json.loads(Path(p).read_bytes())


def packed(p):
    return json.load(gzip.open(p))


def digest(p):
    return sha256(Path(p).read_bytes()).hexdigest()


def road(d):
    assert d["exact"] == ("m" in d) == (not d["missing"])
    assert d["lower"] <= d["upperM"] <= 1000
    if d["exact"]:
        assert d["m"] == d["upperM"]


def check():
    z = load(P)
    assert render(z) == P.with_suffix(".html").read_text()
    prefix = str(P.with_suffix(""))
    scope = Path("scripts/snowrecon_b71_r28_scope.json.gz")
    s = packed(scope)
    assert s["grade"] == 25 and s["base"] == "eea54fe0a39f769f9a15c3f83abac9c79e9e6916"
    for p, h in {**s["pins"], **z["pins"]}.items():
        assert digest(p) == h
    old = load("docs/snowrecon_b71_r27.json")
    frozen = load("docs/snowrecon_b71_r26.json")["newSites"][z["frozenID"]]
    assert frozen["road"]["m"] == 182.45907309509911 and frozen["trial"]["median"] == 260.9057488222823
    assert old["closestGain"] == 1.0760843282694168 and z["freeze"] == old["freeze"]
    assert (
        len(z["newSites"]) == 7 and z["newSites"].keys() == s["sites"].keys() == old["newSites"].keys()
    )
    assert sum(v["status"].startswith("terrain") for v in s["sites"].values()) == 3
    for h, x in z["newSites"].items():
        y = old["newSites"][h]
        assert x["group"] == y["group"] and len(x["group"]) <= 5
        assert (
            x["verdict"] == "cat route feasible" and x["status"] == "survey pass · pre-report items open"
        )
        if y["cat"].get("feasible"):
            original = x["original"]
            assert original == s["sites"][h]["original"]
            assert (
                original["peak"]
                == y["cat"]["native"]["peak"]
                == max(a[2] for a in original["spikes"])
                > 25
            )
            assert abs(sum(a[1] for a in original["spikes"]) - original["overM"]) < 1e-7
        cat = x["cat"]
        assert not cat["missing"] and not cat["void"] and cat["trace"]["peak"] <= 25
        assert cat["trace"]["overM"] == 0 and not cat["trace"]["spikes"]
        assert np.isclose(sum(cat["catM"].values()), cat["trace"]["m"], rtol=0, atol=1e-4)
        assert not cat["added"] and not cat["extra"]
        if "option" in x:
            o = x["option"]
            assert o["trace"]["peak"] <= 25 and not o["trace"]["overM"]
            assert len(o["added"]) + len(x["group"]) <= 5 and all(o["catM"][h0] > 0 for h0 in o["added"])
        lift = x["lift"]
        t = x["trial"]
        assert not lift["reason"] and lift["line"] == y["lift"]["line"]
        assert (
            t["drops"] == y["trial"]["drops"]
            and t["votes"] >= 12
            and t["median"] >= 150
            and t["p25"] >= 135
        )
        assert t["base"]["live"] == "pass" and not any(t["tracks"])
        assert lift["line"][1] == cat["path"][0] and cat["path"][-1] == t["reference"][0]
        assert t["reference"][-1] == lift["line"][0] == x["road"]["base"] and x["endGap"] == 0
        road(x["road"])
        assert len(x["travel"]) == 7 and not x["inside"] and not x["buildingHits"]
        for j in x["group"]:
            assert x["roles"][j][:2] == y["roles"][j] and sum(x["roles"][j][:2]) > 0
            assert x["roles"][j][-1] == cat["catM"][j]
            assert not z["context"]["plots"][j]["evidence"]["inside"]
        assert all(x["exposure"]["segments"][k]["sustainedCells"] == 0 for k in ("cat", "return"))
    assert z["context"] == old["context"]
    assert z["remaining"] == {k: v["counts"]["untested at cap"] for k, v in old["summary"].items()}
    assert sum(z["remaining"].values()) == 778941
    c = packed(prefix + "_census.json.gz")
    b = packed(prefix + "_bounds.json.gz")
    results = packed(prefix + "_search.json.gz")
    assert c["scope"] == digest(scope) and c["enumerator"] == digest(
        "scripts/snowrecon_b71_r28_graph.cpp"
    )
    assert set(results) == set(c["towns"]) == {"06365", "06203"}
    assert len(s["missing"]) == 81 and set(s["missing"].values()) == {"never requested"}
    assert set(s["missing"]) == set(b["updated"]["pins"])
    assert len(c["events"]) <= 400 and len(b["events"]) - len(c["events"]) <= 500
    assert sum(x["bytes"] for x in b["events"].values()) == z["budget"]["bytes"] <= 2**30
    for u, e in b["events"].items():
        assert e["url"] == "https://cyberjapandata.gsi.go.jp/xyz/" + (
            "experimental_rdcl/" + u + ".geojson" if u.startswith("16/") else "dem1a_png/" + u + ".png"
        )
        assert e["status"] in (200, 404) and (e["status"] == 200) == ("pin" in e)
    assert sum(t["searches"] for t in z["towns"].values()) == 80000
    assert np.sum([t["held"] for t in z["towns"].values()], axis=0).tolist() == [57739, 33, 45361]
    rank = []
    lines = Counter()
    seen = set()
    gains = []
    for k, t in c["towns"].items():
        summary = z["towns"][k]
        d = b["towns"][k]
        assert len(t["held"]) == len(s["towns"][k]["index"])
        assert np.bincount(t["held"]).tolist() == summary["held"]
        for j, status in enumerate(t["held"]):
            assert (t["upper"][j] <= 1000) == (status == 0)
            if status == 1:
                assert t["roadLower"][str(j)] > 1000 and not t["unseen"][j]
            if status == 2:
                assert t["unseen"][j] or t["roadLower"][str(j)] <= 1000
        assert sum(t["flags"].values()) + len(t["ids"]) == t["whole"]
        assert sum(map(sum, t["counts"])) == sum(summary["counts"].values()) == summary["sets"]
        for x, y in zip(t["counts"], d["counts"]):
            assert x[:2] == y[:2] and x[2] == sum(y[2:])
        a = np.frombuffer(
            gzip.decompress(Path(prefix + "_" + k + ".bin.gz").read_bytes()), dtype="5u4,V32,u1"
        )
        assert len(a) == sum(x[7] for x in d["counts"])
        ix = np.flatnonzero(a["f2"] == 0)
        assert len(np.unique(a["f1"][ix])) == len(ix)
        best = max(v["median"] for rec in results[k]["replays"].values() for v in rec.get("votes", []))
        assert best == {"06203": 134.14402031702568, "06365": 32.55061624279995}[k]
        assert str(best) in render(z)
        rows = dict(results[k]["rows"])
        assert len(rows) == len(results[k]["rows"]) == len(ix) - summary["untested"]
        assert list(rows) == list(ix[np.argsort((a["f0"][ix] > 0).sum(1), kind="stable")][: len(rows)])
        assert Counter(r["reason"] for r in rows.values()) == summary["first"]
        assert sum(r["reason"] != "inset span" for r in rows.values()) == summary["searches"]
        for i, r in rows.items():
            h = a["f1"][i].tobytes().hex()
            assert h not in seen
            seen.add(h)
            group = [int(j) - 1 for j in a["f0"][i] if j]
            assert 1 <= len(group) <= 5 and min(t["dist"][j] for j in group) <= 1000
            assert (r["span"] < 300) == (r["reason"] == "inset span")
            if r["reason"] == "gain" and r["margin"] <= 5:
                gains.append(r["margin"])
                assert min(q["shortfallM"] for q in r["profiles"]) == r["margin"]
                assert all(
                    q["additional"]
                    or (r["outcome"] == "discretion pending" and q["base"]["live"] == "pass")
                    for q in r["profiles"]
                )
            if r["reason"] == "fit":
                item = results[k]["replays"][str(i)]
                assert item["shape"] == h and len(item["votes"]) == r["count"]
                for v in item["votes"]:
                    assert len(v["drops"]) == 16 and v["status"] != "road pending"
                    road(v["road"])
                    lines[v["status"]] += 1
            if r["reason"] in ("pitch", "cross"):
                rank.append((r["margin"] / (30 if r["reason"] == "pitch" else 8), h))
    assert lines == z["votes"] and len(gains) == z["gainSets"] and min(gains) == z["closestGain"]
    assert [h for _, h in sorted(rank)[:20]] == [x["shape"] for x in z["frontier"]]
    for x in z["frontier"]:
        road(x["road"])
        assert len(x["travel"]) == 7
    name = "b71_r28"
    file = OUT / (name + ".json")
    for p in [scope, *P.parent.glob("snowrecon_b71_r28*"), file]:
        if p.name.endswith(".bin.gz"):
            continue
        raw = gzip.decompress(p.read_bytes()).decode() if p.suffix == ".gz" else p.read_text()
        assert not re.search(
            r"所有者|氏名|住所|登記名義|代表者|owner|mailing_address|proprietor|KEYCODE|/Users/|/tmp/|¥|data:image",
            raw,
            re.I,
        ), p
    with tempfile.TemporaryDirectory() as root:
        shutil.copyfile(file, Path(root) / file.name)
        check_dossiers(directory=Path(root))
    assert load(file) == honshu20(SOURCES[name]) and load(OUT / "reports.json")[name] == name
    targets = load(OUT / "targets.json")["targets"]
    for row in load(file):
        uid = "D-b71_r28-" + row["id"]
        assert targets[
            uid
        ] == "dossier-b71_r28" and "index.html?plot=" + uid + "#snowrecon-dossier-b71_r28" in render(z)
    print(
        "Honshu 28 · seven native connections, release ledger, trial order, margins, controls, links and privacy OK"
    )


if __name__ == "__main__":
    check()
