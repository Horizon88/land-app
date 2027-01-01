import sys
from pathlib import Path

sys.path[:0] = ["scripts", "data/gate76d"]
from baseline import hashes, D, read
import numpy as np
import shapely as sh
from affine import Affine
import pytest
import snowrecon_search_gate2_private as p


def test_normal():
    assert hashes() == read(D / "before.json") and len(hashes()) == 70


def test_private_edges():
    z = np.full((5, 40), np.nan)
    z[2, :] = np.arange(40) * 3.0
    t = Affine(10, 0, 0, 0, -10, 50)
    normal = list(p.gate.paths(z, t))
    assert normal

    def paths(g):
        return list(p.paths(z, t, private=g, source_sha256=p.source_hash(g)))

    assert paths(sh.box(0, 0, 400, 10)) == []
    assert paths(sh.Polygon()) == []
    with pytest.raises(ValueError):
        list(p.paths(z, t, private=sh.box(0, 0, 400, 10), source_sha256=""))
    # A public slit narrower than one pixel must break the path.
    g = sh.box(0, 0, 400, 50).difference(sh.box(199, 0, 201, 50))
    out = paths(g)
    assert out and out[0]["drop_m"] < normal[0]["drop_m"]
    for row in out:
        assert g.covers(sh.LineString(p.gate.rt.coords(t, row["cells"], z.shape)))
    assert list(p.gate.paths(z, t)) == normal


def test_strip():
    lot = sh.box(0, 0, 100, 100)
    cut = sh.box(95, 0, 100, 100)
    assert p.clip_lot(lot, {"pad": (cut, 5, 5)}).area == 9500
    for w, d in [(5.01, 5), (5, 5.01), (None, None)]:
        with pytest.raises(ValueError):
            p.clip_lot(lot, {"pad": (cut, 5, 5), "sma": (cut, w, d)})


def test_halo():
    t = Affine(10, 0, 0, 0, -10, 50)
    z = np.full((5, 40), np.nan)
    z[2, 1:20] = np.arange(19) * 3.0
    z[2, 20:] = 54 + np.arange(1, 21) * 6.0
    g = sh.box(0, 0, 200, 50)
    r = next(p.paths(z, t, private=g, source_sha256=p.source_hash(g)))
    assert r["top_m"] == 54 and p.gate.upper(z, t, r["cells"][0], None)["keep"]
    assert p.upper_extent(g).bounds == (-1000, -1000, 1200, 1050)
