"""Prove the Run 177 partition against immutable Run 176 indices."""

import json, sys, shutil, tempfile, subprocess, hashlib, struct
from pathlib import Path
from collections import Counter, defaultdict
import numpy as np
from snowrecon_r177_plan import read, build
from snowrecon_r172 import data, DOC, inp
from snowrecon_stale import changes
from snowrecon_dossiers import navigation, OUT
from check_snowrecon_privacy import check_r177, check_dossiers


def validate(d, p):
    assert d["restore"] == "not run: gate closed" and not any(
        d[k]
        for k in (
            "archiveRequests",
            "roadRequests",
            "untestedAtBudget",
            "passes",
            "roadReviews",
        )
    )
    assert d["scope"]["intersection"] == 0
    assert len(d["log"]) == len(p["queue"]) == 359
    assert sum(x["bytes"] for x in d["log"]) == d["downloadBytes"] == 24125135 < 2**30
    for i, (r, w) in enumerate(zip(d["log"], p["queue"])):
        assert r["key"] == w["key"] and r["batch"] == w["batch"] == 1 + i // 100
        assert (
            r["http"] == 200 and r["match"] and r["sha256"] == p["inventory"][r["key"]]
        )
        assert (
            r["status"] == ("complete" if r["pixels"] == 65536 else "partial")
            and 0 < r["pixels"] <= 65536
        )
    assert len(d["rows"]) == 20
    for i, x in enumerate(d["rows"]):
        assert x["replayed"] == (i < 10)
        assert x["id"] == "R177-" + str(x["index"]) and len(x["travel"]) == 7
        assert len(x["roles"]) == len(x["members"]) <= 5 and set(x["roles"]) <= {
            "route",
            "none",
        }
        assert (
            x["useful"] == [k for k, r in zip(x["members"], x["roles"]) if r == "route"]
            and 1 <= len(x["useful"]) <= 3
        )
        assert (
            x["point"] == x["snow"]["point"] and x["line"]["road"] == x["road"] <= 1000
        )
        assert x["limit"] == 150 and x["margin"] == 150 - x["actual"] > 0
        assert np.median(x["drops"]) == x["crb"]["median"] <= x["actual"]
        if i < 12:
            assert (
                x["status"] == "vertical and snow"
                and x["snow"]["lapse"] < 159.41
                and not x["snow"]["strict"]
                and x["actual"] == 145.0954986079745
            )
        else:
            assert x["status"] == "return ceiling" and x["actual"] < 145


def graph(q, plan, p, l, d):
    with tempfile.TemporaryDirectory() as tmp:
        exe = Path(tmp) / "sets"
        subprocess.run(
            ["c++", "-O3", "-std=c++17", "scripts/snowrecon_r167_sets.cpp", "-o", exe],
            check=True,
        )
        seeds = set(q["seeds"])
        text = "".join(
            " ".join(map(str, [int(i in seeds), *row])) + "\n"
            for i, row in enumerate(q["adj"])
        )
        raw = subprocess.check_output([exe], input=text.encode())
    assert hashlib.sha256(raw).hexdigest() == q["tupleSHA"] == plan["tupleSHA"]
    assert build(raw) == p
    bands = defaultdict(Counter)
    partial = {x["key"] for x in d["log"] if x["status"] == "partial"}
    for k, v in l["results"].items():
        ids = [str(i - 1) for i in struct.unpack_from("<5H", raw, 10 * int(k)) if i]
        assert 1 <= len(ids) <= 5
        bands[str(min(plan["bands"][i] for i in ids))][v["status"]] += 1
        assert (v["status"] == "partial") == any(
            partial.intersection(plan["keys"][i]) for i in ids
        )
        ns = [l["native"][i] for i in ids]
        if v["status"] != "partial":
            assert (v["status"] == "native gaps") == any(
                x["haloVoid"] or "lo" not in x for x in ns
            )
        if v["status"] not in ("partial", "native gaps"):
            assert v["relief"] == max(x["hi"] for x in ns) - min(x["lo"] for x in ns)
    assert bands == d["bands"]
    for x in d["rows"]:
        assert x["members"] == [
            q["ids"][i - 1]
            for i in struct.unpack_from("<5H", raw, 10 * x["index"])
            if i
        ]


def check():
    d = data("r177")
    p = read("r177_plan")
    l = read("r177_ledger")
    validate(d, p)
    q = data("r174_census")
    assert all(k.startswith("01") for k in q["towns"])
    previous = read("r176_ledger")
    jobs = {str(j) for j, s, *_ in previous["bounds"] if s == "missing pins"}
    gaps = {k for k, v in previous["gaps"].items() if v["outcome"] == "native gaps"}
    assert len(jobs) == 79290 and len(gaps) == 358 and gaps == set(l["gaps"])
    assert set(l["results"]) == jobs | gaps and len(l["results"]) == 79648
    assert data("r176")["rows"][20]["actual"] == 299.78705827117017
    for v in l["gaps"].values():
        assert (
            not v["validLines"]
            and v["share"] == (v["inside"] - v["void"]) / v["inside"]
        )
    ceilings = {}
    for c in l["ceilings"] + l["heldCeil"]:
        assert (
            len(c["drops"]) == 16
            and np.median(c["drops"]) == c["median"]
            and np.percentile(c["drops"], 25) == c["p25"]
        )
        for j in c["sets"]:
            assert str(j) not in ceilings
            ceilings[str(j)] = c
    counts = Counter()
    for k, v in l["results"].items():
        s = v["status"]
        counts[s] += 1
        if s in ("native gaps", "partial"):
            assert k not in l["trials"]
            assert (s == "native gaps") == (k in gaps or k in l["inherited"])
            continue
        assert v["margin"] == abs(v["actual"] - v["limit"]) > 0
        if s == "relief":
            assert v["actual"] == v["relief"] < 140 == v["limit"]
            continue
        t = l["trials"][k]
        if not t["lines"]:
            assert s == "lift " + t["stage"] and v["margin"] == t["margin"]
            if s == "lift corridor":
                assert ceilings[k]["median"] < 145
            continue
        assert t["best"]["road"] <= 1000 and t["snow"]["mesh"]["G02-12"] >= 159.41
        if s == "return ceiling":
            assert v["actual"] == ceilings[k]["median"] < 145
        else:
            assert s == "vertical and snow" and len(v["stations"]) == t["lines"] == 1
            assert not v["stations"][0]["snow"]["strict"]
    assert (
        counts == d["counts"]
        and d["unresolved"] == counts["native gaps"] + counts["partial"] == 52061
    )
    assert sum(d["pool"].values()) == q["total"] == 1371845
    assert changes(inp.R177) == []
    check_r177()
    with tempfile.TemporaryDirectory() as tmp:
        shutil.copy(OUT / "r177.json", tmp)
        check_dossiers(Path(tmp))
    entries = json.loads((OUT / "r177.json").read_bytes())
    targets = json.loads((OUT / "targets.json").read_bytes())["targets"]
    assert [x["plot"] for x in entries] == [x["id"] for x in d["rows"]]
    assert all(targets[x["plot"]] == "r177" for x in entries)
    assert json.loads((OUT / "reports.json").read_bytes())["r177"] == "r177"
    page = DOC / "snowrecon_r177.html"
    assert page.read_text() == navigation(page, page.read_text())
    if "--graph" in sys.argv:
        graph(q, read("r176_plan"), p, l, d)


if __name__ == "__main__":
    check()
    print("Run 177 graph partition, receipts, bounds, navigation and privacy OK")
