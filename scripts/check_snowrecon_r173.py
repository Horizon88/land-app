"""Check the portable Run 173 evidence. --native replays private cached inputs."""

import json, sys, subprocess, shutil, tempfile
from collections import Counter
from pathlib import Path
from snowrecon_r172 import data, inp, DOC
from snowrecon_stale import changes
from snowrecon_dossiers import OUT, navigation
from check_snowrecon_privacy import check_dossiers, check_r173
from snowrecon_r173_preserve import pins

LANE = "4e607fde7cf19abe23c54c2f41f5961764ff5ce0"


def verify(d, c):
    a = d["archives"]
    inv = a["inventory"]
    assert a["requests"] == 0 and not a["ready"]
    assert len(inv) == 80 and set(inv) == set(pins())
    assert (
        a["added"]
        == sum(v["size"] for v in inv.values() if v["preserved"])
        == 100528260
    )
    assert {k[:5] for k, v in inv.items() if v["preserved"]} == {
        "01102",
        "01103",
        "01104",
        "01105",
        "01108",
        "01110",
    }
    for k, pin in pins().items():
        assert inv[k]["present"] == inv[k]["preserved"] and all(
            inv[k][i] == v for i, v in pin.items()
        )
    assert len(set(a["unavailable"])) == 19 and a["unavailable"][9].startswith("01397")
    assert all(not inv[k]["present"] for k in a["unavailable"])
    assert d["cells"] == dict(rusutsu=130.88918684061107, total=6347.2748093493965)
    src = data("otaru_r142")
    assert set(d["shapes"]) == set(src["parcels"]) == set(c["lots"])
    assert c["archive"] == src["archive"]
    assert len(d["controls"]) == 19
    for k, pair in d["controls"].items():
        assert pair == [src["parcels"][k][t] for t in ("z_min", "z_max")]
    assert {k for k, v in c["lots"].items() if "trim" in v} == {
        k for k, v in src["parcels"].items() if v["overlaps"]
    }
    assert {k for k, x in c["lots"].items() if x["road"] <= 600} == set(c["seeds"])
    groups = set()

    def expand(g):
        if g in groups:
            return
        groups.add(g)
        if len(g) < 5:
            for e in c["edges"]:
                if g.intersection(e):
                    expand(g.union(e))

    for k in c["seeds"]:
        expand(frozenset([k]))
    rows = d["rows"]
    assert {frozenset(r["members"]) for r in rows} == groups
    assert len(rows) == len(groups) == len(c["sets"]) == 29
    assert {x["shape"] for x in rows} == set(c["sets"])
    assert Counter(x["outcome"] for x in rows) == {
        "prior record": 10,
        "below 3 ha": 13,
        "sampled cross": 4,
        "unresolved native gaps": 2,
    }
    assert d["snow"] == {"64415152": 176, "64415153": 187}
    for x in rows:
        v = c["sets"][x["shape"]]
        assert x["members"] == v["members"] and x["id"] == "R173-" + x["shape"][:16]
        assert len(x["travel"]) == 7
        if v["prior"]:
            assert (
                x["sources"] == v["prior"]
                and "lift" not in x
                and x["outcome"] == "prior record"
            )
        elif x["area"] < 30000:
            assert x["shortfall"] == 30000 - x["area"] and x["outcome"] == "below 3 ha"
        else:
            l = x["lift"]
            assert (
                not l["validLines"] and l["closest"]["road"] <= 1000 and l["margin"] > 0
            )
            if x["void"]:
                assert x["coverage"] < 1 and x["outcome"] == "unresolved native gaps"
            else:
                assert (
                    x["coverage"] == 1
                    and l["actual"] == l["closest"]["cross"] > 8
                    and x["outcome"] == "sampled cross"
                )


def check():
    d, c = data("r173"), data("r173_census")
    verify(d, c)
    assert changes(inp.R173) == []
    check_r173()
    with tempfile.TemporaryDirectory() as temp:
        shutil.copy(OUT / "r173.json", temp)
        check_dossiers(Path(temp))
    page = DOC / "snowrecon_r173.html"
    assert page.read_text() == navigation(page, page.read_text())
    assert json.loads((OUT / "reports.json").read_bytes())["r173"] == "r173"
    targets = json.loads((OUT / "targets.json").read_bytes())["targets"]
    directory = json.loads((OUT / "r173.json").read_bytes())
    assert [r["plot"] for r in directory] == [x["id"] for x in d["rows"]]
    assert all(targets[r["plot"]] == "r173" for r in directory)
    if "--lane" in sys.argv:
        b = subprocess.check_output(
            ["git", "show", LANE + ":docs/snowrecon_b71_r22_census.json"]
        )
        assert not any(k.encode() in b for k in [*c["lots"], *c["sets"]])
    if "--native" in sys.argv:
        from snowrecon_r173 import build

        out = build({k: d["archives"][k] for k in ("inventory", "added")})
        assert json.loads(json.dumps(out)) == {
            k: v for k, v in d.items() if k != "_inputs"
        }


if __name__ == "__main__":
    check()
    print("Run 173 checks passed")
