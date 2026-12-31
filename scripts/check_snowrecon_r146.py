"""Run 146 compact evidence and optional offline native replay."""

import argparse, json, math
from pathlib import Path
from collections import Counter
import snowrecon_inputs as inp
from snowrecon_stale import changes


def read(p):
    return json.loads((inp.ROOT / p).read_bytes())


def check():
    from check_snowrecon_privacy import check_r146

    check_r146()
    assert changes(inp.R146) == []
    x = read(inp.R146)
    c = read(inp.R145_CENSUS)
    v = read(inp.R145)
    assert len(x["controls"]) == 5
    for k, t in x["controls"].items():
        print(k, t)
        assert (
            t["relief"] >= 145
            and t["length"] >= 300
            and t["angle"] >= 8
            and t["gain"] >= 80
        )
    assert x["native"] == dict(
        v["controls"], kyowa=[40.21836382551402, 1444.8541639190742]
    )
    assert len(x["closures"]) == 10
    for t in v["cards"]:
        item = x["closures"][t["id"]]
        assert (
            len(t["lots"]) == 5
            and item["additions"] == 0
            and set(item["contacts"]) == set(t["contacts"])
        )
        assert (
            item["margins"] == t["margins"]
            and item["margins"]["median"] < -5
            and item["margins"]["road"] < -300
        )
    assert sum(x["claims"].values()) == 19161
    assert sum(t["held"] for t in x["forest"]["towns"].values()) == 21768
    assert not any(t["released"] for t in x["forest"]["towns"].values())
    assert x["limits"] == dict(newDEM=0, newRoad=0)
    assert all(v["dem"][k] == h for k, h in x["dem"].items())
    assert (
        x["initial"]["queued"]["total"] == 34983
        and x["initial"]["void"]["total"] == 552112
    )
    assert x["below"] + x["missing"] + len(x["ledger"]) == 587095
    assert len(x["ledger"]) == 47941
    z = x["coarse"]["z"]
    seen = set()
    counts = Counter()
    highest = []
    last = None
    for j, (group, relief, km, lane, stop, *t) in enumerate(x["ledger"]):
        key = (-relief, km)
        assert last is None or last < key
        last = key
        assert tuple(group) not in seen and 1 <= len(group) <= 5
        seen.add(tuple(group))
        counts[lane, stop] += 1
        assert relief == max(z[i][1] for i in group) - min(z[i][0] for i in group)
        if stop == "void":
            assert t[0] in group and 0 <= t[1] < 1
        elif stop == "fit":
            assert t[0] >= t[1] > 0
            if t[2] is None:
                continue
            assert t[2] < 145 and t[2] >= t[3] and t[5] <= 16
            highest.append((t[2], j))
            if t[6]:
                assert t[6]["warning"] == (not 15 <= t[6]["mean"] <= 25)
        else:
            assert t[0] > 0
    for (lane, stop), n in counts.items():
        assert x["counts"][lane][stop] == n
    assert sorted(highest, reverse=True)[:10] == list(map(tuple, x["highest"]))
    assert len(x["mesh"]["top"]) == 20
    area = Counter()
    order = []
    for code, t in x["mesh"]["cells"].items():
        assert c["rows"][code]["strict"] and sum(t["samples"]) == 1089
        if t["drop"] >= 150:
            area.update(t["ha"])
        if t.get("candidate"):
            a, b, angle = t["candidate"]["line"]
            assert 15 <= angle <= 25 and a[2] - b[2] == t["candidate"]["drop"] >= 150
            order.append((t["near"], code))
    assert dict(area) == x["hectares"]
    assert [k for _, k in sorted(order)[:20]] == x["mesh"]["top"]
    for k in x["mesh"]["top"]:
        t = x["mesh"]["cells"][k]
        assert len(t["travel"]) == 7 and 0 <= t["outside_m"] < t["length_m"]
    print("Run 146", counts, "best median", highest and max(highest)[0])
    return x


def replay(x):
    import snowrecon_r146_batch as batch
    import snowrecon_r146 as n
    from unittest.mock import patch

    n.T.mkdir(exist_ok=True, parents=True)
    with patch(
        "socket.socket.connect", side_effect=RuntimeError("offline")
    ), patch.object(n.core, "transformer", n.lru_cache(96)(n.core.transformer)):
        for k, h in x["dem"].items():
            assert n.digest(n.native(tuple(map(int, k.split("/"))))) == h
        assert n.controls() == x["controls"]
        assert n.native_controls() == x["native"]
        batch.compile_solver()
        c = read(inp.R145_CENSUS)
        ids = sorted(i for i, t in c["lots"].items() if not t["stop"])
        with patch.object(n.lidar, "load", n.load):
            for expected, j in x["highest"]:
                row = x["ledger"][j]
                lots = {ids[i] for i in row[0]}
                code = c["lots"][ids[row[0][0]]]["code"]
                assert n.archive(code)[1]["sha256"] == c["towns"][code]["sha"]
                n.parse(code)
                geoms = [
                    g
                    for g, ref in n.pickle.loads((n.T / ("whole-" + code)).read_bytes())
                    if n.few.c.digest(g) in lots
                ]
                assert len(geoms) == len(lots)
                g = n.sh.union_all(geoms)
                src = n.lidar.surface(g)
                q = n.fit(g, src)
                pts = list(dict.fromkeys(tuple(l["line"][0]) for l in q["lines"]))
                vals, i, grade = batch.batched(g, src, pts)
                assert n.np.median(vals, axis=1).max() == expected and grade == row[11]
                assert list(pts[i]) == row[12]
                ref = n.belt.station_measurer(g, src)(pts[i])
                assert (
                    n.np.array_equal(vals[i], ref["estimates"])
                    and ref["median"] == row[8]
                )
                print("replayed", j, expected, flush=True)


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--native", action="store_true")
    d = check()
    if p.parse_args().native:
        replay(d)
