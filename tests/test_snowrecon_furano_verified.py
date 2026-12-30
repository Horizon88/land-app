"""Run 123 works from the checked-in evidence in CI. No parcel or DEM downloads."""

import sys
from pathlib import Path
import shapely as sh
import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import snowrecon_furano_verified as run
import snowrecon_furano_followup as earlier
from check_snowrecon_furano_verified import validate


def test_live_constants_and_sustained_gate():
    assert earlier.limits()
    assert run.hb.MARGIN == 5
    grid = np.tile(np.arange(110, dtype=float), (8, 1))
    metrics, masks = run.terrain.diagnose(grid, np.ones_like(grid, bool), 1, "synthetic")
    assert metrics["steep_sustained"] and masks["steep"].any()
    assert run.terrain.SUSTAINED_M == run.inputs.STEEP_LIMIT == 100


def test_direct_contact_and_alternate_return():
    mask = sh.box(0, 0, 5, 5)
    edge = sh.LineString([(-1, 0), (6, 0)])
    hit = sh.LineString([(-1, 1), (6, 1)])
    clear = sh.LineString([(-1, -0.001), (6, -0.001)])
    paths = dict(cat=clear, return_track=hit, graded_5m_track=clear)
    assert run.avoid(mask, paths)["verdict"] == "steep_warning"
    for case in (
        dict(paths, cat=edge),
        dict(paths, graded_5m_track=edge),
        dict(cat=clear),
        dict(natural=clear),
    ):
        assert run.avoid(mask, case)["verdict"] == "fail"


def test_exact_exception():
    r = dict(relief_1a=150, median=145, p25=135)
    assert run.vertical(r)[1]["shortfall_m"] == "5"
    assert run.vertical(dict(r, p25=134.999)) == (None, None)
    r["median"] = 144.9999
    assert run.hb.review(run.hb.terrain(r), floor="pass", other_gates=True)["tier"] == "fail"


def test_sliver_is_a_hold():
    r = dict(blocks=["hoan"], overlaps={"hoan": [1, 1]}, slivers={"hoan": [1, 1]})
    assert run.sliver_review(r)
    assert not run.sliver_review(dict(r, blocks=["hoan", "ski"]))
    assert not run.sliver_review(dict(r, slivers={}))


def test_only_pinned_local_input(tmp_path, monkeypatch):
    monkeypatch.setattr(run, "CACHE", tmp_path)
    p = next(iter(run.verify().values()))
    (tmp_path / p["filename"]).write_bytes(b"wrong")
    for pin in run.verify().values():
        assert not pin["match"]
        with pytest.raises(ValueError, match="archive_unavailable"):
            list(run.restore(pin))
    with pytest.raises(ValueError):
        run.native.allowed("https://www.geospatial.jp/")


def test_reconcile():
    d = run.inputs.cached_payload(run.inputs.FURANO_VERIFIED)
    validate(d)
    assert all(p["match"] for p in d["archives"].values())
    assert len(d["audits"]) == 7 and all(a["audit"] for a in d["audits"])
    assert d["sites"]
    with pytest.raises(ValueError, match="rank"):
        validate(dict(d, sites=[]))


def test_inscribed_width_boundary():
    for value in (4.99, 5, 5.01):
        assert run.width(sh.box(0, 0, 10, value)) == pytest.approx(value, abs=0.001)
