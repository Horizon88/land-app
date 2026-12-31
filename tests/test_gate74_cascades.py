import gzip
import json
from collections import Counter
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import snowrecon_gate74_cascades as a
from snowrecon_gate74_cascades import OUT, DOC, read, gate
from check_snowrecon_story import safe


def test_chain():
    d = read(OUT / "controls.json")
    assert d["module"] == a.PIN
    reference = read(a.cal.DOC / "calibration.json")
    for key in ("search", "corridor", "options", "ranking", "lidar"):
        assert d[key] == reference[key]
    assert d["ranking"][-1]["land"] == gate.EXCLUDED
    assert d["ranking"][0]["result"] == "steep terrain review"
    assert d["corridor"]["bottom_m"] < d["corridor"]["fit"]["floor_m"]
    assert d["lidar"]["hits"] == dict(cat=0, return_line=0)
    assert d["lidar"]["inputs"]["return_15_25_m"] == 482.558837890625
    assert d["lidar"]["inputs"]["vert_above_floor_m"] == 804.4054647218741


def test_previous():
    d = read(OUT / "previous.json")
    ref = read(a.D / "snowrecon_us_or3_pair/results.json")
    assert len(d["deschutes"]) == 401 and set(d["deschutes"]) == set(ref["layouts"])
    assert all(v["reason"] == ref["layouts"][k]["reason"] for k, v in d["deschutes"].items())
    assert d["deschutes"][ref["best"]]["return_m"] == 261.4051513671875
    assert {v["rank"] for v in d["exclusions"].values() if v["land"] == gate.EXCLUDED} == {384, 459}
    near = read(OUT / "near.json")
    assert read(OUT / "historical-near.json") == {
        k: r for k, r in d["records"].items() if gate.floor_status(r["fit"]) == "floor_near_miss"
    }
    assert {273, 296} <= {v["rank"] for v in near.values() if v["fit"]["n"] == 5}
    for v in near.values():
        f = v["fit"]
        assert f["n"] == len(f["stations"]) and all(s["ghcn"].startswith("USS") for s in f["stations"])
    replay = read(OUT / "replay.json")
    base = read(a.c.OUT / "lidar.json")["layouts"]
    assert len(replay) == 15 and set(replay) == set(base)
    for k, r in replay.items():
        assert r["missing"] == 0 and r["return_m"] == base[k]["return_m"] < 150
        assert r["fit"]["floor_m"] == base[k]["fit"]["floor_m"]
        assert gate.floor_status(r["fit"]) == "qualified"


def test_ranked():
    cal = read(OUT / "controls.json")["corridor"]["calibration"]
    coverage = read(OUT / "coverage.json")
    assert coverage["scheduled"] == len(set(coverage["windows"]) | set(read(OUT / "gaps.json")))
    counts = Counter()
    top = []
    rank = float("inf")
    below = 0
    with gzip.open(OUT / "paths.jsonl.gz") as stream:
        for line in stream:
            v = json.loads(line)
            counts[v["state"]] += 1
            assert v["drop_m"] == v["top_m"] - v["bottom_m"]
            assert v["upper_m"] >= 50 and v["high_m"] - v["floor_m"] >= 150
            expected = gate.shortlist(v["drop_m"], cal)
            assert expected["keep"] and expected["rank_m"] == v["rank_m"] <= rank and v["triage_only"]
            rank = v["rank_m"]
            below += v["bottom_m"] < v["floor_m"]
            if not v.get("prior") and len(top) < 40:
                top.append(v["id"])
    assert below and counts == coverage["states"] and min(counts.values()) > 0
    assert top == [f["properties"]["id"] for f in read(DOC / "corridors.geojson")["features"]]
    cards = read(DOC / "cards.json")
    assert cards["near"] == read(OUT / "near.json") and cards["regions"] == counts
    rows = cards["rows"]
    assert len(rows) == 40 and top == [r["id"] for r in sorted(rows, key=lambda r: r["ordinal"])]
    assert rows == sorted(rows, key=lambda r: gate.sort_key(dict(land=r["rule10"], rank_m=r["rank_m"])))
    for r in rows:
        if r["land"] == "public corridor":
            assert r["sma_public"] and r["public_only"] and r["base_public"]
        elif r["land"] == "boundary review":
            assert all(v["depth_m"] > 5 for v in r["boundary"]["sources"].values())
        elif r["land"] == "no_R0_floor":
            assert gate.floor_status(r["base_fit"]) == r["land"]
        elif r["land"] == "map disagreement":
            assert (
                r["public_only"]
                and r["sma_uncovered_m"] > 0
                and not any(x["eligible_geometry"] for x in r["intersections"])
            )
        elif r["land"] == "tribal land review":
            assert r["tribal_coverage"]
        else:
            assert r["land"] == "pending_retry" and (r.get("sma_retry") or r.get("parcel_retry"))
        assert r["rule10"] == gate.land_status(
            inside=r["operating_distance_m"] == 0, near=r["operating_distance_m"] <= 20000
        )


def test_budget_privacy():
    d = read(OUT / "handoff.json")
    assert d["minimum_free_bytes"] >= 5 * 2**30
    assert (
        d["bytes"]
        == sum(d["transfers"].values())
        + read(OUT / "controls.json")["meter"]
        + read(OUT / "land-sources.json")["bytes"]
        <= 2**31
    )
    assert not d["new_leads"]
    for root in [OUT, DOC]:
        for p in root.glob("*json"):
            safe(read(p))


def test_baker():
    audit = read(OUT / "baker.json")
    assert len(audit["lots"]) == 3
    for k, r in audit["lots"].items():
        assert k == audit["anchor"] or r["shared_m"] > 0
        assert set(r["sources"]) == {"pad", "sma"}
        assert all(v["depth_m"] > 5 and v["width_m"] > 5 for v in r["sources"].values())
        assert {"strip", "public", "airline", "major", "town", "city50k", "city100k"} <= set(
            r["getting_there_km"]
        )


def test_chelan():
    near = read(OUT / "near.json")
    checks = read(OUT / "chelan.json")
    assert len(near) == 31
    for k, base in checks.items():
        assert base["lots"][k]["fit"] == base["fit"]
        assert any(lot["carries_half"] for lot in base["lots"].values())
        for key, lot in base["lots"].items():
            assert lot["getting_there_km"]
            if gate.floor_status(lot["fit"]) == "floor_near_miss":
                assert near["chelan/" + key + "/site"]["fit"] == lot["fit"]
            if any(max(lot[layer]["depth_m"], lot[layer]["width_m"]) > 5 for layer in ("pad", "sma")):
                assert lot["reason"] == "boundary review"
            else:
                assert lot["reason"] in ("no_R0_floor", "floor_near_miss")
    strip = checks["241603110300"]["lots"]["241603110200"]
    assert strip["pad"]["depth_m"] <= 5 < strip["sma"]["depth_m"]
