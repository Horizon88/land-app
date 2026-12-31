import gzip, json, sys
from pathlib import Path
from collections import Counter
import pytest

sys.path.insert(0, "scripts")
from snowrecon_ranges79 import OUT, DOC, PIN, candidate, gate, read, v, a
from check_snowrecon_story import safe

data = read(DOC / "cards.json")


def test_calibration_and_m1():
    r = read(OUT / "controls.json")
    assert r["module"] == PIN
    assert r["ranking"][0]["result"] == "steep terrain review"
    assert r["ranking"][0]["lots"] == sorted(
        ["40111708101010000", "40111705101010000", "40111707101010000"]
    )
    assert r["ranking"][-1]["land"] == gate.EXCLUDED
    assert (r["floor_m"], r["inputs"]["return_15_25_m"], r["inputs"]["vert_above_floor_m"]) == (
        2236.420707153126,
        482.558837890625,
        804.4054647218741,
    )
    assert r["oregon_m1"] == r["washington_m1"] == r["extra"] == 0
    assert len(r["wa"]) == 16 and all(x["hold"] for x in r["wa"])


@pytest.mark.parametrize(
    "change",
    [
        dict(m1="pass"),
        dict(native=False),
        dict(fit=dict(n=5, r2=0.9, floor_m=900)),
        dict(fit=dict(n=7, r2=0.399999, floor_m=900)),
        dict(blocks=[1, 2]),
        dict(blocks=[None, None]),
        dict(layers=[]),
        dict(cat=False),
        dict(descent=False),
        dict(land=gate.EXCLUDED),
        dict(step=""),
        dict(travel={}),
        dict(handoff={}),
    ],
)
def test_review_only(change):
    layer = {k: dict(width_m=5, depth_m=5) for k in ("pad", "sma")}
    args = dict(
        m1="discretion_with_steep_review",
        native=True,
        fit=dict(n=6, r2=0.4, floor_m=900),
        blocks=[1, 1],
        layers=[layer, layer],
        cat=True,
        descent=True,
        land="unresolved",
        step="verify subdivision",
        travel=next(iter(read(OUT / "handoff.json").values()))["getting_there_km"],
        handoff={"sale": "unknown"},
    )
    assert candidate(**args)
    assert not candidate(**{**args, **change})
    layer["sma"]["depth_m"] = 5.000000001
    assert not candidate(**args)


def test_seams():
    d = read(OUT / "seams.json")
    assert set(d) == {k for k, r in read(a.OUT / "gaps.json").items() if r["read_core"]} | {
        k for k, r in read(v.OUT / "cores.json").items() if r["cells"] and r["cells"] < 1440000
    }
    assert sum(r["after"] == 1440000 and r["before"] < 1440000 for r in d.values()) == 292
    assert sum(bool(r["missing"]) for r in d.values()) == 38
    assert all(r["after"] >= r["before"] and r["after"] + r["missing"] == 1440000 for r in d.values())
    changes = Counter()
    with gzip.open(OUT / "changes.jsonl.gz") as f:
        for line in f:
            r = json.loads(line)
            safe(r)
            changes[r["reason"]] += 1
    assert changes == sum((Counter(x["changes"]) for x in d.values()), Counter())
    m = read(OUT / "meter.json")
    assert m["minimum"] >= 5 * 2**30 and all(
        0 < r["bytes"] <= 2**31 and r["minimum"] >= 5 * 2**30 for r in m["runs"].values()
    )


def test_selection():
    seen = set()
    selected = Counter()
    below = 0
    prev = float("inf")
    earlier = {x["id"] for doc in [a.DOC, v.DOC] for x in read(doc / "cards.json")["rows"]}
    cal = read(a.OUT / "controls.json")["corridor"]["calibration"]
    with gzip.open(OUT / "ranked.jsonl.gz") as f:
        for line in f:
            r = json.loads(line)
            safe(r)
            assert r["rank_m"] == gate.shortlist(r["drop_m"], cal)["rank_m"] <= prev
            prev = r["rank_m"]
            below += r["bottom_m"] < r["floor_m"]
            if not r["prior"] and r["id"] not in earlier and selected[r["region"]] < 40:
                seen.add(r["id"])
                selected[r["region"]] += 1
    assert below > 0 and len(seen) == 160 and seen == {r["id"] for r in data["rows"]}
    assert sum(r["land"] == "public corridor" for r in data["rows"]) == 145
    assert [bool(x["excluded"]) for x in data["rows"]] == [False] * 154 + [True] * 6


def test_layouts():
    assert read(v.DOC / "cards.json")["near"].items() <= data["near"].items()
    assert {273, 296} <= {x["rank"] for x in data["near"].values()}
    assert all(gate.floor_status(x["fit"]) == "floor_near_miss" for x in data["near"].values())
    for case in data["cases"].values():
        assert not case["pending"]
        for k, r in case["layouts"].items():
            lots = k.split("+")
            assert 1 <= len(lots) <= 5
            if len(lots) > 1:
                blocks = {case["lots"][j]["block"] for j in lots}
                assert None not in blocks and len(blocks) == 1
            assert r["getting_there_km"] and r["rule10"] != gate.EXCLUDED
            assert all(not case["checks"][j]["boundary_review"] for j in lots)
            assert r["status"] in ("floor_near_miss", "no_R0_floor", "measured")
    h = read(OUT / "harney.json")
    assert len(h["layouts"]) == 294
    assert all(
        r["n"] == 2 and r["r2"] == 1 and r["status"] == "no_R0_floor" for r in h["layouts"].values()
    )
    results = read(OUT / "native.json")
    assert len(results) == 2 and set(results) == set(read(OUT / "handoff.json"))
    for k, row in results.items():
        assert all(p["native"] == p["verified"] for p in row["tiles"])
        m = row["measurement"]
        assert m["missing"] == 0 and m["margin_m"] == m["return_m"] - 150 < -5
        r = data["cases"]["41001"]["layouts"][k]
        assert r["raw"] == r["m1"] == "fail" and not r["candidate"]
        assert r["fit"]["floor_m"] == m["fit"]["floor_m"]
    for folder in (OUT, DOC):
        for p in folder.glob("*.json"):
            safe(read(p))
