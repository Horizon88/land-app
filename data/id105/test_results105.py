from pathlib import Path
import json, gzip
from collections import Counter
from check_snowrecon_story import safe

D = Path(__file__).parent


def unique(pairs):
    assert len(dict(pairs)) == len(pairs)
    return dict(pairs)


def get(name):
    return json.loads((D / (name + ".json")).read_text(), object_pairs_hook=unique)


def test_outputs():
    for path in D.glob("*.json"):
        safe(get(path.stem))
    disk = get("disk")
    assert (
        disk["checks"] == disk["requests"] == len(disk["before"]) == len(disk["root"])
    )
    assert disk["minimum_free_bytes"] >= 6 * 2**30 and disk["acquired_bytes"] < 2**30
    a = get("diff")
    assert not a["claims"] and a["controls"]["hashes"] == 70
    assert (
        a["controls"]
        == json.loads((D.parent / "id102/review.json").read_text())["controls"]
    )


def check_depth(lot):
    assert all(r["trim"] == (r["depth_m"] > 5) for r in lot["sources"].values())
    assert len(lot["travel"]) == 7
    return any(r["trim"] for r in lot["sources"].values())


def test_replay():
    d = get("diff")
    rows = d["layouts"]
    assert len(set(tuple(a["parts"]) for a in rows)) == 339
    assert Counter(a["parts"][0][:2] for a in rows) == dict(ID=179, UT=23, NV=137)
    assert sum(a["old"] == "boundary review" and a["pr"] == [669] for a in rows) == 172
    for j, a in enumerate(rows):
        assert not a["candidate"] and len(a["travel"]) == 7
        assert (a["new"] == "not a lead: resort or club land") == (j >= 283)
        if j >= 291:
            assert a["parts"][0].startswith("ID|Clearwater|")
        assert a["over"] == [k for k in a["parts"] if check_depth(d["lots"][k])]
        if j < 283:
            assert bool(a["over"]) == (a["new"] == "survey only")
        if "terrain" in a:
            assert not a["over"] and a["rule10"] == "unresolved"
    assert sum("native" in a.get("terrain", {}) for a in rows) == 5
    assert rows[0]["terrain"]["native"]["inputs"]["return_15_25_m"] == 189.287109375
    assert rows[0]["new"] == "review" and d["lots"]["UT|Summit|CD-739"]["value"]
    assert not d["pair"]["changed"] and d["pair"]["incomplete"] == 24
    assert rows[5]["terrain"]["native"]["inputs"]["road_m"] == 1611.8865792211436
    assert (
        next(a for a in rows if a["new"] == "contact_only")["links"][0]["shared_m"] == 0
    )


def test_gaps():
    windows = get("windows")
    original = json.load(gzip.open(D.parent / "id102/inventory.json.gz"))["tables"]
    assert {
        (c, i)
        for c, t in original.items()
        for i, r in t.items()
        if r["status"] == "COG pending"
    } == {(c, i) for c, t in windows.items() for i in t}
    assert Counter(r["status"] for t in windows.values() for r in t.values()) == {
        "UsaC scope": 34,
        "corner": 95,
        "outside 5 m": 188,
    }
    blocks = get("blocks")
    assert not set(blocks) & {"Clark", "Custer", "Butte", "Gem"}
    assert all(
        r["status"] == "UsaC scope"
        for c in ["Clark", "Custer"]
        for r in windows[c].values()
    )
    assert (
        sum(r.get("floor_triage", False) for t in windows.values() for r in t.values())
        == 28
    )
    outcomes = Counter()
    for c, b in blocks.items():
        for r in b["layouts"]:
            assert not r["candidate"]
            assert r["over"] == [
                i for i in r["parts"] if check_depth(b["lots"][str(i)])
            ]
            if not r["over"]:
                assert r["terrain"]["status"] == "below calibrated shortlist"
            outcomes[r["status"]] += 1
    assert outcomes == {
        "survey only": 19,
        "ownership_unverified": 4,
        "missing parcel key": 5,
        "below calibrated shortlist": 1,
    }
