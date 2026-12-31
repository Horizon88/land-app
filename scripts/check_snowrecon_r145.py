"""Offline ledger integrity. Use --native with the verified GSI snapshots."""

import argparse, json, math
from pathlib import Path
import snowrecon_inputs as inp
from snowrecon_stale import changes


def check(native=False):
    from check_snowrecon_privacy import check_r145

    check_r145()
    assert not changes(inp.R145) and not changes(inp.R145_CENSUS)
    c = json.loads(Path("docs/snowrecon_r145_census.json").read_bytes())
    d = json.loads(Path(inp.R145).read_bytes())
    assert c["baseline"] == 88 and len(c["rows"]) == 12392
    assert len(d["checks"]) == 5 and d["checks"] == c["controls"]
    for i, x in c["controls"].items():
        print(i[:12], x["mesh"]["G02-12"], x["lower"], x["lapse"])
        assert not x["strict"] and x["code"] not in d["zone"]
    for k, x in c["rows"].items():
        for name, floor in [("strict", 159.41), ("wide", 149.41)]:
            assert x[name] == (
                x["live"] == "pass"
                and x["lower"] is not None
                and x["lower"] >= 159.41
                and x["lapse"] is not None
                and x["lapse"] >= floor
            )
        assert d["zone"].get(k) == (1 if x["strict"] else 2 if x["wide"] else None)
    assert sum(x[-1] for x in c["counts"]) == 16396689
    assert len(d["envelopes"]) == len(c["edges"]) == 7118
    for name, key in [("strict", "strict"), ("widened", "wide")]:
        stat = d["stats"][name]
        assert (
            stat["total"]
            == stat["below"] + stat["queue"] + stat["void"]
            == sum(
                n
                for _, _, w, status, n in c["counts"]
                if w == key and status == "queue"
            )
        )
    assert d["new_dem"] <= 3000 and set(d["dem"]) == set(c["keys"])
    assert d["new_road"] <= 300 < d["boundary"]["needed"] + d["new_road"]
    assert d["boundary"]["index"] == len(d["ledger"]) == 5603
    ranked = []
    seen = set()
    last = 0
    for j, x in enumerate(d["ledger"]):
        km = min(x["km"].values())
        assert last < km
        last = km
        row = tuple(x["group"])
        assert row not in seen and 1 <= len(row) <= 5
        seen.add(row)
        reached = {row[0]}
        for _ in row:
            reached.update(set(row) & set().union(*(c["edges"][i] for i in reached)))
        assert reached == set(row)
        if "reason" in x:
            assert x["margin"] > 0 and x["limit"] > 0
            continue
        assert len(x["trials"]) == x["bases"]

        def score(a):
            assert a["road"] < -300 or any(v < 0 for k, v in a.items() if k != "road")
            return sum(
                max(0, -a[k]) / v
                for k, v in dict(
                    median=150,
                    p25=135,
                    votes=12,
                    road=1000,
                    live=x["base"]["required"],
                    lower=159.41,
                    lapse=159.41,
                ).items()
            )

        assert x["deficit"] == min(score(a) for pt, a in x["trials"]) > 0
        ranked.append((x["deficit"], j))
    assert d["complete"] == len(ranked) == 129
    assert [(x["deficit"], x["index"]) for x in d["cards"]] == sorted(ranked)[:10]
    for x in d["cards"]:
        assert len(x["travel"]) == 7 and len(x["station"]["estimates"]) == 16
        assert (
            x["id"] not in c["prior"]
            and x["margins"] == d["ledger"][x["index"]]["margins"]
        )
        assert all(0 <= a["gap"] <= 5 for a in x["contacts"].values())
    if native:
        replay(d, c)
    print("Run 145 · 5,603 checks · 129 complete · 10 survey misses · zero passes")


def replay(d, c):
    import snowrecon_r145_measure as m
    from unittest.mock import patch

    m.T.mkdir(exist_ok=True, parents=True)
    with patch(
        "socket.socket.connect", side_effect=RuntimeError("offline")
    ), patch.object(
        m.core, "transformer", m.lru_cache(96)(m.core.transformer)
    ), patch.object(
        m.lidar, "load", m.belt.load
    ):
        for k, h in d["dem"].items():
            assert m.digest(m.native(tuple(map(int, k.split("/"))))) == h
        for k, h in d["roads"].items():
            assert m.digest(m.rdcl_file(k.replace("-", "/"))) == h
        assert m.replay_controls() == d["controls"]
        values = m.depths(c["rows"])
        assert m.controls() == d["checks"]
        with patch.object(m.lidar, "load", m.load):
            for x in d["cards"]:
                g = m.sh.union_all([m.belt.shape(y) for y in x["members"]])
                assert m.r.gid(g) == x["id"]
                got = m.evaluate(g, False, values)
                for k, v in got.items():
                    assert v == x[k], (x["id"], k)
                print("Replayed", x["id"][:12], flush=True)


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--native", action="store_true")
    check(p.parse_args().native)
