import json
import sys
from pathlib import Path

import numpy as np
import pytest
import shapely as sh

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import snowrecon_verified_fringe as run
import check_snowrecon_verified_fringe as check


@pytest.fixture(scope="module")
def report():
    return json.loads((run.ROOT / run.inputs.VERIFIED_FRINGE).read_bytes())


@pytest.mark.parametrize(
    "cat,returns,expected",
    [
        (2, [3], "steep_warning"),
        (0.5, [3], "fail"),
        (2, [0.1, 0.8], "fail"),
        (2, [0.5, 3], "steep_warning"),
        (1, [3], "fail"),
        (2, [0], "fail"),
        (1.000000001, [1.000000001], "steep_warning"),
    ],
)
def test_sustained_cell(cat, returns, expected):
    def path(y):
        return sh.LineString([(-1, y), (2, y)])

    paths = {str(i): path(y) for i, y in enumerate(returns)}
    assert (
        run.avoid(sh.box(0, 0, 1, 1), dict(paths, cat=path(cat)))["verdict"] == expected
    )


def test_live_gate_unchanged():
    assert run.inputs.STEEP_LIMIT == run.terrain.SUSTAINED_M == 100
    for n in (100, 101):
        z = np.arange(n, dtype=float)[None, :]
        length, mask = run.terrain.steep_runs(z, np.ones_like(z, dtype=bool), 1)
        assert length == n - 1
        assert bool(mask.any()) == (length >= 100)


def test_reconciliation(report):
    check.validate(report)
    assert len(report["sapporo"]) == 9
    assert all(r["audit"] for r in report["sapporo"])
    assert not any(report["listed"].values())
    assert len(report["archives"]) == 7
    assert all(v["match"] for v in report["archives"].values())


def test_discretion_and_overlap(report):
    rows = run.eligible(report)
    miss = next(r for r in rows if r.get("miss"))
    assert miss["status"] == "discretion"
    assert miss["miss"]["measured_m"] == "149.64079105510447"
    for r in rows:
        assert set(r["shares"]) == {
            s["id"] for s in rows if s != r and set(s["lots"]) & set(r["lots"])
        }
        assert not set(r["needs"]) - {
            "tbar_flag",
            "return_graded",
            "mesh_src=G02-22",
            "discretion",
        }
        assert r["adjacent"]
        assert r["roles"].keys() == set(r["lots"])


def test_archive_mismatch_is_not_staged(tmp_path, monkeypatch):
    monkeypatch.setattr(run, "CACHE", tmp_path)
    pin = next(iter(run.verify().values()))
    (tmp_path / pin["filename"]).write_bytes(b"")
    assert not any(v["match"] for v in run.verify().values())
    with pytest.raises(ValueError, match="archive_unavailable"):
        run.stage(pin)


def test_network_guard():
    for host in ("www.geospatial.jp", "map.moj.go.jp", "amx-project.github.io"):
        with pytest.raises(ValueError, match="network denied"):
            run.native.allowed("https://" + host + "/")


def test_width_is_local_and_honours_holes():
    assert run.width(sh.box(0, 0, 50, 5)) == 5
    assert run.width(sh.box(0, 0, 50, 5.01)) > 5
    assert (
        run.width(sh.MultiPolygon([sh.box(0, 0, 1, 100), sh.box(10, 0, 12, 10)])) == 2
    )
    assert run.width(sh.box(0, 0, 10, 10).difference(sh.box(1, 1, 9, 9))) < 2


def test_slivers_retested_separately(report):
    reviewed = [r for t in report["towns"].values() for r in t["rows"] if r["review"]]
    assert reviewed and all(
        r["status"] == "sliver_review" and r["gate"] != "eligible" for r in reviewed
    )
    assert all(not v["review"] for r in run.eligible(report) for v in r["details"])
