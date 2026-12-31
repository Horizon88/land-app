"""Offline acceptance checks for the v20.38 lidar ledger."""

import sys, json
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
import pytest

root = Path(__file__).resolve().parents[1]
with patch.object(sys, "path", [str(root / "scripts"), *sys.path]):
    import snowrecon_lidar_complete as lc


def packet():
    return lc.read(lc.OUT / "alternatives.json")


def rows():
    return [row for p in packet()["parents"].values() for row in p["alternatives"]]


def test_scope_claims_and_floors():
    records = rows()
    assert packet()["after"] == {"measured": 273, "pending": 318}
    assert len(records) == len({(x["lots"], x["floor_m"]) for x in records}) == 591
    assert all(x["parent"] in x["sites"] and x["floor_m"] is not None for x in records)
    excluded = packet()["no_R0_floor"]["R2-NV-8090013"]
    assert len(excluded) == 16 and all(
        x["status"] == "no_R0_floor" and "floor_m" not in x for x in excluded.values()
    )
    occupied = set()
    for key, claim in lc.read(lc.n.CLAIMS).items():
        assert claim["lane"] != "LIDAR-COMPLETE"
        assert occupied.isdisjoint(key.split("+"))
        occupied.update(key.split("+"))


def test_meter(tmp_path, monkeypatch):
    runs = lc.read(lc.OUT / "meter.json")["runs"]
    assert {"king-west", "king-middle", "king-outer", "control", "top"} <= runs.keys()
    for run in runs.values():
        assert sum(item[0] for item in run["reservations"]) == run["bytes"] <= 2**31
        assert min(item[1] for item in run["reservations"]) == run["low"] >= 5 * 2**30
    monkeypatch.setattr(lc.n, "WORK", tmp_path)
    (tmp_path / "bytes").write_text(str(2**31))
    monkeypatch.setattr(lc.n.shutil, "disk_usage", lambda p: SimpleNamespace(free=5 * 2**30))
    with pytest.raises(RuntimeError, match="download limit"):
        lc.reserve(1)
    monkeypatch.setattr(lc.n.shutil, "disk_usage", lambda p: SimpleNamespace(free=5 * 2**30 - 1))
    with pytest.raises(SystemExit, match="disk guard"):
        lc.reserve(1)


def test_equivalence():
    fixture = packet()["equivalence"]
    assert fixture["reference"] == 166.97265625
    assert not fixture["accepted"]
    assert fixture["accepted"] == lc.equivalent(fixture["reference"], fixture["return_m"])
    assert lc.equivalent(150, 149.5)
    assert not lc.equivalent(150, 149.4999999)
    assert not lc.equivalent(150, None)


def test_lead_inputs_and_published_tiers():
    data = lc.read(lc.OUT / "rule6.json")
    cards = lc.read(lc.CARD)
    published = {
        r["snowrecon_id"]: r for r in lc.read(root / "docs/snowrecon_us/fs-edge/mt.json")["rows"]
    }
    assert data.keys() == cards.keys() == set(lc.TOP)
    for uid, r in data.items():
        assert "tier" not in cards[uid]
        # Jefferson and Powell were put on hold by the 1 m coverage review.
        missing = uid in {"FSE-28-MT-BC5A753D7453A623", "FSE-32-MT-4143A39BE946148E"}
        assert published[uid]["tier"] == ("pending_lidar" if missing else "pass")
        assert r["status"] == ("pending" if missing else "measured")
        if r["status"] == "pending":
            assert r["both_clear"] is None and not any(v["total"] for v in r["catalog"].values())
        else:
            assert r["cat_clear"] and r["return_clear"] and r["both_clear"]
            assert published[uid]["cat_hits"] == r["prior_cat_hits"] == 1
            for k in ("cat", "descent"):
                assert r[k]["steep_hits"] == r[k]["sustained_hits"] == 0
                assert len(r[k]["polyline"]) > 1 and r[k]["polyline"] == cards[uid][k]


def test_coverage_and_routes():
    for group in packet()["parents"].values():
        for x in group["alternatives"]:
            r = x["result"]
            if r["status"] == "pending":
                assert r["reason"] == "non_cog_no_equivalent" and "non-COG" in x["previous"]
                assert r["host"] and r["reason"] and "return_m" not in r
                continue
            assert r["status"] == "measured" and r["required_cells"] > 0
            for name in r["windows"]:
                source = group["windows"][name]
                assert source["source_m"] == 1 and all(w["cog"] for w in source["windows"])
            for name, flag in [("cat", "cat_clear"), ("descent", "return_clear")]:
                line = r[name]
                assert r[flag] == bool(line and line["inside"] and line["sustained_hits"] == 0)
            if r["assessment"] in ("pass", "steep terrain review", "discretion"):
                assert r["both_clear"] and not r["boundary_review"]
            if r["assessment"] == "discretion":
                s = r["shortfall"]
                assert -5 <= s["margin"] < 0 and s["value"] - s["threshold"] == s["margin"]


def test_buffer():
    z = lc.np.ones((40, 40))
    t = lc.a.Affine(1, 0, 0, 0, -1, 40)
    p = lc.sh.box(10, 10, 30, 30)
    z[20, 6] = lc.np.nan
    with patch.object(lc.a.route, "project", return_value=(32612, p, None)):
        assert lc.evaluate({}, (z, t))["status"] == "pending"


@pytest.mark.parametrize("value,expected", [(144.999999, "fail"), (145, "discretion"), (150, "pass")])
def test_unrounded(value, expected):
    u = lc.a.route.us
    r = u.evaluate(
        dict(
            vert_above_floor_m=200,
            road_m=0,
            steep_sustained=False,
            return_15_25_m=value,
            transport=True,
            ski_ac_above_floor=20,
            models={u.CFG["active"]: {"days_without_refill": 4}},
        )
    )
    assert r["tier"] == expected
