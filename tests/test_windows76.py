from pathlib import Path
import gzip, json, sys
from collections import Counter

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from snowrecon_windows76 import a, read, OUT, DOC, gate
from check_snowrecon_story import safe


def cards():
    return read(DOC / "cards.json")


def test_control_and_followups():
    controls = read(a.OUT / "controls.json")
    assert controls["module"] == cards()["report"]["module"] == a.PIN
    assert controls["ranking"][-1]["land"] == gate.EXCLUDED
    assert controls["ranking"][0]["result"] == "steep terrain review"
    assert len(read(a.OUT / "previous.json")["deschutes"]) == 401
    before = {
        str(r["ordinal"]) for r in read(a.DOC / "cards.json")["rows"] if r.get("initial_sma_error")
    }
    retry = read(OUT / "retry.json")
    assert set(retry) == before == {"1", "4", "16", "30"}
    assert [
        v["http"]
        for v in read(OUT / "follow-meter.json")["requests"]
        if "gis.blm.gov" in v["url"] and v["http"] != 200
    ] == [500] * 4
    assert all(v["private_m"] is None and v["retry"] == "HTTP 500" for v in retry.values())
    follow = read(OUT / "follow.json")
    assert follow["7"]["status"] == "public/tribal (not a candidate)"
    for key in ["1", "4", "16"]:
        for v in follow[key]["lots"].values():
            assert set(v["layers"]) == {"pad", "sma"}
            assert v["boundary_review"] == any(
                max(x["depth_m"], x["width_m"]) > 5 for x in v["layers"].values()
            )
            assert v["private_status"] == ("none" if v["remainder_m2"] == 0 else "unverified")
    assert follow["4"]["lots"]["10110000000100"]["route_remainder_m"] == 0


def test_windows_and_budget():
    jobs = read(OUT / "cores.json")
    assert set(jobs) == {k for k, v in read(a.OUT / "gaps.json").items() if not v["read_core"]}
    data = cards()
    assert len(jobs) == 1160
    for name, region in data["regions"].items():
        group = [x for x in jobs.values() if x["range"] == name]
        assert region["cores"] == sum(bool(x["cells"]) for x in group)
        assert len(group) == region["scheduled"]
        assert all(x["status"] in ("screened", "no 10 m cells") for x in group)
        assert name == "outer-halo" or region["cores"] == len(group)
    assert sum(r["possible_private"] for r in data["regions"].values()) == 9
    assert sum(r["layouts"] for r in data["regions"].values()) == 26
    assert data["report"]["total"] == 1399 + sum(bool(row["cells"]) for row in jobs.values())
    assert sum(r["scheduled"] for r in data["regions"].values()) == 1160
    meter = read(OUT / "meter.json")
    for r in meter["runs"].values():
        assert 0 <= r["bytes"] <= 2**31 and r["minimum"] >= 5 * 2**30
    assert meter["minimum_free_bytes"] >= 5 * 2**30 and meter["disk_checks"] > 0
    for root in [OUT, DOC]:
        for p in root.glob("*.json"):
            safe(read(p))


def test_all_paths():
    data = cards()
    counts = Counter()
    below = Counter()
    used = Counter()
    chosen = []
    previous = float("inf")
    fit = read(a.OUT / "controls.json")["corridor"]["calibration"]
    with gzip.open(OUT / "paths.jsonl.gz") as f:
        for line in f:
            r = json.loads(line)
            safe(r)
            assert gate.shortlist(r["drop_m"], fit)["rank_m"] == r["rank_m"] <= previous
            assert r["keep"] and r["triage_only"] and r["drop_m"] * fit["p90"] >= 150
            assert r["upper_m"] >= 50 and r["high_m"] - r["floor_m"] >= 150
            previous = r["rank_m"]
            region = r["region"]
            counts[region] += 1
            below[region] += r["bottom_m"] < r["floor_m"]
            if not r["prior"] and (len(chosen) < 40 or used[region] < 5):
                chosen.append(r["id"])
                used[region] += 1
    assert sum(below.values()) == data["report"]["below"] > 0
    assert sum(counts.values()) == data["report"]["terminals"]
    assert chosen == [r["id"] for r in sorted(data["rows"], key=lambda r: r["ordinal"])]
    for region, v in data["regions"].items():
        assert (counts[region], below[region], used[region]) == (
            v["terminals"],
            v["below"],
            v["checked"],
        )


def test_sites():
    d = cards()
    assert {273, 296} <= {v.get("rank") for v in d["near"].values()}
    assert all(gate.floor_status(v["fit"]) == "floor_near_miss" for v in d["near"].values())
    for case in d["cases"].values():
        for k, layout in case["layouts"].items():
            group = k.split("+")
            assert 1 <= len(group) <= 5
            if len(group) > 1:
                ids = {case["lots"][lot]["block"] for lot in group}
                assert None not in ids and len(ids) == 1
            assert layout["getting_there_km"]
            assert gate.floor_status(layout["fit"]) == layout["fit"]["status"]
            assert layout["reason"] in ("measured fail", "floor_near_miss", "no_R0_floor", gate.EXCLUDED)
        for lot in case["lots"].values():
            assert lot["getting_there_km"] and "classification" in lot
            assert lot["boundary_review"] == any(
                max(v["depth_m"], v["width_m"]) > 5 for v in lot["layers"].values()
            )
            if lot["boundary_review"]:
                assert lot["reason"] in ("boundary review", "missing parcel identifier")
    assert {384, 459} == {
        v["rank"]
        for v in read(a.OUT / "previous.json")["exclusions"].values()
        if v["land"] == gate.EXCLUDED
    }
    assert d["rows"] == sorted(
        d["rows"], key=lambda r: gate.sort_key(dict(land=r["rule10"], rank_m=r["rank_m"]))
    )


def test_skagit_lidar_and_unknown_geometry():
    data = cards()
    case = data["cases"]["-157_256.679168"]
    assert case["lots"]["P102660"]["reason"] == "boundary review"
    assert case["lots"]["source object 2269076"]["parcel"] is None
    assert case["lots"]["source object 2269076"]["geometry"]["coordinates"]
    assert all(x["block"] is None for x in case["lots"].values())
    assert set(case["layouts"]) == {"P31007"}
    layout = case["layouts"]["P31007"]
    assert layout["rule10"] == "operating land review"
    record = read(OUT / "native.json")
    assert all(t["native"] == t["verified"] for t in record["tiles"])
    r = record["result"]
    assert layout["lidar"] == r
    assert r["missing"] == 0 and r["required"] == 2311732
    assert r["fit"]["floor_m"] == layout["fit"]["floor_m"]
    assert r["margin_m"] == r["return_m"] - 150 < -5
    assert not r["gates"]["capacity"]["pass"] and r["assessment"] == "fail"
    assert sum(x["measured"] for x in data["regions"].values()) == 1
    assert data["cases"]["-160_220.1595476"]["lots"]["111900 2200"]["layers"]["sma"]["depth_m"] > 5
