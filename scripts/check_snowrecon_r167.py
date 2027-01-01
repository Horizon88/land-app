"""Offline census and result reconciliation. Use --graph to regenerate the full tuple stream."""

import base64, gzip, hashlib, json, subprocess, tempfile, zlib
from pathlib import Path
from collections import Counter
import numpy as np
import snowrecon_inputs as inp
from snowrecon_stale import changes


def read(path):
    return json.loads(Path(path).read_bytes())


def source():
    return read("docs/snowrecon_r167_census.json"), json.loads(
        gzip.decompress(Path("docs/snowrecon_r167_bounds.json.gz").read_bytes())
    )


def unpack(x):
    return np.frombuffer(zlib.decompress(base64.b64decode(x)), "u1")


def verify(d, c, l):
    assert d["raw"] == c["total"] == 33051372
    assert d["scope"] == c["nonOverlap"] and d["scope"]["overlap"] == 0
    assert all(k.startswith("01") for k in c["towns"])
    assert d["archives"] == {
        k: [v["town"], v["status"], v["whole"] - v["outside"]]
        for k, v in c["towns"].items()
    }
    assert sum(v[1] == "verified" for v in d["archives"].values()) == 9
    assert len(d["pins"]) == 479 and len(d["queue"]) == 50 and d["roadNew"] == 0
    assert sum(n for k, n, _ in d["queue"]) == 6945 and not d["keysPending"]
    assert set(d["pins"]) == {t for ks in l["keys"].values() for t in ks}
    assert d["passes"] == d["roadReview"] == d["discretion"] == 0
    tags = unpack(c["tags"])
    state = unpack(l["outcomes"])
    assert len(tags) == len(state) == d["raw"]
    assert np.array_equal(tags != 0, state == 0)
    assert (
        d["sources"]
        == c["counted"]
        == dict(zip(c["names"], np.bincount(tags).tolist()))
    )
    counts = np.array(c["counts"])
    assert np.array_equal(counts.sum((0, 1, 2)), np.bincount(tags))
    assert [v["bands"] for v in d["towns"]] == counts[:, :, :, 0].tolist()
    assert d["counts"] == dict(zip(l["labels"], np.bincount(state).tolist()))
    assert d["counts"]["pending"] == 0 and d["sources"]["fresh"] == 30280553
    assert set(map(int, l["screen"])) == set(np.flatnonzero(state >= 5))
    assert (
        set(map(int, l["lines"]))
        == set(np.flatnonzero(state >= 9))
        == set(l["order"]["queue"])
    )
    assert len(l["lines"]) == d["measured"] == 22244
    assert sum(map(len, l["stations"].values())) == d["bases"] == 115
    assert Counter(v["stage"] for v in l["lines"].values()) == d["stages"]
    for k, v in l["lines"].items():
        assert v["status"] == ("unresolved" if state[int(k)] == 9 else "fail")
        assert v["margin"] == abs(v["actual"] - v["limit"]) and v["area"] >= 30000
        assert bool(v["validLines"]) == (k in l["stations"]) == (state[int(k)] == 11)
        for line in v["validLines"]:
            assert (
                300 <= line["length"] <= 1200
                and line["gain"] >= 75
                and line["road"] <= 1000
            )
            assert line["clearance"] >= 10 - 1e-7 and 8 <= line["average"] <= 27
            assert (
                line["cross"] <= 8 and 0 <= line["pitch"][0] <= line["pitch"][1] <= 30
            )
            r = l["stations"][k][str(line["base"])]
            assert r["snow"]["mesh"]["G02-12"] >= 159.41
            ret = r["crb"]
            assert ret["measured"] == len(ret["grids"]) == 16
            q, m = np.percentile([x["drop"] for x in ret["grids"]], [25, 50])
            assert m == ret["median"] < 145 and q == ret["p25"]
    assert len(d["frontier"]) == len({x["id"] for x in d["frontier"]}) == 20
    assert d["frontier"][0]["crb"]["median"] == 55.71096128072058
    for x in d["frontier"]:
        k = str(x["index"])
        v = l["lines"][k]
        assert x["status"] == v["status"] == "fail" and x["stage"] == v["stage"]
        assert x["margin"] == v["margin"] and len(x["digest"]) == 64
        assert 1 <= len(x["members"]) <= 5 and len(x["travel"]) == 7
        assert x["base"]["road"] <= 1000 and x["source"][0] in c["roadPins"]
        if x["crb"]:
            assert x["crb"]["median"] == v["actual"] and x["base"] in v["validLines"]
        else:
            assert x["base"] == v["closest"]


def graph(c, l):
    seeds = set(c["seeds"])
    data = "".join(
        " ".join(map(str, [int(i in seeds), *a])) + "\n" for i, a in enumerate(c["adj"])
    )
    with tempfile.TemporaryDirectory() as tmp:
        exe = Path(tmp) / "sets"
        subprocess.run(
            ["c++", "-O3", "-std=c++17", "scripts/snowrecon_r167_sets.cpp", "-o", exe],
            check=True,
        )
        raw = subprocess.check_output([exe], input=data.encode())
    assert hashlib.sha256(raw).hexdigest() == c["digest"]
    a = np.frombuffer(raw, "<u2").reshape(-1, 5)
    assert len(a) == c["total"]
    state = unpack(l["outcomes"])
    areas = np.r_[0, l["areas"]]
    snow = np.r_[-np.inf, [max(l["depths"][k] for k in row) for row in l["codes"]]]
    w, s, e, n = np.vstack(([np.inf, np.inf, -np.inf, -np.inf], l["boxes"])).T
    for i in range(0, len(a), 250000):
        g = a[i : i + 250000]
        v = state[i : i + len(g)]
        assert ((g[:, 0] > 0) & (g.max(1) <= len(c["ids"]))).all()
        assert np.array_equal(v == 1, (v != 0) & (areas[g].sum(1) < 30000))
        h = g[v >= 2]
        x = e[h].max(1) - w[h].min(1) - 20
        y = n[h].max(1) - s[h].min(1) - 20
        assert np.array_equal(
            v[v >= 2] == 2, (np.minimum(x, y) < 0) | (np.hypot(x, y) < 300)
        )
        assert np.array_equal(v[v >= 3] == 3, snow[g[v >= 3]].max(1) < 159.41)
    for j in np.flatnonzero(state >= 7):
        rows = [l["native"][str(i - 1)] for i in a[j] if i]
        assert any(x["haloVoid"] for x in rows) == (state[j] in (8, 9))
        if state[j] not in (8, 9):
            assert (max(x["hi"] for x in rows) - min(x["lo"] for x in rows) < 140) == (
                state[j] == 7
            )
    return a


def explain(c, l, a, j):
    """Expand one record without any external archives, DEM, or registry."""
    if not 0 <= j < len(a):
        raise ValueError("record outside census")
    ids = [int(i) - 1 for i in a[j] if i]
    source = c["names"][unpack(c["tags"])[j]]
    label = l["labels"][unpack(l["outcomes"])[j]]
    result = dict(
        index=j, members=[c["ids"][i] for i in ids], source=source, outcome=label
    )
    if source != "fresh":
        return result
    bounds = np.array([l["boxes"][i] for i in ids])
    dims = bounds[:, 2:].max(0) - bounds[:, :2].min(0) - 20
    result.update(
        areaUpperM2=sum(l["areas"][i] for i in ids),
        insetAxesM=dims.tolist(),
        spanUpperM=float(np.linalg.norm(dims)) if min(dims) >= 0 else 0,
        snowUpperCm=max(l["depths"][k] for i in ids for k in l["codes"][i]),
    )
    if str(j) in l["screen"]:
        rows = [l["native"][str(i)] for i in ids]
        observed = [r for r in rows if "hi" in r]
        result.update(
            screen=l["screen"][str(j)],
            haloGap=any(r["haloVoid"] for r in rows),
            observedRangeM=(
                max(r["hi"] for r in observed) - min(r["lo"] for r in observed)
                if observed
                else None
            ),
            lowestObserved=min(
                (r["lowest"] for r in rows if "lowest" in r),
                key=lambda x: x["z"],
                default=None,
            ),
            lift=l["lines"].get(str(j)),
        )
    return result


if __name__ == "__main__":
    import sys
    from check_snowrecon_privacy import check_r167

    c, l = source()
    verify(read(inp.R167), c, l)
    if "--graph" in sys.argv or "--record" in sys.argv:
        a = graph(c, l)
        if "--record" in sys.argv:
            for k in sys.argv[sys.argv.index("--record") + 1 :]:
                print(json.dumps(explain(c, l, a, int(k)), ensure_ascii=False))
    check_r167()
    assert not changes(inp.R167)
    print("Run 167 · census, native gates, station votes, privacy and freshness OK")
