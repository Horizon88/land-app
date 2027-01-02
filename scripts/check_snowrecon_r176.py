"""Check all Run 176 tuple dispositions and the GSI receipt boundary."""

import json, gzip, sys, shutil, tempfile, struct, subprocess, hashlib
from pathlib import Path
from collections import Counter, defaultdict
from check_snowrecon_r174 import unpack
from snowrecon_r172 import data, DOC, inp
from snowrecon_stale import changes
from snowrecon_dossiers import navigation, OUT
from check_snowrecon_privacy import check_r176, check_dossiers


def read(key):
    return json.load(gzip.open(DOC / f"snowrecon_{key}.json.gz"))


def validate(d, plan):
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
    assert plan["intersection"] == 0
    assert len(d["log"]) == len(plan["queue"]) == 45
    assert sum(r["bytes"] for r in d["log"]) == d["downloadBytes"] == 3227807 < 2**30
    assert len({x["key"] for x in d["log"]}) == 45
    for r, w in zip(d["log"], plan["queue"]):
        assert (
            r["key"] == w["key"] and r["batch"] == w["batch"] == 1 and not w["complete"]
        )
        assert (
            plan["inventory"][r["key"]]["status"] == "never requested"
            and r["http"] == 200
        )
        assert 0 < r["pixels"] <= 65536 and (r["status"] == "complete") == (
            r["pixels"] == 65536
        )
        assert len(r["sha256"]) == 64
    assert len(d["rows"]) == 40
    for n, x in enumerate(d["rows"]):
        assert len(x["members"]) == len(x["roles"]) in range(1, 6)
        assert x["point"] == x["snow"]["point"] and len(x["travel"]) == 7
        assert (
            x["id"] == "R176-" + str(x["index"])
            and x["margin"] == abs(x["actual"] - x["limit"]) > 0
        )
        if n < 20:
            assert (
                x["status"] == "unresolved native gaps"
                and x["line"]["road"] == x["road"] <= 1000
            )
            assert x["replayed"] == (n < 10) and x["line"]["excess"] == x["margin"]
        else:
            assert (
                x["status"] == "inset span fail"
                and x["line"] is None
                and x["limit"] == 300 > x["actual"]
            )
            assert set(x["roles"]) == {"none"}


def graph(q, plan, ledger, d):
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
    needs = {
        int(i): {
            k
            for k in keys
            if "history" in plan["inventory"][k]
            and plan["inventory"][k]["status"] != "never requested"
        }
        for i, keys in plan["keys"].items()
    }
    assert len(set().union(*needs.values())) == 366
    outcome = {j: s for j, s, *_ in ledger["bounds"]}
    outcome.update({int(j): x["outcome"] for j, x in ledger["gaps"].items()})
    bands = defaultdict(Counter)
    pending = Counter()
    alone = Counter()
    for j, s in outcome.items():
        group = [v - 1 for v in struct.unpack_from("<5H", raw, j * 10) if v]
        bands[str(min(plan["bands"][str(i)] for i in group))][s] += 1
        missing = set().union(*(needs[i] for i in group))
        assert bool(missing) == (str(j) not in ledger["gaps"])
        if s == "missing pins":
            pending.update(missing)
            if len(missing) == 1:
                alone.update(missing)
    assert bands == d["bands"]
    assert pending == {r["key"]: r["sets"] for r in ledger["pending"]}
    assert all(alone[r["key"]] == r["alone"] for r in ledger["pending"])
    for x in d["rows"]:
        assert x["members"] == [
            q["ids"][v - 1]
            for v in struct.unpack_from("<5H", raw, x["index"] * 10)
            if v
        ]


def check():
    d = data("r176")
    p = read("r176_plan")
    l = read("r176_ledger")
    validate(d, p)
    q = data("r174_census")
    s = unpack(read("r174_ledger"))
    assert len(l["bounds"]) == len({j for j, *_ in l["bounds"]}) == s.count(4) == 251045
    assert len(l["gaps"]) == s.count(5) == 407 and l["defaultRole"] == "none"
    counts = Counter()
    for j, label, v, margin in l["bounds"]:
        assert s[j] == 4
        if label == "missing pins":
            assert v >= 300 and margin is None
        else:
            assert margin == {"inset": 300, "union area": 30000}[label] - v > 0
        counts[label] += 1
    for j, x in l["gaps"].items():
        assert s[int(j)] == 5 and not x.get("validLines")
        assert x["outcome"] == ("inset" if x["stage"] == "inset" else "native gaps")
        counts[x["outcome"]] += 1
    assert counts == d["counts"] and sum(counts.values()) == 251452
    assert [x["index"] for x in d["rows"]] == [
        j
        for v, j in sorted(
            (x["margin"], int(j)) for j, x in l["gaps"].items() if x.get("closest")
        )[:20]
        + sorted((m, j) for j, k, v, m in l["bounds"] if k == "inset")[:20]
    ]
    assert all(q["lots"][k]["code"].startswith("01") for k in q["ids"])
    x = data("r174")["rows"][0]
    assert [
        x["line"]["road"],
        x["crb"]["median"],
        x["crb"]["p25"],
        x["snow"]["lapse"],
    ] == [750.912953656729, 152.12516045226025, 151.57208760797033, 138.41584144835684]
    w = data("r175")
    assert w["cells"][w["rows"][-1]["high"]]["mesh"]["G02-12"] == 145
    assert changes(inp.R176) == []
    check_r176()
    with tempfile.TemporaryDirectory() as tmp:
        shutil.copy(OUT / "r176.json", tmp)
        check_dossiers(Path(tmp))
    entries = json.loads((OUT / "r176.json").read_bytes())
    targets = json.loads((OUT / "targets.json").read_bytes())["targets"]
    assert [x["plot"] for x in entries] == [x["id"] for x in d["rows"]]
    assert all(targets[x["plot"]] == "r176" for x in entries)
    assert json.loads((OUT / "reports.json").read_bytes())["r176"] == "r176"
    page = DOC / "snowrecon_r176.html"
    assert page.read_text() == navigation(page, page.read_text())
    if "--graph" in sys.argv:
        graph(q, p, l, d)


if __name__ == "__main__":
    check()
    print("Run 176 dispositions, controls, navigation and privacy passed")
