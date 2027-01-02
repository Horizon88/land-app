"""Offline publication checks including an isolated dossier vocabulary test."""

from collections import Counter
from hashlib import sha256
import gzip, json, re, shutil, statistics, tempfile
from pathlib import Path
from snowrecon_b71_r24_page import P, render
from snowrecon_dossiers import OUT, SOURCES, honshu20
from check_snowrecon_privacy import check_dossiers


def load(p):
    return json.loads(Path(p).read_bytes())


def check():
    html = P.with_suffix(".html").read_text()
    z = load(P)
    assert html == render(z)
    for p in [*P.parent.glob("snowrecon_b71_r24*"), OUT / "b71_r24.json"]:
        if p.name.endswith(".bin.gz"):
            continue
        assert not re.search(
            r"所有者|氏名|住所|登記名義|代表者|owner|mailing_address|proprietor|KEYCODE|/Users/|/tmp/|¥|data:image",
            (gzip.decompress(p.read_bytes()).decode() if p.suffix == ".gz" else p.read_text()),
            re.I,
        )
    import numpy as np

    def packed(s):
        return gzip.decompress(P.with_name(P.stem + "_" + s + ".gz").read_bytes())

    for name, h in z["pins"].items():
        assert sha256((P.parent / name).read_bytes()).hexdigest() == h
    c = json.loads(packed("census.json"))
    assert len(c["towns"]) == 23 and all(not k.startswith("01") for k in c["towns"])
    assert all(r["intersection"] == 0 and r["keys"] for r in c["overlap"].values())
    a = np.frombuffer(packed("groups.bin"), dtype="5u2,V32,u1")
    b = np.frombuffer(packed("ledger.bin"), dtype="u1")
    assert len(a) == len(b) == 1449723 and np.all((a["f2"] == 0) == (b > 0))
    assert np.bincount(b).tolist() == list(z["bounds"].values())
    assert np.all(a["f0"][:, 0] > 0)
    for k, t in c["towns"].items():
        block = a[t["start"] : t["start"] + sum(t["counts"])]
        assert np.bincount(block["f2"], minlength=4).tolist() == t["counts"]
        assert t["whole"] == len(t["ids"]) + sum(t["flags"].values())
        if len(block):
            assert block["f0"].max() <= len(t["ids"])
        assert sum(x[1] for x in t["cells"].values() if x[2] == "pass") == t["hectares"]
    rows = json.loads(packed("search.json"))
    assert len(rows) == 60000 and {i for i, r in rows} == set(np.flatnonzero(b == 8))
    assert all(r["roles"] == [0] * np.count_nonzero(a[i]["f0"]) for i, r in rows)
    assert Counter(r["reason"] for i, r in rows) == z["results"] and "fit" not in z["results"]
    assert min(r["margin"] for _, r in rows if r["reason"] == "gain") == 14.1001314564121
    assert max(r["actual"] for _, r in rows if r["reason"] == "clearance") == 9.745055556216908
    rank = sorted(
        (r["margin"] / (30 if r["reason"] == "pitch" else 8), a[i]["f1"].tobytes().hex(), i)
        for i, r in rows
        if r["reason"] in ("pitch", "cross")
    )
    assert [x["row"] for x in z["frontier"]] == [j for _, _, j in rank[:20]]
    for x, (_, h, i) in zip(z["frontier"], rank):
        assert x["shape"] == h and len(x["travel"]) == 7 and x["known"] <= 1000
        assert x["attempt"]["reason"] == x["reason"] and set(x["group"]) == set(x["roles"])
    assert len(z["neighbours"]) == 25 and len(z["sources"]) <= 15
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
        assert x["outside"] == x["endGap"] == x["upperCat"]["fullOutside"] == 0
        assert all(w["descent"] > 0 for w in x["roles"].values())
        assert len(x["travel"]) == 7 and not x["hits"]
        assert all(
            not a["void"] and not a["edge"] and a["open"]["releaseM2"] <= a["raw"]["releaseM2"]
            for a in x["flow"]["segments"].values()
        )
    name = "b71_r24"
    file = OUT / (name + ".json")
    with tempfile.TemporaryDirectory() as root:
        shutil.copyfile(file, Path(root) / file.name)
        check_dossiers(directory=Path(root))
    assert load(file) == honshu20(SOURCES[name]) and load(OUT / "reports.json")[name] == name
    targets = load(OUT / "targets.json")["targets"]
    for r in load(file):
        uid = "D-b71_r24-" + r["id"]
        assert (
            targets[uid] == "dossier-b71_r24"
            and "index.html?plot=" + uid + "#snowrecon-dossier-b71_r24" in html
        )
    print("Honshu 24 census, 60000 searches, pair, road proofs, links and privacy OK")


if __name__ == "__main__":
    check()
