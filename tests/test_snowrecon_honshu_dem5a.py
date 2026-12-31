"""Honshu coarse-grid evidence must stay outside live decks."""

from pathlib import Path
from collections import Counter
import sys

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import snowrecon_honshu_dem5a as triage

s = triage.s


@pytest.fixture(scope="module")
def data():
    return s.inputs.cached_payload(triage.OUT)


def test_gaps(data):
    pins = s.read(triage.PINS)
    triage.check(data, pins)
    rows = [r for t in data["towns"].values() for r in t.values()]
    assert len(rows) == 36515
    assert Counter(
        (r["share_pct"]["absent"] > 0, r["share_pct"]["nodata_pixels"] > 0) for r in rows
    ) == {(True, False): 9524, (False, True): 17001, (True, True): 9990}
    assert all(abs(sum(r["share_pct"].values()) - 100) < 0.01 for r in rows)
    assert data["tile_counts"] == dict(absent=427, nodata_pixels=429, covered=914)
    assert not data["recovered"]
    dem = s.read(triage.a.PINS)["dem"]
    for tile, v in pins["tiles"].items():
        assert v["sha256"] == dem[triage.a.NAME(tuple(map(int, tile.split("/"))))]
    assert Counter(x for t in data["iwate"].values() for x in t.values()) == dict(
        under_size=50, land=34, national_depth=4, ski_through=2
    )


def test_controls_and_sample_order(data):
    cal = data["calibration"]
    edge, old, *sample = cal["rows"]
    assert edge["key"] == "月岡" and old["key"] == "古屋敷"
    assert [edge["fine"][k] for k in triage.FIELDS] == [
        281.250395591783,
        165.6226249382113,
        151.20971710564777,
        145.4875212716246,
    ]
    assert old["published_return_m"] == round(old["fine"]["return_m"]) == 144
    assert edge["coarse"]["return_m"] < 150 < old["coarse"]["return_m"]
    assert cal["summary"]["return_m"]["mean_absolute"] > 10
    assert cal["tsukioka_misses"] and not cal["trusted"]
    assert len(data["grids"]) == 6
    # Reconstruct the selection using only the committed 2024 ledger.
    expected = []
    for code, t in s.inputs.cached_payload(triage.a.OUT)["towns"].items():
        for i, (ids, r) in enumerate(t.get("assemblies", [])):
            if "relief_m" in r:
                lots = [dict(所在=t["lot_table"][j][1], 地番=t["lot_table"][j][2]) for j in ids]
                expected.append((s.ledger.fingerprint(code, lots), code, i))
    assert [(r["key"], r["code"], r["index"]) for r in sample] == sorted(expected)[: len(sample)]
    assert cal["first20"]["return_m"]["count"] == 4
    assert sum(r["status"] == "paired" for r in sample) == 20 and sample[-1]["status"] == "paired"
    for r in [edge, old, *sample]:
        if r["status"] == "paired":
            assert r["coarse"]["return_m"] == r["coarse"]["grids_m"][0]
            for field in triage.FIELDS:
                assert r["delta"][field] == r["coarse"][field] - r["fine"][field]


def test_never_promote(data, monkeypatch):
    pins = s.read(triage.PINS)
    example = next(iter(next(iter(data["towns"].values())).values()))
    assert not data["queue"]
    for key, value in [
        ("tier", "pass"),
        ("tier", "dem5a_screen_pass"),
        ("tier", "dem10b_only"),
        ("id", "HON-EDGE-01"),
        ("unexpected", True),
        ("needs_1m", False),
    ]:
        with monkeypatch.context() as patch:
            patch.setitem(example, key, value)
            with pytest.raises(ValueError):
                triage.check(data, pins)
    with monkeypatch.context() as patch:
        patch.setitem(data, "queue", [example])
        with pytest.raises(ValueError):
            triage.check(data, pins)
    for target in [
        s.inputs.HONSHU_ORDER,
        s.PACKET,
        s.EDGE,
        "docs/snowrecon_honshu_tsukioka_actions.csv",
        "docs/snowrecon_story.json",
        "docs/snowrecon_access.json",
        "docs/snowrecon_plots.geojson",
    ]:
        assert triage.OUT not in s.inputs.PRODUCTS.get(target, ([],))[0]
        assert b"snowrecon_honshu_dem5a.json" not in Path(target).read_bytes()
