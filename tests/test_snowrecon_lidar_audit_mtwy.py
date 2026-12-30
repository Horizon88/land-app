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
    assert not report["pending"] and not report["interrupted"]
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
            assert check["source"]["reason"] == card["reason"] and card["return_m"] is None
            if card["reason"] == "host failed":
                assert check["source"]["attempts"] == 4
                assert check["source"]["failed_url"] in check["source"]["products"]
            continue
        assert check["source"]["windows"] and all(w["cog"] for w in check["source"]["windows"])
        assert check["return_m"] == card["return_m"] == check["gates"]["intermediate"]["value"]
        assert check["return_margin_m"] == check["return_m"] - gates.CFG["minimum_return_m"]
        for k, d in check["delta"].items():
            assert d == check[k] - row["baseline_10m"][k]
        if row["rule"] == "R2":
            assert check["road_link"]["private_cat_connection"] == card["road"]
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
    key = "R2-MT-43159405101010000"
    old = next(r for r in load("data/snowrecon_us_r2_route_detail.json")["rows"] if r["id"] == key)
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


def test_range_backoff_and_budget(monkeypatch, tmp_path):
    from unittest.mock import MagicMock, call

    with patch.object(sys, "path", [str(ROOT / "scripts"), *sys.path]):
        import snowrecon_lidar_audit_mtwy as audit
    monkeypatch.setattr(audit, "WORK", tmp_path)
    monkeypatch.setattr(audit, "guard", lambda: None)
    ok = MagicMock()
    ok.__enter__.return_value = ok
    ok.status_code = 206
    ok.headers = {"Content-Range": "bytes 0-3/10"}
    ok.raw.read.return_value = b"data"
    args = ("GET", "https://example.invalid/test.tif", {"Range": "bytes=0-3"}, 4, "bytes 0-3/10")
    with patch.object(audit.time, "sleep") as sleep, patch.object(
        audit.requests, "request", side_effect=[ConnectionError(), ok]
    ):
        assert audit.fetch_range(*args)[1] == b"data"
        assert sleep.call_args_list == [call(1)]
    with patch.object(audit.time, "sleep") as sleep, patch.object(
        audit.requests, "request", side_effect=ConnectionError()
    ):
        with pytest.raises(audit.HostFailure):
            audit.fetch_range(*args)
        assert sleep.call_args_list == [call(1), call(2), call(4)]
    assert int((tmp_path / "bytes").read_text()) == 24
    monkeypatch.setattr(audit, "LIMIT", 24)
    with patch.object(audit.requests, "request") as request:
        with pytest.raises(RuntimeError, match="download limit"):
            audit.fetch_range(*args)
        request.assert_not_called()
