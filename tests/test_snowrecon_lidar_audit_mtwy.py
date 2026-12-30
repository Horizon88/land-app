from pathlib import Path
import json, re, sys
from unittest.mock import patch
import pytest

ROOT = Path(__file__).resolve().parents[1]
with patch.object(sys, "path", [str(ROOT / "scripts"), *sys.path]):
    import snowrecon_us_gates as gates


def load(path):
    return json.loads((ROOT / path).read_bytes())


report = load("data/snowrecon_us_lidar_audit_mtwy.json")
cards = load("docs/snowrecon_us/lidar-mtwy.json")


def test_scope_and_budget():
    entries = report["rows"] + report["pending"]
    assert len(entries) == len({r["id"] for r in entries}) == 37
    assert len([r for r in entries if r["rule"] == "R2"]) == 5
    assert {r["area"][-2:] for r in entries} == {"MT", "WY"}
    assert 0 < report["download_bytes_reserved"] <= report["limit_bytes"] == 2**30
    assert report["disk"]["preflight_bytes"] >= 5 * 2**30
    assert report["disk"]["after_bytes"] > 4 * 2**30
    assert not re.search(
        r'"(?:owner[^"]*|mailing[^"]*|address|registry|accountno|tier|passed)"\s*:',
        json.dumps(report),
        re.I,
    )
    assert bool(report["pending"]) == bool(report["interrupted"])
    assert set(cards) == {r["id"] for r in report["rows"]}
    assert sum(report["summary"]["counts"].values()) == len(cards)
    ranked = report["summary"]["ranked_by_return"]
    assert ranked == sorted(ranked, key=lambda r: -r["margin_m"])


def test_diagnostic_rows():
    for row in report["rows"]:
        check = row["lidar_check"]
        card = cards[row["id"]]
        assert card["status"] == check["status"]
        if row["rule"] == "R0":
            r = next(v for v in load(row["file"])["rows"] if v["snowrecon_id"] == row["id"])
            assert r["tier"] in ("pass", "discretion")
            assert r["passed"] == (r["tier"] == "pass")
            assert r["return_15_25_m"] == row["baseline_10m"]["return_m"]
        if check["status"] == "no_lidar":
            assert check["source"]["reason"] and card["return_m"] is None
            continue
        assert check["source"]["windows"] and all(w["cog"] for w in check["source"]["windows"])
        assert check["return_m"] == card["return_m"] == check["gates"]["intermediate"]["value"]
        assert check["return_margin_m"] == check["return_m"] - gates.CFG["minimum_return_m"]
        for k, d in check["delta"].items():
            assert d == check[k] - row["baseline_10m"][k]
        if row["id"] == "R2-MT-43159405101010000":
            assert check["same_grid_regression"]["return_m"] == check["return_m"]
        if check["status"] == "confirmed":
            assert not check["failed"]
        if check["status"] == "weakened":
            assert len(check["failed"]) == 1 and -5 <= check["shortfall"]["margin"] < 0


@pytest.mark.parametrize("value,expected", [(145.0, "discretion"), (144.99999, "fail"), (150.0, "pass")])
def test_exact_boundary(value, expected):
    result = gates.evaluate(
        dict(
            drop=300,
            road_m=0,
            steep_sustained=False,
            transport=True,
            return_15_25_m=value,
            vert_above_floor_m=250,
            ski_ac_above_floor=200,
            models=gates.capacity(200, 250),
        )
    )
    assert result["tier"] == expected


def test_shared_broadwater_verdict_on_pinned_inputs():
    """Regression on #291's published metrics, independent of online COG availability."""
    import subprocess

    ref = report["method_commit"] + ":data/snowrecon_us_r2_route_detail.json"
    blob = subprocess.run(["git", "show", ref], capture_output=True)
    if blob.returncode:
        pytest.skip("Pinned #291 evidence unavailable in this checkout")
    key = "R2-MT-43159405101010000"
    old = next(r for r in json.loads(blob.stdout)["rows"] if r["id"] == key)
    site = next(
        r for r in load("docs/snowrecon_us/r2-shadow/mt.json")["rows"] if r["snowrecon_id"] == key
    )
    assert old["floor_m"] == site["floor_m"]
    result = gates.evaluate(
        dict(
            drop=old["relief_m"],
            road_m=site["road_m"],
            steep_sustained=old["steep_sustained"],
            return_15_25_m=old["return_line"]["vertical_m"],
            transport=bool(old["cat"]),
            vert_above_floor_m=old["vert_above_floor_m"],
            ski_ac_above_floor=old["ski_ac_above_floor"],
            models=gates.capacity(old["ski_ac_above_floor"], old["vert_above_floor_m"]),
        )
    )
    assert result["tier"] == old["shadow_verdict"]
    assert result["gates"]["capacity"]["value"] == old["days_without_refill"]
