import sys
from pathlib import Path
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from check_snowrecon_r161 import read, inp, verify


def test_no_lost_growth_or_hold():
    d = read(inp.R161)
    verify(d)
    d["sourceOutcomes"].popitem()
    with pytest.raises(AssertionError):
        verify(d)
    d = read(inp.R161)
    d["growth"]["rows"][0]["members"].clear()
    with pytest.raises(AssertionError):
        verify(d)


def test_no_false_road_credit():
    d = read(inp.R161)
    d["trials"][d["order"][0]]["road"] = 1000.001
    with pytest.raises(AssertionError):
        verify(d)


def test_review_cannot_skip_lift_or_return():
    d = read(inp.R161)
    case = d["discretion"]["cases"]["growth/358"]
    assert case["relief"] == 144.69 and case["return"]["median"] == 0
    assert case["checks"]["snow"] and not case["checks"]["gain"]
    del d["discretion"]["cases"]["growth/358"]
    with pytest.raises(AssertionError):
        verify(d)


def test_public_strip_source_independence():
    import shapely as sh
    from snowrecon_field102 import permitted_footprint

    p = sh.box(0, 0, 100, 100)
    keep = sh.box(0, 0, 4.9, 100)
    wide = sh.box(94.9, 0, 100, 100)
    assert permitted_footprint(p, {"hoan": keep})[0].equals(p)
    result, evidence = permitted_footprint(p, {"hoan": keep, "A45": wide})
    assert result.equals(p.difference(wide))
    assert evidence["hoan"]["width_m"] <= 5 < evidence["A45"]["width_m"]


def test_wide_overlap_retains_remainder_downstream(tmp_path, monkeypatch):
    import subprocess

    # Other tests can already have cached modules with a different scratch root.
    monkeypatch.setenv("SNOWRECON_SCRATCH", str(tmp_path / "r161"))
    subprocess.run([sys.executable, str(Path(__file__).resolve())], check=True)


def check_remainder(monkeypatch):
    import shapely as sh
    import snowrecon_r160_roads as roads

    monkeypatch.setattr(roads, "available", dict)
    import snowrecon_r161_new as land

    lot = sh.box(500000, 4700000, 500100, 4700100)
    mask = sh.box(500000, 4700000, 500005.1, 4700100)
    evidence = land.public_evidence(lot, {"A45": mask})
    assert all(
        evidence["sources"]["A45"][f] == pytest.approx(5.1)
        for f in ("depth_m", "width_m")
    )
    assert evidence["lost"] == pytest.approx(510)
    shapes = {"lot": land.geo(lot)}
    road = sh.STRtree([sh.LineString([(500000, 4700000), (500000, 4700100)])])
    monkeypatch.setattr(
        land, "context", lambda: (None, None, None, shapes, None, None, None)
    )
    monkeypatch.setattr(
        land,
        "load",
        lambda name: (
            (road, [["road"]])
            if name == "wholeNetwork"
            else {"ski": [], "building": [land.geo(mask.buffer(-1))]}
        ),
    )
    row = {"town":"fixture", "reason": "recheck"}
    monkeypatch.setattr(
        land,
        "read",
        lambda f: {"lot": evidence} if f.name == "public" else {"rows": {"lot": row}},
    )
    monkeypatch.setattr(land, "write", lambda *args: None)
    land.landcheck()
    assert row["reason"] == "eligible" and evidence["stops"] == []
    assert row["area"] == pytest.approx(9490) and row["observed"] == pytest.approx(5.1)
    restored = {}
    land.apply_remainders(restored, {"lot": evidence})
    assert land.local(restored["lot"]).area == pytest.approx(9490)


if __name__ == "__main__":
    with pytest.MonkeyPatch.context() as patches:
        check_remainder(patches)
