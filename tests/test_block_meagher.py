import json
import re
import sys
from decimal import Decimal
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from snowrecon_owner_blocks import classify

OUT = ROOT / "data/snowrecon_us_block_meagher"
DD = ROOT / "data/snowrecon_us_due_diligence"
MT = "MT-4F0A2806DDCABB41"
ID = "OBW-ID-D3FC52A63B4DA93F"
TRIO = "43N07E010200+44N07E250200+44N07E360200"
PAIR = "47169617101010000+47169618101010000"
ALT = "47169608101010000+" + PAIR


def read(p):
    return json.loads(p.read_bytes())


def metric(k, s="0"):
    return read(OUT / (k + "_" + s + ".json"))


def test_shoshone():
    report = read(DD / ("BLOCK-" + TRIO + ".json"))
    text = read(ROOT / "docs/snowrecon_us/block-meagher.json")[ID]
    for label, prefix in [("source", ""), ("shifted_grid", "grid")]:
        rows = [metric(TRIO, prefix + str(i)) for i in (-1, 0, 1)]
        assert [m["offset_cells"] for m in rows] == [-1, 0, 1]
        for row, v in zip(rows, report["windows"][label]):
            assert row["return_m"] == v["return_m"] == row["return_line"]["vertical_m"]
            assert str(v["return_m"]) in text
            if v["assessment"] == "discretion":
                assert row["cat_clear"] and row["return_clear"]
                assert [k for k, g in row["gates"].items() if g["pass"] is not True] == [
                    "intermediate"
                ]
                assert 0 < 150 - Decimal(str(v["return_m"])) <= 5
    assert [v["return_m"] for v in report["windows"]["shifted_grid"]] == [
        150.8636474609375,
        149.9532470703125,
        148.87646484375,
    ]
    assert report["proposed_tier"] == "discretion"
    assert "149.9532470703125 m — 0.0467529296875 m under 150 m" in text


def test_both_routes():
    row = metric(PAIR)
    assert classify(row, True, True)[0] == "pass"
    for cat, ret in [(True, False), (False, True), (False, False)]:
        assert classify(row, cat, ret)[0] == "fail"
    row["gates"]["steep"]["pass"] = False
    assert classify(row, True, True)[0] == "steep terrain review"
    assert classify(row, True, False)[0] == "fail"


def test_comparison():
    for k in (PAIR, ALT, TRIO):
        v = metric(k)
        doc = read(DD / ("BLOCK-" + k + ".json"))
        assert doc["assessment_only"] and "tier" not in doc and "passed" not in doc
        assert doc["parcels"] == k.split("+")
        assert doc["owner_type"]["owners_count"] == 1
        assert len(doc["getting_there_km"]) == 7
        assert all(v[x]["polyline"] for x in ("return_line", "cat", "tracked", "private_road"))
        assert len(doc["history"]["lots"]) == len(v["lots"])
        assert doc["legal_access"]["status"] == "depends_on_unverified_row"
        assert doc["winter_road_evidence"]["status"] == "unknown"
    assert metric(PAIR)["return_m"] == metric(ALT)["return_m"] > 170.2529296875
    assert metric(PAIR)["steep_max_run_m"] < metric(ALT)["steep_max_run_m"]


def test_scope_and_meter():
    plan = read(OUT / "plan.json")
    claims = read(OUT / "claims.json")
    assert len(plan) == 1177 and len({(j["lots"], j["floor_m"]) for j in plan}) == 1177
    tasks = {(x["lots"], x["floor_m"]) for x in plan if x["retry"]}
    assert len(tasks) == 834
    rows = read(OUT / "retries.json")
    assert len(rows) == len(tasks)
    assert {(x["lots"], x["floor_m"]) for x in rows} == tasks
    for row in rows:
        assert claims[row["lots"]]["measurements"][str(row["floor_m"])] == row["result"]["status"]
    assert set(claims) == {PAIR, ALT, TRIO} | {k for k, _ in tasks}
    assert all(k.split("+") == sorted(set(k.split("+"))) for k in claims)
    sites = read(OUT / "pending.json")
    assert len(sites) == 14
    for s in sites.values():
        assert sum(s["pending_reasons"].values()) == s["pending"]
        if s["outcome"] == "pending_retry":
            assert s["pending_reasons"]
    w = read(OUT / "windows.json")
    assert 0 < w["bytes_reserved"] <= w["limit"] == 2**31
    assert min(w["free_before"], w["free_after"]) >= 5 * 2**30


def test_public_fields():
    def scan(x):
        if isinstance(x, dict):
            for k, v in x.items():
                if k == "contact":
                    assert v in {"edge", "corner", "overlap"}
                assert not re.search(
                    r"^(owner|ownername|owner_full|holder|grantee|claimant|address|mailing|name|phone|email)$",
                    k,
                    re.I,
                ) or (k == "name" and v in ("MDT", "TIGER"))
                scan(v)
        if isinstance(x, list):
            for v in x:
                scan(v)

    for p in [
        *OUT.glob("*.json"),
        *DD.glob("BLOCK-*.json"),
        *ROOT.glob("docs/snowrecon_us/block-*.json"),
    ]:
        scan(read(p))
        assert not re.search(r"[\w.+-]+@[\w.-]+\.\w+", p.read_text())


def test_exact_discretion_boundary():
    from snowrecon_us_gates import CFG, evaluate

    measured = metric(TRIO)
    g = measured["gates"]
    inputs = dict(
        drop=g["vertical"]["value"],
        vert_above_floor_m=measured["vertical_m"],
        ski_ac_above_floor=g["floor"]["ski_ac"],
        road_m=measured["road_m"],
        steep_sustained=False,
        return_15_25_m=145,
        transport=True,
        models={CFG["active"]: {"days_without_refill": measured["days"]}},
    )
    assert evaluate(inputs)["tier"] == "discretion"
    assert evaluate(dict(inputs, return_15_25_m=144.999999))["tier"] == "fail"
    assert evaluate(dict(inputs, transport=False))["tier"] == "fail"
    assert evaluate(dict(inputs, vert_above_floor_m=None))["tier"] == "unverified"


def test_published_shoshone_center():
    row = next(
        x
        for x in read(ROOT / "docs/snowrecon_us/owner-blocks/west/id/layouts.json")["rows"]
        if x["snowrecon_id"] == ID
    )
    measured = metric(TRIO)
    assert row["tier"] == "discretion" and row["passed"] is False
    assert row["return_m"] == measured["return_m"] == 149.9532470703125
    assert row["shortfall"]["margin"] == -0.0467529296875
    assert row["descent"] == measured["return_line"]["polyline"]
    assert row["cat_line"] == measured["cat"]["polyline"]
    assert (
        row["lidar_class"]
        == read(ROOT / "data/snowrecon_us_lidar_claims.json")[TRIO]["status"]
        == "weakened"
    )
    story = read(ROOT / "docs/snowrecon_story.json")["plots"][ID]["metric"]
    assert story["tier"] == row["tier"] and story["back"] == row["return_m"]
