"""Offline publication checks including an isolated dossier vocabulary test."""

from collections import Counter
from hashlib import sha256
import gzip, json, re, shutil, tempfile
from pathlib import Path
from snowrecon_b71_r27_page import P, render
from snowrecon_dossiers import OUT, SOURCES, honshu20
from check_snowrecon_privacy import check_dossiers


def load(p):
    return json.loads(Path(p).read_bytes())


def check():
    html = P.with_suffix(".html").read_text()
    z = load(P)
    assert html == render(z)
    for p in [*P.parent.glob("snowrecon_b71_r27*"), OUT / "b71_r27.json"]:
        if p.name.endswith(".bin.gz"):
            continue
        assert not re.search(
            r"所有者|氏名|住所|登記名義|代表者|owner|mailing_address|proprietor|KEYCODE|/Users/|/tmp/|¥|data:image",
            (gzip.decompress(p.read_bytes()).decode() if p.suffix == ".gz" else p.read_text()),
            re.I,
        )
    import numpy as np
    from snowrecon_snowline import verdict

    scope = load("scripts/snowrecon_b71_r27_scope.json")
    assert scope == z["scope"] and scope["base"] == "9e1e5399a8bd80072f099a10684fe08edcddb276"
    for path, h in scope["pins"].items():
        assert sha256(Path(path).read_bytes()).hexdigest() == h
    for path, h in z["pins"].items():
        assert sha256((P.parent / path).read_bytes()).hexdigest() == h
    assert len(scope["north"]) == 23 and all(x["status"] == "absent" for x in scope["north"])
    assert z["restore"] == "not run: gate closed" and len(z["conditions"]) == 3
    assert z["downloads"] == z["overlap"]["intersection"] == 0 and z["overlap"]["keys"] > 20000

    def packed(name):
        return json.load(gzip.open(P.parent / f"snowrecon_b71_r{name}.json.gz"))

    def binary(name):
        return gzip.decompress((P.parent / f"snowrecon_b71_r24_{name}.bin.gz").read_bytes())

    prev = load(P.with_name("snowrecon_b71_r26.json"))
    assert z["freeze"] == prev["freeze"]["verdict"] and "frozen 2027-01-02" in z["freeze"]
    pair = prev["newSites"][z["frozenID"]]
    assert pair["road"]["m"] == 182.45907309509911 and pair["trial"]["median"] == 260.9057488222823
    assert (
        min(x["margin"] for x in prev["frontier"] if x["reason"] == "clearance") == 0.04296776049838158
    )
    north = prev["atlas"]
    assert north["03201"]["passing"] == 0
    assert (
        round(sum(x["ha"].get("pass", 0) for k, x in north.items() if k[:2] in ("02", "03", "05")), 2)
        == 460763.14
    )
    restore = z["restoreOrder"]
    assert [x["name"] for x in restore] == [
        x["name"]
        for x in sorted(scope["north"], key=lambda x: -north[x["name"][:5]]["ha"].get("pass", 0))
        if not x["name"].startswith("03201")
    ]
    assert all(x["passingHa"] == north[x["name"][:5]]["ha"].get("pass", 0) for x in restore)
    c = packed("27_census")
    assert c["restoreOrder"] == restore and set(c["towns"]) == {"06203", "06365"}
    for k, t in c["towns"].items():
        assert t["whole"] == sum(t["flags"].values()) and t["sets"] == []
        assert t["flags"]["no cached public corridor"] > 0 and t["missing"]
        assert z["other"][k]["missingKeys"] == len(t["missing"])
        totals = Counter()
        for cm, area, gate in t["cells"].values():
            assert gate == (verdict(cm, 172, 10.709340522994108) or "unknown")
            totals[gate] += area
        assert totals == t["ha"] and t["passing"] == sum(a[-1] == "pass" for a in t["cells"].values())
    a = np.frombuffer(binary("groups"), dtype="5u2,V32,u1")
    state = np.frombuffer(binary("ledger"), dtype="u1")
    towns = packed("24_census")["towns"]
    old = packed("25_search")
    prior = {x["shape"] for x in packed("26_census")["queue"].values()}
    data = packed("27_search")
    rows = dict(data)
    assert len(rows) == len(data) and sum(r["reason"] != "inset span" for r in rows.values()) == 80000
    assert len(z["summary"]) == 13 and sum(x["rows"] for x in z["summary"].values()) == 1447872
    assert len(set(rows) & set(map(int, old))) == 0
    counts = Counter()
    outcomes = Counter()
    unique = set()
    rank = []
    native = packed("24_native")
    d = native["lots"]["15225"]
    # Recompute the cut in public data alone, independently of scratch and job order.
    todo = np.flatnonzero(state == 7)
    todo = todo[~np.isin(todo, list(map(int, old)))]
    assert len(todo) == 859064
    bounds = np.asarray(native["bounds"]["15225"])
    each = a["f0"][todo]
    high = np.full(len(bounds) + 1, -np.inf)
    low = -high
    for key, x in d.items():
        if "hi" in x:
            high[int(key)], low[int(key)] = x["hi"], x["lo"]
    drop = high[each].max(1) - low[each].min(1)
    lo = np.vstack(([np.inf, np.inf], bounds[:, 1:3]))[each].min(1)
    hi = np.vstack(([-np.inf, -np.inf], bounds[:, 3:]))[each].max(1)
    angle = np.degrees(np.arctan2(drop, np.linalg.norm(np.maximum(hi - lo - 20, 0), axis=1)))
    rank_ix = np.lexsort((todo, (each > 0).sum(1), (angle < 15) | (angle > 25), -drop))
    assert np.array_equal(todo[rank_ix[: len(rows)]], list(rows))
    t = towns["15225"]
    for i, r in data:
        assert t["start"] <= i < t["start"] + sum(t["counts"])
        assert state[i] == 7 and not a[i]["f2"]
        h = a[i]["f1"].tobytes().hex()
        assert h not in prior and h not in unique
        unique.add(h)
        g = [int(j) for j in a[i]["f0"] if j]
        assert 1 <= len(g) <= 5 and r["roles"] == [0] * len(g)
        members = [d[str(j)] for j in g]
        low = min((m["lowest"] for m in members if "lowest" in m), key=lambda x: x["z"])
        assert low["live"] == "pass" and r["lowestM"] == low["z"] and r["cm"] == low["cm"]
        assert r["partial"] == any(
            x.get("void") or any(not native["pins"][u] for u in x["keys"]) for x in members
        )
        reason = r["reason"]
        if reason == "gain":
            assert r["margin"] == 80 - r["actual"] > 0
            if r["margin"] <= 5:
                assert min(l["shortfallM"] for l in r["profiles"]) == r["margin"]
                assert all(
                    l["additional"] == ["pitch", "cross"]
                    and l["cross_deg"] > 8
                    and (l["min_deg"] < 0 or l["max_deg"] > 30)
                    for l in r["profiles"]
                )
        if reason == "clearance":
            assert r["margin"] == 10 - r["actual"] > 0
        if reason == "inset span":
            assert r["margin"] == 300 - r["span"] > 0
        assert (r["span"] >= 300) == (reason != "inset span")
        if reason == "cross":
            assert r["actual"] > 8 and r["margin"] == r["actual"] - 8
        if reason in ("pitch", "cross"):
            rank.append((r["margin"] / (30 if reason == "pitch" else 8), h, i))
        if reason == "no valid corridor start":
            assert r["outcome"] == "unresolved corridor start"
        elif reason != "fit":
            assert r["outcome"] == (
                "unresolved coverage" if r["partial"] and reason != "inset span" else reason
            )
        counts[reason] += 1
        outcomes[r["outcome"]] += 1
    assert counts == z["results"]
    for k, x in z["summary"].items():
        assert not k.startswith("01")
        t = towns[k]
        assert sum(x["counts"].values()) == x["rows"] == sum(t["counts"])
        inherited = np.bincount(state[t["start"] : t["start"] + x["rows"]], minlength=9)
        resumed = sum(r["k"] == k for r in old.values())
        assert x["counts"]["lane 25 trial"] == resumed
        assert x["counts"]["untested at cap"] == inherited[7] - resumed - (
            len(data) if k == "15225" else 0
        )
        if k == "15225":
            assert all(x["counts"][r] == n for r, n in outcomes.items())
    assert [x["row"] for x in z["frontier"]] == [i for _, _, i in sorted(rank)[:20]]
    for x in z["frontier"]:
        i = x["row"]
        assert x["shape"] == a[i]["f1"].tobytes().hex()
        assert abs(rows[i]["margin"] - x["margin"]) < 1e-6 and x["known"] <= 1000
        assert len(x["travel"]) == 7 and set(x["roles"]) == set(x["group"])
        road = x["road"]
        assert road["exact"] == ("m" in road) == (not road["missing"])
        assert road["lower"] <= x["known"] and road["base"] == x["snow"]["point"]
    replay = packed("27_returns")
    fits = replay["fits"]
    reductions = replay["reductions"]
    assert set(map(int, fits)) == {i for i, r in data if r["reason"] == "fit"}
    votes = Counter()
    seen = set()
    for key, item in fits.items():
        i = int(key)
        assert item["group"] == [towns["15225"]["ids"][j - 1] for j in a[i]["f0"] if j]
        assert len(item["lines"]) == len(item["votes"]) == rows[i]["count"]
        assert rows[i]["outcome"] in [t["outcome"] for t in item["votes"]]
        for line, t in zip(item["lines"], item["votes"]):
            assert not line["reason"] and line["gain_m"] >= 80 and line["cross_deg"] <= 8
            assert len(t["drops"]) == 16 and set(t["roles"]) == set(item["group"])
            rd = t["road"]
            assert rd["exact"] == ("m" in rd) == (not rd["missing"])
            assert rd["lower"] <= rd["upperM"] <= 1000
            votes[t["outcome"]] += 1
            if t["status"] != "road pending":
                assert t["outcome"] == t["status"] and "reduction" not in t
                continue
            assert t["base"]["live"] == "pass" and t["votes"] >= 12
            assert t["median"] >= 150 and t["p25"] >= 135
            assert not any([t["baseVoid"], t["lineVoid"], t["corridorVoid"], *t["tracks"]])
            active = sorted(h for h, d in t["roles"].items() if sum(d) > 1e-6)
            token = sha256(
                json.dumps([active, line["line"]], separators=(",", ":")).encode()
            ).hexdigest()
            assert t["reduction"] == token
            seen.add(token)
            y = reductions[token]
            assert t["outcome"] == y["status"]
            assert set(y["group"]) <= set(active)
            if y["status"] == "frozen pair":
                assert y["group"] == sorted(
                    load(P.with_name("snowrecon_b71_r24.json"))["members"].values()
                )
            else:
                assert y["trail"][-1]["shape"] in z["newSites"]
    assert votes == z["votes"] and seen == set(reductions)
    for h, x in z["newSites"].items():
        assert x["shape"] == h and x["token"] in reductions and 1 <= len(x["group"]) <= 5
        assert len(x["travel"]) == 7 and x["road"]["upperM"] <= 1000
        assert x["road"]["exact"] == ("m" in x["road"]) == (not x["road"]["missing"])
        for lot in x["group"]:
            info = z["context"]["plots"][lot]
            assert not info["evidence"]["inside"] and not info["evidence"]["buildings"][0]
            assert all(d["context"] for d in info["adjoining"].values())
        if "cat" in x:
            assert set(x["group"]) == {j for j, m in x["roles"].items() if sum(m) > 1e-6}
            assert x["exposure"]["segments"]["return"]["raw"]["releaseM2"] >= 0
        if x["status"].startswith("terrain"):
            assert x["cat"]["feasible"] and x["cat"]["max_grade"] <= 25
            assert all(m["peak"] <= 25 for m in x["cat"]["links"])
            assert max(x["outside"], x["endGap"], x["cat"]["outside"]) <= 1e-6
    name = "b71_r27"
    file = OUT / (name + ".json")
    with tempfile.TemporaryDirectory() as root:
        shutil.copyfile(file, Path(root) / file.name)
        check_dossiers(directory=Path(root))
    assert load(file) == honshu20(SOURCES[name]) and load(OUT / "reports.json")[name] == name
    targets = load(OUT / "targets.json")["targets"]
    for r in load(file):
        uid = "D-b71_r27-" + r["id"]
        assert (
            targets[uid] == "dossier-b71_r27"
            and "index.html?plot=" + uid + "#snowrecon-dossier-b71_r27" in html
        )
    print("Honshu 27 census, 80000 searches, frozen controls, road proofs, links and privacy OK")


if __name__ == "__main__":
    check()
