"""Offline publication checks including an isolated dossier vocabulary test."""

from collections import Counter
from hashlib import sha256
import gzip, json, re, shutil, statistics, tempfile
from pathlib import Path
from snowrecon_b71_r23_page import P, render
from snowrecon_dossiers import OUT, SOURCES, honshu20
from check_snowrecon_privacy import check_dossiers


def load(p):
    return json.loads(Path(p).read_bytes())


def check():
    stamp = sha256()
    for p in [P.with_suffix(".html"), P]:
        stamp.update(p.read_bytes())
    assert stamp.hexdigest() == "eb2b3c390ec2c838722b03ce044cf95d0a96c0f4bd3cc8b92d14f2d409e1f016"
    html = P.with_suffix(".html").read_text()
    z = load(P)
    assert html == render(z)
    for p in [*P.parent.glob("snowrecon_b71_r23*"), OUT / "b71_r23.json"]:
        assert not re.search(
            r"所有者|氏名|住所|登記名義|代表者|owner|mailing_address|proprietor|KEYCODE|/Users/|/tmp/|¥|data:image",
            (gzip.decompress(p.read_bytes()).decode() if p.suffix == ".gz" else p.read_text()),
            re.I,
        )

    path = P.with_name(P.stem + "_census.json.gz")
    assert sha256(path.read_bytes()).hexdigest() == z["census"]
    c = json.load(gzip.open(path))
    assert not c["excluded"] and len(c["lots"]) == 4431
    pins = {x["name"][:5]: x["sha256"] for x in load("docs/snowrecon_b71_r22_inventory.json")["pins"]}
    for x in c["lots"].values():
        assert not x["k"].startswith("01") and x["pin"] == pins[x["k"]] and x["sources"]
    assert len(c["sources"]) == 20 and sum(sum(t.values()) for t in c["sources"].values()) == 9817
    allsets = {}
    counts = Counter()
    for k, t in c["towns"].items():
        assert not k.startswith("01")
        layer = {(i,) for i, d in enumerate(t["dist"]) if d is not None and d <= 1000}
        expected = set()
        for size in range(1, 6):
            expected.update(layer)
            if size < 5:
                layer = {
                    tuple(sorted((*g, a))) for g in layer for i in g for a in t["edges"][i] if a not in g
                }
        assert len(expected) == len(t["sets"]) and expected == {tuple(x[0]) for x in t["sets"]}
        for g, h, s, src in t["sets"]:
            assert 1 <= len(g) <= 5 and h not in allsets
            group = [t["ids"][i] for i in g]
            assert all(not c["lots"][i]["stop"] for i in group)
            assert (s == "previous") == bool(src)
            if s != "previous":
                assert any(c["lots"][i]["hold"] for i in group) == (s == "land hold")
            if h in z["aliases"]:
                assert s == "fresh"
                s = "previous"
            counts[s] += 1
            allsets[h] = (group, s)
    previous = {a["shape"] for a in load("docs/snowrecon_b71_r10_census.json")["order"]}
    assert len(z["aliases"]) == 5
    assert len(previous.intersection(z["aliases"].values())) == 4
    assert all(
        h in Path("docs/snowrecon_b71_r6.json").read_text()
        for h in set(z["aliases"].values()) - previous
    )
    assert counts == {"previous": 10729, "land hold": 236776, "fresh": 10395}
    assert {h for h, (_, s) in allsets.items() if s == "fresh"} == z["results"].keys()
    assert z["scope"] == c["overlap"] and not z["scope"]["intersection"]
    assert z["scope"]["pin"] == "38951cf296a9a2b31d9094ad4fac761f5c3cd5408c2f3658842d1d690179df06"
    assert not z["downloads"] and not z["untested"]
    assert (
        Counter(r["outcome"] for r in z["results"].values())
        == z["counts"]
        == {
            "inset span": 5886,
            "unknown coverage": 23,
            "existing subset": 2076,
            "return ceiling": 1100,
            "lift miss": 1241,
            "return miss": 69,
        }
    )
    byprior = {x["prior"]: z["controls"][h]["group"] for h, x in z["newSites"].items()}
    for h, x in z["newSites"].items():
        v = x["vote"]
        assert (
            1 <= len(byprior[x["prior"]]) <= 3
            and v["votes"] >= 12
            and v["median"] >= 150
            and v["p25"] >= 135
        )
        assert (
            v["base"]["live"] == "pass"
            and v["road"]["exact"]
            and v["road"]["m"] <= 1000
            and len(x["travel"]) == 7
        )
    for h, r in z["results"].items():
        assert r.get("unavailable", 0) == sum(z["dem"][u] is None for u in r.get("keys", []))
        if r["outcome"] == "existing subset":
            assert set(byprior[r["prior"]]) < set(allsets[h][0])
        elif r["outcome"] == "return ceiling":
            assert len(z["upper"][h]) == 16 and statistics.median(z["upper"][h]) == r["ceiling"] < 145
        elif r["outcome"] == "return miss":
            votes = z["exact"][h]["votes"]
            assert len(votes) == r["count"] and max(x["median"] for x in votes) == r["median"] < 145
            assert all(
                len(x["drops"]) == 16 and all(i <= j + 1e-7 for i, j in zip(x["drops"], z["upper"][h]))
                for x in votes
            )
    assert z["sites"] == load("docs/snowrecon_b71_r21.json")["sites"]
    assert z["control"]["proof"]["m"] == 473.78633930745355
    assert len(z["frontier"]) == 20 and sum(r["road"]["exact"] for r in z["frontier"]) == 16
    for r in z["frontier"]:
        assert (
            r["attempt"]["reason"] == r["reason"]
            and r["margin"] > 0
            and r["known"] <= 1000
            and len(r["travel"]) == 7
        )
    name = "b71_r23"
    file = OUT / (name + ".json")
    with tempfile.TemporaryDirectory() as root:
        shutil.copyfile(file, Path(root) / file.name)
        check_dossiers(directory=Path(root))
    assert load(file) == honshu20(SOURCES[name]) and load(OUT / "reports.json")[name] == name
    targets = load(OUT / "targets.json")["targets"]
    for r in load(file):
        uid = "D-b71_r23-" + r["id"]
        assert (
            targets[uid] == "dossier-b71_r23"
            and "index.html?plot=" + uid + "#snowrecon-dossier-b71_r23" in html
        )
    print("Honshu 23 census, 10395 fresh results, shrink, return bounds, links and privacy OK")


if __name__ == "__main__":
    check()
