"""Check ward closure without local data. --replay uses the read-only cache."""

import json, sys, shutil, tempfile
from pathlib import Path
from snowrecon_r175 import CODES, expected, build, data, DOC, inp
from snowrecon_stale import changes
from snowrecon_dossiers import navigation, OUT
from check_snowrecon_privacy import check_r175, check_dossiers


def verify(d):
    assert (
        d["archives"] == expected()
        and sum(v["bytes"] for v in d["archives"].values()) == 100528260
    )
    assert d["restore"] == "not run: gate closed" and d["requests"] == 0
    assert d["scope"]["intersection"] == 0 and d["scope"]["laneLots"] == 4431
    assert not any(
        d["census"][k]
        for k in ("lots", "sets", "prior", "fresh", "measured", "roles", "leads")
    )
    assert [x["code"] for x in d["rows"]] == list(CODES)
    cells = d["cells"]
    assert len(cells) == 372 and set(cells) == set().union(
        *(x["cells"] for x in d["rows"])
    )
    assert [k for k, r in cells.items() if r["mesh"]["G02-22"] is None] == ["64415395"]
    zone = data("r145")["zone"]
    for k, r in cells.items():
        assert r["code"] == k and r["source"] in d["dem"] and r["z"] >= 0
        assert (
            r["live"] == "fail"
            and r["tier"] == "below"
            and not r["strict"]
            and not r["wide"]
        )
        assert r["mesh"]["G02-12"] < r["required"] == 159.409882813857
        assert r["zone145"] == zone.get(k) == None
    for x, maximum in zip(d["rows"], [118, 119, 109, 144, 111, 145]):
        assert x["id"] == "R175-" + x["code"] and len(x["travel"]) == 7
        assert (
            x["town"].startswith("札幌市")
            and x["zoneHa"] == 0
            and x["high"] in x["cells"]
        )
        assert (
            max(cells[k]["mesh"]["G02-12"] for k in x["cells"])
            == cells[x["high"]]["mesh"]["G02-12"]
            == maximum
        )
        total = sum(x["cells"].values())
        assert min(x["cells"].values()) > 0 and abs(total - x["area"]) < 1e-5
        assert x["tiers"] == {
            "strict": 0,
            "wide": 0,
            "live only": 0,
            "unknown": 0,
            "below": total,
        }
    assert (
        min(
            x["lift"]["closest"]["cross"]
            for x in data("r173")["rows"]
            if x["outcome"] == "sampled cross"
        )
        == 17.51484032413198
    )


def check():
    d = data("r175")
    verify(d)
    assert changes(inp.R175) == []
    check_r175()
    with tempfile.TemporaryDirectory() as tmp:
        shutil.copy(OUT / "r175.json", tmp)
        check_dossiers(Path(tmp))
    targets = json.loads((OUT / "targets.json").read_bytes())["targets"]
    rows = json.loads((OUT / "r175.json").read_bytes())
    assert [x["plot"] for x in rows] == [x["id"] for x in d["rows"]]
    assert all(targets[x["plot"]] == "r175" for x in rows)
    assert json.loads((OUT / "reports.json").read_bytes())["r175"] == "r175"
    page = DOC / "snowrecon_r175.html"
    assert page.read_text() == navigation(page, page.read_text())
    if "--replay" in sys.argv:
        assert json.loads(json.dumps(build())) == {
            k: v for k, v in d.items() if k != "_inputs"
        }


if __name__ == "__main__":
    check()
    print("Run 175 ward closure, controls, navigation and privacy passed")
