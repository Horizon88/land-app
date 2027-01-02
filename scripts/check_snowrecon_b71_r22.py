"""Offline publication checks including an isolated dossier vocabulary test."""

from collections import Counter
from hashlib import sha256
import json, re, shutil, tempfile
from pathlib import Path
from snowrecon_b71_r22_page import P, render
from snowrecon_dossiers import OUT, SOURCES, honshu20
from check_snowrecon_privacy import check_dossiers


def load(p):
    return json.loads(Path(p).read_bytes())


def check():
    stamp = sha256()
    for p in [P.with_suffix(".html"), P]:
        stamp.update(p.read_bytes())
    assert stamp.hexdigest() == "94c8feab025e682ad6a2ff1f7eae15fc955ebdccade1ec52f231db3a0e70b639"
    html = P.with_suffix(".html").read_text()
    z = load(P)
    assert html == render(z)
    for p in [*P.parent.glob("snowrecon_b71_r22*"), OUT / "b71_r22.json"]:
        assert not re.search(
            r"所有者|氏名|住所|登記名義|代表者|owner|mailing_address|proprietor|KEYCODE|/Users/|/tmp/|¥|data:image",
            p.read_text(),
            re.I,
        )
    inv = load("docs/snowrecon_b71_r22_inventory.json")
    assert inv["added"] == inv["restoreRequests"] == 0
    assert Counter(x["status"] for x in inv["pins"]) == {"absent": 39, "preserved": 23}
    for r in inv["pins"]:
        assert (
            not r["name"].startswith("01")
            and r["manifests"]
            and re.fullmatch("[0-9a-f]{64}", r["sha256"])
        )
        if r["status"] == "preserved":
            assert r["verifiedBytes"] > 0 and r["size"] in (None, r["verifiedBytes"])
    c = load("docs/snowrecon_b71_r22_census.json")
    allsets = {}
    for k, t in c["towns"].items():
        assert k in ("20486", "21203", "03201", "15226", "06322", "15225", "02321")
        assert (
            sha256(Path("docs/snowrecon_b71_r12_" + k + ".json.gz").read_bytes()).hexdigest()
            == t["ledger"]
        )
        layer = {(int(i),) for i, r in t["lots"].items() if r["road"] is not None and r["road"] <= 1000}
        expected = set()
        for _ in range(5):
            expected.update(layer)
            layer = {
                tuple(sorted((*g, j)))
                for g in layer
                for i in g
                for j in t["edges"][str(i)]
                if j not in g
            }
        assert expected == {tuple(g) for g, h in t["sets"]}
        for g, h in t["sets"]:
            assert h not in allsets and 1 <= len(g) <= 5
            allsets[h] = g
    assert len(allsets) == 2625 and len(c["prior"]) == 304
    assert set(allsets) - set(c["prior"]) == z["results"].keys()
    assert Counter(r["outcome"] for r in z["results"].values()) == z["counts"]
    assert sum(z["counts"].values()) == 2321 and z["counts"]["unknown nearest road"] == 33
    assert (
        z["scope"]["intersection"] == 0
        and z["scope"]["sha256"] == "aba4d69fa7082b211824f40cf744cae8278a0a61e8c8ff53ba51994b8f4cdb73"
    )
    assert z["sites"] == load("docs/snowrecon_b71_r21.json")["sites"]
    assert z["control"]["proof"]["m"] == 473.78633930745355
    assert z["fits"].keys() == {h for h, r in z["results"].items() if r["reason"] == "fit"}
    assert len(z["fits"]) == 34
    for h, d in z["fits"].items():
        assert len(d["votes"]) == len(d["lines"]) == 1
        a = d["votes"][0]
        assert a["base"]["live"] == "pass" and a["road"]["needed"] == "16/58096/25432"
        assert not a["road"]["exact"] and z["results"][h]["upper"] <= 1000
        if a["status"] == "road pending":
            assert {77706, 215897} <= set(allsets[h])
    for row in z["pair"]:
        a = row["returnTrial"]
        assert (
            row["id"] in c["prior"]
            and a["votes"] == 16
            and a["median"] == 260.9057488222823
            and a["p25"] == 259.8929373232903
        )
        assert len(row["travel"]) == 7 and row["upper"] < 301
    assert all(x["returnTrial"]["median"] == 118.7555392968884 for x in z["shrink"])
    ctx = z["context"]
    pair = {c["towns"]["15225"]["lots"][i]["hash"] for i in ["77706", "215897"]}
    assert len(set(ctx["adj"]["77706"] + ctx["adj"]["215897"]) - pair) == 25
    for h in pair:
        x = ctx["plots"][h]
        assert not x["inside"] and not x["buildings"][0]
        for d in x["land"]["clips"].values():
            assert d["accepted"] == (max(d["depth_m"], d["width_m"]) <= 5)
    assert len(z["frontier"]) == 20
    for r in z["frontier"]:
        assert r["shape"] in z["results"] and len(r["travel"]) == 7 and r["known"] <= 1000
        assert r["attempt"]["reason"] == r["reason"] and r["margin"] > 0
    assert len(z["sources"]) == len({x["url"] for x in z["sources"]}) <= 40
    assert all(x["free"] >= 6 * 2**30 and "geospatial.jp" not in x["url"] for x in z["sources"])
    assert sum(x["bytes"] for x in z["sources"]) < 2**30
    name = "b71_r22"
    file = OUT / (name + ".json")
    with tempfile.TemporaryDirectory() as root:
        shutil.copyfile(file, Path(root) / file.name)
        check_dossiers(directory=Path(root))
    assert load(file) == honshu20(SOURCES[name]) and load(OUT / "reports.json")[name] == name
    targets = load(OUT / "targets.json")["targets"]
    for r in load(file):
        uid = "D-b71_r22-" + r["id"]
        assert (
            targets[uid] == "dossier-b71_r22"
            and "index.html?plot=" + uid + "#snowrecon-dossier-b71_r22" in html
        )
    print("Honshu 22 census, 2321 outcomes, 34 returns, 20 replays, sources, links and privacy OK")


if __name__ == "__main__":
    check()
