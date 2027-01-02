"""Run 171 offline acceptance. A partial receipt log cannot pass."""

from collections import Counter
from snowrecon_r171 import inp, read, build
from check_snowrecon_r170 import verify as prior
from snowrecon_stale import changes
from snowrecon_dossiers import navigation, DOC, OUT


def check_index(d):
    prior(read(inp.R170))
    rows = {x["id"]: x for x in d["rows"]}
    assert len(rows) == len(d["rows"]) == 264
    assert Counter(x["status"] for x in rows.values()) == {
        "road review with penalty": 246,
        "wait": 8,
        "Below floor": 3,
        "snow hold": 7,
    }
    for r in read(inp.R166)["roads"]:
        x = rows[r["id"]]
        assert x["source"] == "r166" and all(
            v == r[k] for k, v in x.items() if k not in ("source", "rule10")
        )
        assert x["road"] > 1000 and x["penalty"] > 0
    for r in read(inp.OTARU_R142)["rows"] + read(inp.R158)["snow"]:
        assert all(
            rows[r["id"]][k] == r[k] for k in ("median", "p25", "road", "travel")
        )
    for key, r in read(inp.SNOW_R141)["sites"].items():
        if r["town"] == "壮瞥町":
            assert rows[key]["status"] == r["verdict"]
            assert all(
                rows[key][k] == r[k]
                for k in ("travel", "point", "median", "p25", "road")
            )
    assert read(OUT / "reports.json")["r171"] == "r171"
    targets = read(OUT / "targets.json")["targets"]
    directory = read(OUT / "r171.json")
    assert [x["plot"] for x in directory] == list(rows)
    assert Counter(targets[k] for k in rows) == {
        "r166": 246,
        "otaru-r143": 10,
        "r171": 8,
    }
    for x in directory:
        assert x["geometry"] == dict(type="Point", coordinates=rows[x["plot"]]["point"])
    page = DOC / "snowrecon_r171.html"
    assert navigation(page, page.read_text()) == page.read_text()
    assert not changes(inp.R171)


def verify(d):
    assert d["rounds"] == 3
    assert {k: v for k, v in d.items() if k != "_inputs"} == build(d["receipts"])
    check_index(d)
    from check_snowrecon_privacy import check_dossiers, check_r171

    check_dossiers()
    check_r171()


if __name__ == "__main__":
    verify(read(inp.R171))
    print(
        "Run 171 · complete public receipts, controls, copied site figures, navigation and privacy OK"
    )
