"""Prove the Run 178 partition against immutable Run 176 indices."""

import json, sys, shutil, tempfile, subprocess, hashlib, struct
from pathlib import Path
from collections import Counter, defaultdict
import numpy as np
from snowrecon_r178_plan import read, build
from snowrecon_r172 import data, DOC, inp
from snowrecon_stale import changes
from snowrecon_dossiers import navigation, OUT
from check_snowrecon_privacy import check_r178, check_dossiers


def validate(d, p):
    assert d["restore"] == "not run: gate closed" and all(
        d[k] == 0
        for k in (
            "archiveRequests",
            "demRequests",
            "roadRequests",
            "downloadBytes",
            "passes",
            "roadReviews",
            "unresolved",
        )
    )
    assert not any(d["untestedAtBudget"].values()) and d["scope"]["intersection"] == 0
    assert len(d["rows"]) == 40 and len(p["pending"]) == 52061
    c = d["control"]
    assert (c["index"], c["key"], c["row"], c["column"]) == (
        265320,
        "17/116764/48106",
        123,
        197,
    )
    assert c["invalidVotes"] == 16 and c["rejected"] == [
        "base",
        "line",
        "corridor",
        "side",
        "track",
    ]
    for i, x in enumerate(d["rows"]):
        assert x["id"] == f"R178-{x['index']}" and x["replayed"] == (i % 20 < 10)
        assert (
            x["point"] == x["snow"]["point"]
            and x["road"] == x["line"]["road"] <= 1000
            and len(x["travel"]) == 7
        )
        assert 1 <= len(x["members"]) == len(x["roles"]) <= 5 and set(x["roles"]) <= {
            "none",
            "route",
        }
        assert (
            x["useful"] == [k for k, r in zip(x["members"], x["roles"]) if r == "route"]
            and len(x["useful"]) <= 3
        )
        assert (
            x["margin"] == abs(x["actual"] - x["limit"]) > 0
            and x["line"]["clearance"] >= 10 - 1e-7
        )
        if i < 20:
            v = x["crb"]
            assert (
                x["status"] == "snow hold"
                and x["limit"] == 159.41 > x["actual"] == x["snow"]["lapse"]
            )
            assert (
                v["votes"] == len(v["drops"]) == 16
                and v["median"] >= 150
                and v["p25"] >= 135
                and x["line"]["gain"] >= 80
            )
        else:
            assert (
                x["status"] == "lift angle miss"
                and x["margin"] == x["line"]["excess"]
                and x["crb"] is None
            )


def graph(q, p, d):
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
    assert hashlib.sha256(raw).hexdigest() == q["tupleSHA"] == p["tupleSHA"]
    assert build(raw) == p
    for x in d["rows"]:
        assert x["members"] == [
            q["ids"][i - 1]
            for i in struct.unpack_from("<5H", raw, 10 * x["index"])
            if i
        ]


def check():
    d = data("r178")
    p = read("r178_plan")
    q = data("r174_census")
    validate(d, p)
    assert all(k.startswith("01") for k in q["towns"])
    assert (
        data("r177")["rows"][0]["margin"] == 4.904501392025509
        and data("r177")["rows"][0]["snow"]["lapse"] < 159.41
    )
    old = read("r177_ledger")["results"]
    pending = p["pending"]
    results = read("r178_ledger")["results"]
    assert (
        {k for k, x in old.items() if x["status"] in ("partial", "native gaps")}
        == pending.keys()
        == results.keys()
    )

    def rank(k):
        x = pending[k]
        return (x["band"], -results[k]["share"], not x["clear"], -x["relief"], int(k))

    assert list(results) == sorted(pending, key=rank)
    bands = defaultdict(Counter)
    sources = defaultdict(Counter)
    holds = []
    angles = []
    votes = outside = 0
    for k, x in results.items():
        a = pending[k]
        s = x["status"]
        assert a["cause"] == old[k]["status"] and a["relief"] == old[k]["relief"]
        assert x["share"] == (x["total"] - x["void"]) / x["total"] and x["span"] >= 300
        assert x["margin"] == abs(x["actual"] - x["limit"]) > 0
        bands[str(a["band"])][s] += 1
        sources[a["cause"]][s] += 1
        if s == "native relief":
            assert x["actual"] == a["relief"] < 140 == x["limit"]
            continue
        assert a["relief"] >= 140
        t = x["trial"]
        far = "outside" in t
        if far:
            assert t["actual"] > 1000 and t["roadBases"] == 0
            outside += 1
            t = t["outside"]
        if "invalid" in t:
            assert (
                t["invalid"] == t["sampleVoids"] + t["corridorVoids"]
                and t["inside"] == t["invalid"] + t["sampled"]
            )
        if t["closest"]:
            assert (t["closest"]["road"] > 1000) == far and t["closest"][
                "clearance"
            ] >= 10 - 1e-7
        if not t["lines"]:
            assert (
                s == "lift " + t["stage"]
                and x["actual"] == t["actual"]
                and x["limit"] == t["limit"]
            )
            if not far and t["stage"] in ("pitch", "cross"):
                angles.append((x["margin"], t["closest"]["road"], int(k)))
            continue
        best = x["stations"][str(x["base"])]
        for v in x["stations"].values():
            votes += 1
            assert (v["line"]["road"] > 1000) == far and v["snow"]["mesh"][
                "G02-12"
            ] >= 159.41
            assert len(v["drops"]) == v["votes"] == 16 and min(v["drops"]) > 0
            assert list(np.percentile(v["drops"], [25, 50])) == [v["p25"], v["median"]]
            misses = [
                g
                for g in (80 - v["line"]["gain"], 150 - v["median"], 135 - v["p25"])
                if g > 0
            ]
            assert misses == v["misses"]
            if len(misses) <= 1 and max(misses, default=0) <= 5:
                assert not v["snow"]["strict"] and v["snow"]["lapse"] < 159.41
        if s == "return or gain":
            assert x["actual"] == best["median"] < 150 == x["limit"]
        else:
            assert (
                s in ("snow hold", "vertical and snow")
                and x["actual"] == best["snow"]["lapse"] < 159.41 == x["limit"]
            )
            assert bool(best["misses"]) == (s == "vertical and snow")
            if s == "snow hold":
                holds.append((x["margin"], best["line"]["road"], int(k)))
    assert votes == 2803 and outside == 142
    assert [x["index"] for x in d["rows"]] == [
        j for _, _, j in sorted(holds)[:20] + sorted(angles)[:20]
    ]
    assert (
        bands == d["bands"]
        and sources == d["sources"]
        and sum(bands.values(), Counter()) == d["counts"]
    )
    pool = Counter(data("r177")["pool"])
    del pool["partial"], pool["native gaps"]
    pool.update(d["counts"])
    assert pool == d["pool"] and sum(pool.values()) == q["total"] == 1371845
    assert changes(inp.R178) == []
    check_r178()
    with tempfile.TemporaryDirectory() as tmp:
        shutil.copy(OUT / "r178.json", tmp)
        check_dossiers(Path(tmp))
    entries = json.loads((OUT / "r178.json").read_bytes())
    targets = json.loads((OUT / "targets.json").read_bytes())["targets"]
    assert [x["plot"] for x in entries] == [x["id"] for x in d["rows"]]
    assert all(targets[x["plot"]] == "r178" for x in entries)
    assert json.loads((OUT / "reports.json").read_bytes())["r178"] == "r178"
    page = DOC / "snowrecon_r178.html"
    assert page.read_text() == navigation(page, page.read_text())
    if "--graph" in sys.argv:
        graph(q, p, d)


if __name__ == "__main__":
    check()
    print("Run 178 graph partition, native bounds, navigation and privacy OK")
