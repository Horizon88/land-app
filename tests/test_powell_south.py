import sys
from pathlib import Path
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import snowrecon_powell_south as p
from check_snowrecon_story import safe


def test_strict_controls():
    ok = p.errors(p.np.array([0.5, -0.5]))
    over = p.errors(p.np.array([0, 0.50000000001]))
    good = dict(grid=ok, aligned=ok, same_steep=True, window="west")
    east = dict(good, window="east")
    assert p.strict(99, 100, [good])
    assert not p.strict(98, 100, [good])
    assert not p.strict(100, 100, [good], True)
    assert p.strict(99, 100, [good, east], True)
    for bad in [dict(east, aligned=over), dict(east, grid=over), dict(east, same_steep=False)]:
        assert not p.strict(100, 100, [good, bad], True)


def test_guard(tmp_path, monkeypatch):
    monkeypatch.setattr(p, "W", tmp_path)
    monkeypatch.setattr(p.subprocess, "check_output", lambda *a, **k: "dev 9 8 5242879")
    with pytest.raises(RuntimeError, match="disk guard"):
        p.get("test", "invalid")
    with pytest.raises(RuntimeError, match="transfer guard"):
        p.reserve(2**31)


def test_ground():
    from scipy.spatial import cKDTree

    cfg = p.pdal_pipeline(["test.laz"], "out")
    assert cfg[2] == dict(type="filters.expression", expression="Classification == 2")
    tree = cKDTree([[0, 0], [1, 0]])
    x = p.idw(tree, p.np.array([3.0, 5.0]), p.np.array([[0.0, 0.0], [0.5, 0], [4, 4]]))
    assert list(x[:2]) == [3, 4] and p.np.isnan(x[-1])


def test_identity_and_meter():
    d = p.read(p.OUT / "sources.json")
    safe(d)
    assert d["bytes"] == sum(x["bytes"] for x in d["acquisitions"]) <= 2**31
    assert all(min(x["before"], x["after"]) >= 5 * 2**30 for x in d["acquisitions"])
    assert len(d["tiles"]) == 3 and len(d["laz"]) == 5
    for v in d["tiles"].values():
        assert v["native"] == v["converted"]
    assert d["tnm"] == {"lpc": 5, "dem": 0}


def test_no_promotions():
    d = p.read(p.OUT / "results.json")
    safe(d)
    assert d["excluded"] == p.exclusions() and len(d["excluded"]) == 3
    assert d["parent"] == p.BLOCK["parent"]
    assert d["best_return_m"] == 140.8438720703125
    assert set(d["layouts"]) == {k for k, r in p.BLOCK["layouts"].items() if r["status"] == "pending"}
    lines = p.read(p.ROOT / "docs/snowrecon_us/exposure.json")[p.POW]["block"]
    assert str(d["best_return_m"]) in " ".join(lines)
    for k, r in d["layouts"].items():
        assert r["status"] == "pending_lidar" and r["reason"]
        assert not {"tier", "claim", "score", "assessment"} & r.keys()
        assert r["missing"] == 933724 and len(r["getting_there_km"]) == 7
        assert r["required"] == p.BLOCK["layouts"][k]["1m"]["required"]
        for key in ["deer_lodge", "original_laz"]:
            src = r[key]
            assert not src["accepted"] and src["covered"] + src["missing"] == r["required"]
        assert any(k in line and "pending" in line for line in lines)
