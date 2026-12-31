"""Offline census and source checks for the AMX near-miss replay."""

import base64
from collections import Counter
from pathlib import Path
import sys

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import snowrecon_honshu_amx_nearmiss as n
import snowrecon_honshu_reopen as reopen


@pytest.fixture(scope="module")
def data():
    return n.s.inputs.cached_payload(n.OUT)


def test_census(data):
    n.check(data, n.read(n.PINS))
    counts = data["summary"]["pools"]
    assert counts["distinct"]["total"] == 38634
    assert counts["distinct"]["coverage"] == {"absent": 10061, "nodata_pixels": 2288, "covered": 26285}
    assert counts["distinct"]["measured"] == 26285
    assert counts["distinct"]["verdicts"]["no_dem1a"] == 12349
    assert not data["packages"] and not any(t["deferred_indexes"] for t in data["towns"].values())
    comparison = data["summary"]["band_comparison"]
    assert comparison["paired"] == 3868 and comparison["reached_145"] == 634
    assert comparison["reached_150"] == 2 and comparison["largest_gain_m"] == 9.677402633880206
    assert data["summary"]["overlap"] == {
        "root": 21704,
        "band": 5230,
        "deferred": 10691,
        "band+root": 831,
        "deferred+root": 178,
    }
    for p, roots, band in [(n.m, 532, 5643), (n.south, 31, 418)]:
        assert sum(len(t["roots"]) for c, t in data["towns"].items() if n.parent(c) is p) == roots
        assert counts[Path(p.OUT).name + "/band"]["total"] == band
    assert counts["15212/deferred"]["total"] == 4779
    assert counts["15224/deferred"]["total"] == 6090
    for pool in counts.values():
        assert pool["total"] == sum(pool["coverage"].values()) == sum(pool["verdicts"].values())
    assert data["queue"] == [
        {k: v for k, v in r.items() if k != "archive"}
        for r in n.read(reopen.QUEUE)["nearmiss_additions"]
    ]
    assert [p for p, (deps, _) in n.s.inputs.PRODUCTS.items() if n.OUT in deps] == [reopen.OUT]


@pytest.mark.parametrize("code", n.CODES)
def test_parent_indexes(data, code):
    p = n.parent(code)
    old = n.m.shard(code, n.read(p.OUT)["towns"][code], p.SHARDS)
    t = data["towns"][code]
    assert {i: r["span_m"] for i, r in old["roots"].items() if r["stop"] == n.BAND} == {
        i: r["span_m"] for i, r in t["roots"].items()
    }
    for i, v in t["lots"].items():
        assert v["parcel"] == old["lots"][int(i)][:4]
    expected = {
        i for i, r in enumerate(old["assemblies"]) if r["first_stop"] in (n.BAND, "deferred_budget")
    }
    for r in t["rows"]:
        for kind, i in r["links"]:
            if kind == "root":
                assert i in r["lots"]
                continue
            expected.remove(i)
            orig = old["assemblies"][i]
            assert sorted(orig["lots"]) == r["lots"]
            if kind == "band":
                assert orig["span_m"] == r["dem5a_m"]
                if "dem1a_m" in r:
                    assert r["delta_m"] == r["dem1a_m"] - orig["span_m"]
        if r["first_stop"] == "no_dem1a":
            assert "tier" not in r and "coverage" in r
        if "tier" in r:
            assert r["coverage_class"] == "covered"
            assert r["tier"] in ("amx_screen_pass", "amx_screen_discretion")
    assert not expected


def test_closed_schema(data):
    pins = n.read(n.PINS)
    row = data["towns"]["15222"]["rows"][0]
    for k, v in [
        ("owner", None),
        ("tier", "pass"),
        ("order", []),
        ("packet", {}),
        ("story", {}),
        ("access", {}),
        ("card", True),
    ]:
        assert k not in row
        row[k] = v
        try:
            with pytest.raises(ValueError, match="unexpected near-miss evidence"):
                n.check(data, pins)
        finally:
            del row[k]


def test_three_tiles(data, tmp_path, monkeypatch):
    a = n.a
    samples = n.read("tests/fixtures/honshu_amx_nearmiss.json")
    assert len({(r["x"], r["y"]) for r in samples}) == 3
    hashes = n.read(n.PINS)["amx"]
    for r in samples:
        x, y = r["x"], r["y"]
        name = f"{x}-{y}.mvt"
        (tmp_path / name).write_bytes(base64.b64decode(r["mvt"]))
        with monkeypatch.context() as mp:
            mp.setattr(a, "AMX", tmp_path)
            a.features.cache_clear()
            ((key, g),) = a.features(x, y).items()
        a.features.cache_clear()
        lot = data["towns"][r["code"]]["lots"][str(r["index"])]["parcel"]
        assert a.numbered(key) and list(key[:3]) == lot[:3]
        assert n.s.core.to_metres(g, 32654).area == lot[3]
        if (a.AMX / name).exists():
            assert n.s.sha(a.AMX / name) == hashes[f"14/{x}/{y}"]
            assert a.features(x, y)[key].wkb == g.wkb
