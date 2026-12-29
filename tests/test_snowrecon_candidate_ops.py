"""Run 107 regression tests with no remote data dependencies."""

import copy
import json
from pathlib import Path
import socket
import subprocess
import sys
import urllib.request
from types import SimpleNamespace
import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import check_snowrecon_candidate_ops as check
from check_snowrecon_candidate_ops import ops, inputs


@pytest.fixture(scope="module")
def sites():
    return inputs.cached_payload(inputs.CANDIDATE_OPS)["sites"]


def test_dossiers(sites):
    check.main()
    assert len(sites) == 7
    assert all(
        s["surface"] == "DEM1A" and s["lift"]["recorded"] == "fits" for s in list(sites.values())[:2]
    )
    assert all(s["status"] == "dem1a_pending" for pid, s in sites.items() if pid.startswith("R99-"))


def test_discretion(sites):
    holds = [s for s in sites.values() if s["miss"]]
    assert len(holds) == 2
    for s in holds:
        miss = s["miss"]
        assert "discretion" in s["needs"]
        assert s["lap"]["vertical"] == s["median"]
        assert float(miss.get("shortfall", miss.get("shortfall_m"))) == pytest.approx(150 - s["median"])


@pytest.mark.parametrize(
    "index,path,value",
    [
        (0, ("lift", "recorded"), "pitch"),
        (0, ("routes", "m0_m"), 0),
        (0, ("lap", "repeat_km"), 0),
        (1, ("cat", "review"), True),
        (1, ("cat_feasible",), False),
        (1, ("lane",), "base"),
        (2, ("status",), "reproduced"),
        (2, ("missing",), []),
        (2, ("tiers",), []),
        (3, ("access", "winter"), "pass"),
        (4, ("needs",), []),
    ],
)
def test_reject_drift(sites, index, path, value):
    pid = ops.IDS[index]
    s = copy.deepcopy(sites[pid])
    target = s
    for k in path[:-1]:
        target = target[k]
    assert target[path[-1]] != value
    target[path[-1]] = value
    fc = json.loads((ops.OUT.with_suffix("") / (pid + ".geojson")).read_text())
    with pytest.raises(ValueError):
        check.check_site(
            s,
            ops.capacity.sources()[pid],
            inputs.cached_payload(inputs.CAPACITY_NEW_SITES)["sites"][pid],
            fc,
        )


def test_slide_and_threshold():
    chain = np.arange(0.0, 61, 3)
    z = np.minimum(chain, 30) * 0.5
    stats = ops.grade_table(chain, z)
    assert stats["review"] and stats["share_le25"] == 0.5
    assert stats["steepest_30"]["start_m"] == 0
    assert stats["steepest_30"]["degrees"] == pytest.approx(np.degrees(np.arctan(0.5)))
    with pytest.raises(ValueError, match="gap"):
        ops.grade_table(chain, z * np.nan)


def test_guard(tmp_path, monkeypatch):
    # Do not touch the real run directory or require extra space in CI.
    monkeypatch.setattr(ops.view.shutil, "disk_usage", lambda _: SimpleNamespace(free=2**31))
    monkeypatch.setattr(ops, "Path", lambda _: tmp_path / "sr107")
    folder = tmp_path / "sr107"
    with ops.guarded(folder):
        for url in (
            "https://www.geospatial.jp/ckan/",
            "https://example.org/moj.zip",
            "https://cyberjapandata.gsi.go.jp/xyz/dem1a_png/17/0/0.png",
            "https://cyberjapandata.gsi.go.jp/xyz/dem_png/14/0/0.png",
        ):
            with pytest.raises(ValueError, match="network denied"):
                urllib.request.urlopen(url)
        for layer in ("dem5a_png", "dem_png"):
            ops.view.allowed(ops.lidar.dem.GSI.format(layer=layer, z=15, x=0, y=0))
        with socket.socket() as sock, pytest.raises(ValueError, match="network denied"):
            sock.connect(("localhost", 80))
        with pytest.raises(ValueError, match="nonlocal"):
            subprocess.run(["curl", "localhost"])
        assert ops.view.MAX_CACHE == 100_000_000
        assert ops.view.LIMIT == 500_000_000
    assert not folder.exists()
    monkeypatch.setattr(ops.view.shutil, "disk_usage", lambda _: SimpleNamespace(free=2**31 - 1))
    with pytest.raises(ValueError, match="under 2 GiB"), ops.guarded(folder):
        pytest.fail("must abort")
