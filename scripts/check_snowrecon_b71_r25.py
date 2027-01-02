"""Offline publication checks including an isolated dossier vocabulary test."""

from collections import Counter
from hashlib import sha256
import gzip, json, re, shutil, statistics, tempfile
from pathlib import Path
from snowrecon_b71_r25_page import P, render
from snowrecon_dossiers import OUT, SOURCES, honshu20
from check_snowrecon_privacy import check_dossiers


def load(p):
    return json.loads(Path(p).read_bytes())


def check():
    html = P.with_suffix(".html").read_text()
    z = load(P)
    assert html == render(z)
    for p in [*P.parent.glob("snowrecon_b71_r25*"), OUT / "b71_r25.json"]:
        if p.name.endswith(".bin.gz"):
            continue
        assert not re.search(
            r"所有者|氏名|住所|登記名義|代表者|owner|mailing_address|proprietor|KEYCODE|/Users/|/tmp/|¥|data:image",
            (gzip.decompress(p.read_bytes()).decode() if p.suffix == ".gz" else p.read_text()),
            re.I,
        )
    import numpy as np

    prior = load(P.with_name("snowrecon_b71_r24.json"))
    assert z["sites"] == prior["sites"] and z["peaks"] == prior["peaks"]
    assert z["overlap"]["intersection"] == 0 and len(z["roads"]) <= 30 and len(z["dem"]) <= 600
    assert (
        sum(x.get("bytes", 0) for x in z["sources"])
        + sum(x.get("size", 0) for x in [*z["roads"].values(), *z["dem"].values()])
        < 2**30
    )
    path = P.with_name(P.stem + "_search.json.gz")
    assert sha256(path.read_bytes()).hexdigest() == z["ledger"]
    rows = json.load(gzip.open(path))
    root = P.parent / "snowrecon_b71_r24"
    c = json.load(gzip.open(str(root) + "_census.json.gz"))
    a = np.frombuffer(
        gzip.decompress(Path(str(root) + "_groups.bin.gz").read_bytes()), dtype="5u2,V32,u1"
    )
    status = np.frombuffer(gzip.decompress(Path(str(root) + "_ledger.bin.gz").read_bytes()), dtype="u1")
    t = c["towns"]["15225"]
    idx = np.flatnonzero(status == 7)
    mask = (idx >= t["start"]) & (idx < t["start"] + sum(t["counts"]))
    assert mask.sum() == z["excluded"] == 859064
    assert (
        not any(z["untested"].values())
        and {int(j) for j in rows} == set(idx[~mask])
        and len(rows) == 3702
    )
    assert len(set(x["shape"] for x in rows.values())) == len(rows)
    for j, x in rows.items():
        i = int(j)
        assert x["k"] in ("15226", "20583")
        town = c["towns"][x["k"]]
        assert town["start"] <= i < town["start"] + sum(town["counts"])
        assert x["shape"] == a[i]["f1"].tobytes().hex() and not a[i]["f2"]
        assert x["group"] == [town["ids"][j - 1] for j in a[i]["f0"] if j]
        assert x["roles"] == ["none"] * len(x["group"]) and 1 <= len(x["group"]) <= 5
        r = x["outcome"]
        assert r["reason"] != "fit" and not r.get("unavailable") and not r.get("voidPixels")
        if r["reason"] == "gain":
            assert r["margin"] > 5
    for k, n in (("15226", 3616), ("20583", 86)):
        results = {i: x["outcome"] for i, x in rows.items() if x["k"] == k}
        assert len(results) == n and Counter(r["reason"] for r in results.values()) == z["counts"][k]
        rank = sorted(
            (r["margin"] / (30 if r["reason"] == "pitch" else 8), rows[i]["shape"], i)
            for i, r in results.items()
            if r["reason"] in ("pitch", "cross")
        )
        assert [x["row"] for x in z["frontier"] if x["k"] == k] == [i for _, _, i in rank[:20]]
    for x in z["frontier"]:
        assert x["shape"] == rows[x["row"]]["shape"] and len(x["travel"]) == 7 and x["known"] <= 1000
        assert x["attempt"]["reason"] == x["reason"] and set(x["group"]) == set(x["roles"])
        assert x["road"]["exact"] == (x["k"] == "20583")
    assert z["price"]["status"] == "unknown"
    assert len(z["zone"]) == 10
    for h, x in z["newSites"].items():
        assert x["status"].startswith("survey pass, pre-report items open")
        assert x["gate"] == prior["newSites"][h]["route"]["gate"]
        assert x["roles"]["77706"]["descent"] == 557.7260338726453
        assert x["upperCat"]["cat_route_km"] == 0.779 and x["upperCat"]["max_grade"] == 24.95
        assert x["native"]["peak"] == 34.48537480366665 and not x["native"]["void"]
        assert all(t["peak"] <= 24.95 and not t["void"] for t in x["snaps"])
    assert len(z["neighbours"]) == 25 and len(z["sources"]) <= 25
    assert z["control"]["proof"]["m"] == 473.78633930745355
    assert len(z["newSites"]) == 2
    for x, d in zip(z["newSites"].values(), [182.45907309509911, 182.23878164261043]):
        t = x["trial"]
        assert [t["median"], t["p25"], t["votes"], t["base"]["cm"], x["one"]] == [
            260.9057488222823,
            259.8929373232903,
            16,
            314,
            118.7555392968884,
        ]
        assert x["road"]["exact"] and x["road"]["m"] == d
        assert x["endGap"] == x["upperCat"]["fullOutside"] == 0
        assert all(w["descent"] > 0 for w in x["roles"].values())
        assert len(x["travel"]) == 7 and not x["hits"]
        assert all(
            not a["void"] and not a["edge"] and a["open"]["releaseM2"] <= a["raw"]["releaseM2"]
            for a in x["flow"]["segments"].values()
        )
    name = "b71_r25"
    file = OUT / (name + ".json")
    with tempfile.TemporaryDirectory() as root:
        shutil.copyfile(file, Path(root) / file.name)
        check_dossiers(directory=Path(root))
    assert load(file) == honshu20(SOURCES[name]) and load(OUT / "reports.json")[name] == name
    targets = load(OUT / "targets.json")["targets"]
    for r in load(file):
        uid = "D-b71_r25-" + r["id"]
        assert (
            targets[uid] == "dossier-b71_r25"
            and "index.html?plot=" + uid + "#snowrecon-dossier-b71_r25" in html
        )
    print("Honshu 25 census, 3702 searches, pair, road proofs, links and privacy OK")


if __name__ == "__main__":
    check()
