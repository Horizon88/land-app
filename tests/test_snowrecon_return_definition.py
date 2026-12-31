"""Run 135 controls, terrain invariants and publication checks."""

from pathlib import Path
import hashlib, sys
import numpy as np
import pytest
from rasterio.transform import from_origin

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import snowrecon_return_definition as r
import check_snowrecon_return_definition as verify


def test_published():
    verify.check()


@pytest.mark.parametrize(
    "m,p25,expect",
    [
        (150, 135, "pass"),
        (145, 135, "discretion"),
        (150, 130, "discretion"),
        (144.999999, 135, "fail"),
        (149, 134, "fail"),
        (None, None, "pending"),
    ],
)
def test_margins(m, p25, expect):
    assert r.classify(m, p25) == expect


def test_selection():
    t = {r.key(k): dict(positive=0, negative=0) for k in r.GRID}
    t["D0"] = dict(negative=1)
    t["D2"] = dict(positive=34, negative=3)
    assert r.choose(t, True) == "D2"
    assert r.choose(t, False) == "D1"
    t["D2"]["negative"] = 4
    assert r.choose(t, True) == "D1"
    t["7-2-10"] = dict(positive=34, negative=2)
    assert r.choose(t, True) == "7-2-10"


def strip(angles):
    # A single row of anchors forces cardinal moves only.
    g = r.sh.box(-0.1, -0.1, 10 * len(angles) + 0.1, 0.1)
    z = -np.r_[0, np.cumsum(10 * np.tan(np.radians(angles)))]
    grid = np.tile(
        np.interp(np.arange(10 * len(angles) + 1), np.arange(len(z)) * 10, z), (3, 1)
    )
    # Anchor only at the prescribed cuts. Shifting a chord across the
    # boundary would otherwise average a break together with a good step.
    gr = r.graph(g)
    bits, xy, y, x = gr
    discard = xy[:, 0] % 10 != 0
    bits[y[discard], x[discard]] = 0
    return r.solve(gr, grid, from_origin(-0.5, 1.5, 1, 1), [r.STRICT, r.DEFAULT], True)


def test_break_and_credit():
    q = strip([20] * 6 + [12] * 3 + [20] * 6)
    assert q["D1"]["length"] == 60
    assert q["D2"]["length"] == 150
    assert q["D2"]["m"] == pytest.approx(120 * np.tan(np.radians(20)))
    for gap in ([12] * 4, [31], [-1], [9]):
        assert strip([20] * 10 + gap + [20] * 10)["D2"]["length"] == 100
    assert strip([20] * 5 + [12] * 3 + [20] * 5)["D2"]["length"] == 50


def test_thin_hole():
    # A sub-pixel gap inside the polygon must still cut a 10 m chord.
    g = r.sh.box(-40, -40, 40, 40).difference(r.sh.box(4.1, -0.1, 4.2, 0.1))
    bits, xy, y, x = r.graph(g)
    j = np.where((xy == 0).all(axis=1))[0][0]
    assert not (bits[y[j], x[j]] & 1)


def test_flood():
    from scipy import ndimage

    rng = np.random.default_rng(135)
    for _ in range(10):
        a = rng.random((50, 53))
        mask = a > 0.45
        lab, n = ndimage.label(mask)
        ix = np.arange(1, n + 1)
        expected = (ndimage.maximum(a, lab, ix) - ndimage.minimum(a, lab, ix)).max()
        assert r.fast_span()(a.ctypes.data, mask.ctypes.data, 53, a.size) == expected


def test_unchanged():
    pins = {
        "docs/snowrecon_score_sources.json": "ed25e8f7d614c6cd7f47cc9f7b687eeb029251bae8e1cee075f3cc5be02fc4df",
        "docs/snowrecon_score_precedence.md": "98fd6b49b6ea77a8010e66fa864b6cd56699492438c3b90a1e58003f2d08dfd9",
        "docs/snowrecon_lands.js": "20baad05d0f26a8a2faac61c3e3c8792d4fc57c919343887aceee85d0091d49b",
        "scripts/snowrecon_lidar.py": "1da966f62f137630c288704766b6494db9eda2346cd116d28cea2718a87b8717",
        "scripts/snowrecon_terrain.py": "e9925a0d3bcd5c3d68b15ff5e70e150d560cdf8e78458718c4cea4b018bf9a69",
    }
    for name, digest in pins.items():
        assert hashlib.sha256((r.ROOT / name).read_bytes()).hexdigest() == digest


def test_profile_lower_bound():
    for m in (0, 144.99, 145, 149.999999):
        assert r.profile_verdict(m) == "pending"
        assert f"pending (lower bound {m} m)" in r.profile_note({"D1": m})
    assert r.profile_verdict(150) == "pass (single-profile lower bound)"
