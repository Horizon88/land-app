import sys, subprocess
from pathlib import Path
import pytest
import numpy as np
from rasterio.transform import from_origin

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import snowrecon_crb_belt as b
import snowrecon_continuous_return as crb
import check_snowrecon_crb_belt as check


@pytest.mark.parametrize(
    "votes,ha,road,clear,resort,result",
    [
        (12, 3, 1000, True, False, "eligible"),
        (11, 3, 1, True, False, "agreement"),
        (16, 2.99999, 1, True, False, "base area"),
        (16, 3, 1000.001, True, False, "road"),
        (16, 3, None, True, False, "road"),
        (16, 3, 1, False, False, "base land not verified clear"),
        (16, 3, 1, True, True, "resort or club land"),
    ],
)
def test_station(votes, ha, road, clear, resort, result):
    assert b.station_gate(votes, ha, road, clear, resort) == result


@pytest.mark.parametrize(
    "kind",
    ["national forest", "ski-through only", "inside mapped ski area (OSM)", "blocked"],
)
def test_block(kind):
    assert not b.clear(dict(kind=kind, blocks=[]))


def test_cutoff():
    assert b.crb is crb and crb.MARGIN == 5
    assert crb.verdict("lidar_search", 150, 135) == "pass"
    assert crb.verdict("lidar_search", 145, 135) == "discretion"
    assert crb.verdict("lidar_search", 145, 134.9999) == "fail"
    assert b.clear(dict(kind="sliver_review", overlaps={"hoan": [10, 0.4, 5]}))
    assert not b.clear(
        dict(kind="sliver_review", overlaps={"hoan": [10, 0.4, 5.000001]})
    )


def test_impassable():
    g = crb.sh.box(0, 0, 600, 20)
    base = (596, 10)
    gr = crb.prepare(g, base)
    x = np.arange(320) * 2
    z = np.tile(np.maximum(0, 500 - x) * 0.36 + (600 - x) * 0.01, (12, 1))
    tf = from_origin(-1, 21, 2, 2)
    true = crb.search(gr, base, z, tf)["m"]
    assert true >= 150
    for distance in [100, 320, 550]:
        mask = np.zeros_like(gr[0], bool)
        mask[gr[2], gr[3]] = abs(gr[1][:, 0] - distance) < 10
        bound = crb.search(b.remove_unknown(gr, mask), base, z, tf)["m"]
        assert 0 <= bound < true


def test_unchanged():
    # Scope this branch invariant to Run 137. Future main commits can edit other products.
    branch = subprocess.check_output(
        ["git", "branch", "--show-current"], cwd=b.ROOT, text=True
    ).strip()
    if branch != "snowrecon/crb-belt-r137":
        assert b.r.read("crb_belt")["base"] == b.BASE
        return
    files = subprocess.check_output(
        ["git", "diff", "--name-only", b.BASE, "--"], cwd=b.ROOT, text=True
    ).splitlines()
    allowed = {
        "scripts/snowrecon_inputs.py",
        "scripts/check_snowrecon_privacy.py",
        ".github/workflows/snowrecon-checks.yml",
    }
    for path in files:
        assert (
            path in allowed
            or path.startswith("docs/evidence/run137/")
            or "snowrecon_crb_belt" in Path(path).name
        ), path


def test_reconcile():
    check.check()
