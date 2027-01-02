"""Portable offline checks. --graph recompiles the exact connected-set enumerator."""

import sys, hashlib, json, zlib, base64, gzip, re, tempfile, shutil, subprocess, statistics
from collections import Counter
from pathlib import Path
from snowrecon_r172 import data, inp, DOC
from snowrecon_stale import changes
from snowrecon_dossiers import navigation, OUT
from check_snowrecon_privacy import check_dossiers, check_r174


def unpack(d):
    return zlib.decompress(base64.b64decode(d["state"]))


def graph(q):
    with tempfile.TemporaryDirectory() as path:
        exe = Path(path) / "sets"
        subprocess.run(
            ["c++", "-O3", "-std=c++17", "scripts/snowrecon_r167_sets.cpp", "-o", exe],
            check=True,
        )
        seeds = set(q["seeds"])
        txt = "".join(
            " ".join(map(str, [int(i in seeds), *row])) + "\n"
            for i, row in enumerate(q["adj"])
        )
        raw = subprocess.check_output([exe], input=txt.encode())
        assert (
            len(raw) == 10 * q["total"]
            and hashlib.sha256(raw).hexdigest() == q["tupleSHA"]
        )


def validate(x):
    assert len(x["members"]) in range(1, 6) and len(x["travel"]) == 7
    l = x["line"]
    c = x["crb"]
    s = x["snow"]
    assert l["road"] <= 1000 and l["gain"] >= 80 and 300 <= l["length"] <= 1200
    assert (
        x["area"] >= 30000 and l["clearance"] >= 10 - 1e-7 and 8 <= l["average"] <= 27
    )
    assert l["cross"] <= 8 and 0 <= min(l["pitch"]) <= max(l["pitch"]) <= 30
    assert c["median"] >= 150 and c["p25"] >= 135 and c["votes"] >= 12
    assert x["status"] == "snow hold" and not s["strict"] and s["lapse"] < 159.41
    assert x["point"] == s["point"] and s["live"] == "pass"
    assert all(abs(i - j) < 1e-8 for i, j in zip(x["point"], x["lift"][0]))


def check():
    d = data("r174")
    q = data("r174_census")
    raw = gzip.decompress((DOC / "snowrecon_r174_ledger.json.gz").read_bytes())
    assert not re.search(
        "所有者|氏名|住所|登記名義|代表者|owner|mailing_address|proprietor|KEYCODE",
        raw.decode(),
        re.I,
    )
    p = json.loads(raw)
    assert not d["requests"] and d["restore"] == "not run: gate closed"
    assert (
        not d["scope"]["intersection"]
        and d["scope"]["checked"] == len(q["lots"]) == 14679
    )
    assert len(q["excluded"]) == 5356 and not q["excluded"].keys() & q["lots"].keys()
    assert all(k.startswith("01") for k in q["towns"])
    pins = {(k[:5], h) for k, v in data("r159")["pins"].items() for _, h in v}
    pins.update(
        (v["url"].split("/")[-1][:5], v["sha256"])
        for v in json.loads(Path("scripts/snowrecon_moj2026.json").read_bytes())
    )
    assert all((x["code"], x["pin"]) in pins for x in q["lots"].values())
    assert Counter(x["code"] for x in q["lots"].values()) == q["byTown"]
    assert set(q["ids"]) == {k for k, v in q["lots"].items() if not v["stops"]}
    assert q["seeds"] == [
        i for i, k in enumerate(q["ids"]) if q["lots"][k]["road"] <= 1000
    ]
    a = unpack(q)
    b = unpack(p)
    assert len(a) == len(b) == q["total"] == sum(d["counts"].values()) == 1371845
    assert Counter(q["tags"][i] for i in a) == q["counts"]
    assert all((i == 0) == (j != 0) for i, j in zip(a, b))
    assert a.count(0) == 1076690 and not b.count(7)
    for i, label in enumerate(p["categories"][1:], 1):
        assert b.count(i) == d["counts"].get(label, 0)
    assert len(p["details"]) == d["searches"] == len(p["order"]) == 14990
    assert not d["untestedAtCap"] and d["searches"] <= 60000
    assert d["unavailableTiles"] == sum(x is None for x in p["pins"].values())
    assert {int(k) for k in p["details"]} == {x[0] for x in p["order"]}
    for x in p["ceilings"]:
        assert len(x["drops"]) == 16 and x["median"] == statistics.median(x["drops"])
    nearest = []
    assert (
        sum(len(x.get("stations", [])) for x in p["details"].values())
        == d["stations"]
        == 757
    )
    for k, x in p["details"].items():
        if x.get("witnessOnly"):
            assert "bound" in x and x["best"]["gain"] >= 80
        if p["categories"][b[int(k)]] == "snow hold":
            row = x["stations"][0]
            nearest.append((-row["snow"]["lapse"], row["line"]["road"], int(k)))
        if "bound" in x:
            u = p["ceilings"][x["bound"]]
            assert (
                int(k) in u["sets"] and u["median"] < 145 and x["best"]["road"] <= 1000
            )
        if "stations" in x:
            assert all(
                r["line"]["road"] <= 1000
                and r["status"] not in ("dossier required", "discretion")
                for r in x["stations"]
            )
    assert len(d["rows"]) == 20 and all(x["replayed"] for x in d["rows"][:10])
    assert [x["index"] for x in d["rows"]] == [r[2] for r in sorted(nearest)[:20]]
    for x in d["rows"]:
        validate(x)
        assert all(k in q["ids"] for k in x["members"])
        assert x["crb"] == p["details"][str(x["index"])]["stations"][0]["crb"]
    assert d["controls"] == dict(rusutsu=130.88918684061107, total=6347.2748093493965)
    assert changes(inp.R174) == []
    check_r174()
    with tempfile.TemporaryDirectory() as tmp:
        shutil.copy(OUT / "r174.json", tmp)
        check_dossiers(Path(tmp))
    targets = json.loads((OUT / "targets.json").read_bytes())["targets"]
    entries = json.loads((OUT / "r174.json").read_bytes())
    assert [x["plot"] for x in entries] == [x["id"] for x in d["rows"]]
    assert all(targets[x["plot"]] == "r174" for x in entries)
    assert json.loads((OUT / "reports.json").read_bytes())["r174"] == "r174"
    page = DOC / "snowrecon_r174.html"
    assert page.read_text() == navigation(page, page.read_text())
    if "--graph" in sys.argv:
        graph(q)


if __name__ == "__main__":
    check()
    print("Run 174 graph, outcomes, controls, dossier and privacy checks passed")
