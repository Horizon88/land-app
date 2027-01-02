"""Offline publication checks including an isolated dossier vocabulary test."""

from collections import Counter
from hashlib import sha256
import gzip, json, re, shutil, statistics, tempfile
from pathlib import Path
from snowrecon_b71_r26_page import P, render
from snowrecon_dossiers import OUT, SOURCES, honshu20
from check_snowrecon_privacy import check_dossiers


def load(p):
    return json.loads(Path(p).read_bytes())


def check():
    html = P.with_suffix(".html").read_text()
    z = load(P)
    assert html == render(z)
    for p in [*P.parent.glob("snowrecon_b71_r26*"), OUT / "b71_r26.json"]:
        if p.name.endswith(".bin.gz"):
            continue
        assert not re.search(
            r"所有者|氏名|住所|登記名義|代表者|owner|mailing_address|proprietor|KEYCODE|/Users/|/tmp/|¥|data:image",
            (gzip.decompress(p.read_bytes()).decode() if p.suffix == ".gz" else p.read_text()),
            re.I,
        )
    import numpy as np
    from snowrecon_snowline import verdict

    scope = load("scripts/snowrecon_b71_r26_scope.json")
    assert scope == z["scope"] and not scope["roadOnly"]
    for path, h in scope["pins"].items():
        assert sha256(Path(path).read_bytes()).hexdigest() == h
    north = [a for a in scope["archives"] if a["north"]]
    assert len(north) == 23 and all(a["status"] == "absent" for a in north)
    assert z["restore"] == "not run: gate closed"
    for name, h in z["pins"].items():
        assert sha256((P.parent / name).read_bytes()).hexdigest() == h

    def product(name):
        return json.load(gzip.open(P.parent / f"snowrecon_b71_r26_{name}.json.gz"))

    atlas = product("atlas")["towns"]
    assert len(atlas) == 152 and not atlas["03201"]["passing"]
    assert sum(k.startswith(("02", "03", "05")) for k in atlas) == 98
    for k, t in atlas.items():
        assert not k.startswith("01")
        ha = Counter()
        for cm, area, decision in t["cells"].values():
            assert area > 0 and decision == (verdict(cm, 172, 10.709340522994108) or "unknown")
            ha[decision] += area
        assert ha == t["ha"] and abs(sum(ha.values()) - t["totalHa"]) < 1e-6
        assert t["passing"] == sum(r[2] == "pass" for r in t["cells"].values())
        assert z["atlas"][k] == {u: v for u, v in t.items() if u != "cells"}
    c = product("census")
    q = c["queue"]
    rows = product("search")
    assert set(q) == set(rows) and len(q) == 3482 and len(c["excluded"]) == 445
    assert sum(t["added"] for t in c["towns"].values()) == len(q) + len(c["excluded"])
    assert sum(t["inherited"] for t in c["towns"].values()) == 1447872
    assert len(c["towns"]["15226"]["seeds"]) == 136
    prior = load(P.with_name("snowrecon_b71_r25.json"))
    assert all(z[k] == prior[k] for k in ["newSites", "sites", "peaks", "neighbours"])
    assert len(z["neighbours"]) == 25
    assert z["overlap"]["intersection"] == 0 and len(z["roads"]) <= 60 and len(z["dem"]) <= 600
    receipts = z["freeze"]["history"]["26"]
    assert len(receipts) == len({r["url"] for r in receipts}) == 15
    assert (
        sum(x.get("bytes", 0) for x in receipts)
        + sum(x.get("size", 0) for x in [*z["roads"].values(), *z["dem"].values()])
        < 2**30
    )
    assert "16/58056/25465" not in z["roads"]
    assert "frozen 2027-01-02" in z["freeze"]["verdict"]
    for x, d in zip(z["newSites"].values(), [182.45907309509911, 182.23878164261043]):
        t = x["trial"]
        assert (t["median"], t["p25"], t["votes"], t["base"]["cm"]) == (
            260.9057488222823,
            259.8929373232903,
            16,
            314,
        )
        assert x["native"]["peak"] == 34.48537480366665 and x["endGap"] == 0
        assert x["road"]["exact"] and x["road"]["m"] == d
    raw = P.with_name("snowrecon_b71_r24_groups.bin.gz").read_bytes()
    assert sha256(raw).hexdigest() == c["parent"]
    old = np.frombuffer(gzip.decompress(raw), dtype="5u2,V32,u1")
    hashes = {bytes.fromhex(x["shape"]) for x in q.values()}
    assert len(hashes) == len(q) and not any(h.tobytes() in hashes for h in old["f1"])
    counts = Counter()
    ranking = []
    for j, r in rows.items():
        x = q[j]
        assert (
            x["k"] == r["k"] == "15226"
            and 1 <= len(x["group"]) <= 5
            and r["roles"] == ["none"] * len(x["group"])
        )
        assert not r.get("unavailable") and not r.get("voidPixels")
        reason = r["reason"]
        counts[reason] += 1
        if reason != "pitch":
            limit, field = {
                "inset span": (300, "span"),
                "native relief ceiling": (140, "relief"),
                "length": (300, "actual"),
                "clearance": (10, "actual"),
            }[reason]
            assert limit - r[field] == r["margin"] > 0
        if reason in ["pitch", "clearance", "length"]:
            ranking.append((["pitch", "clearance", "length"].index(reason), r["margin"], x["shape"], j))
    assert counts == z["counts"] and counts["pitch"] == 3
    assert [x["row"] for x in z["frontier"][:20]] == [t[-1] for t in sorted(ranking)[:20]]
    assert [x["shape"] for x in z["frontier"][20:]] == scope["bounds"]
    for i, x in enumerate(z["frontier"]):
        assert x["road"]["missing"] and not x["road"]["exact"] and "m" not in x["road"]
        assert x["road"]["lower"] <= x["known"] <= 1000 and len(x["travel"]) == 7
        if i < 20:
            assert x["margin"] == rows[x["row"]]["margin"] and x["shape"] == q[x["row"]]["shape"]
        else:
            assert x["known"] <= x["previousUpperM"] and "16/58056/25465" in x["road"]["missing"]
    name = "b71_r26"
    file = OUT / (name + ".json")
    with tempfile.TemporaryDirectory() as root:
        shutil.copyfile(file, Path(root) / file.name)
        check_dossiers(directory=Path(root))
    assert load(file) == honshu20(SOURCES[name]) and load(OUT / "reports.json")[name] == name
    targets = load(OUT / "targets.json")["targets"]
    for r in load(file):
        uid = "D-b71_r26-" + r["id"]
        assert (
            targets[uid] == "dossier-b71_r26"
            and "index.html?plot=" + uid + "#snowrecon-dossier-b71_r26" in html
        )
    print("Honshu 26 census, 3482 searches, pair, road proofs, links and privacy OK")


if __name__ == "__main__":
    check()
