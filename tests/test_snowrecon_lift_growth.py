import socket
import sys
import urllib.request
from pathlib import Path
from types import SimpleNamespace

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import check_snowrecon_lift_growth as checker
import snowrecon_lift_growth as g


def test_limits():
    t = g.lift
    assert (
        t.TBAR_MIN_LEN,
        t.TBAR_MAX_LEN,
        t.TBAR_MIN_GAIN,
        t.TBAR_MIN_AVG,
        t.TBAR_MAX_AVG,
        t.TBAR_MAX_PITCH,
        t.TBAR_MAX_CROSS,
        t.CLEARANCE,
    ) == (300, 1200, 80, 8, 27, 30, 8, 10)
    assert (g.MAX_ADDED, g.MAX_GROWTH, g.MAX_TRIALS) == (3, 0.5, 40)


def test_priorities_and_caps():
    pool = [
        ((n,), ["gap", "extension", "other", "large"][n], a)
        for n, a in enumerate([1, 2, 3, 6])
    ]
    choices = list(g.choose(pool, 10))
    assert choices == [
        ["gap"],
        ["gap", "extension"],
        ["gap", "other"],
        ["extension"],
        ["extension", "other"],
        ["other"],
    ]


def test_needs():
    seed = g.b.read(g.SOURCES)["seeds"][0]
    assert not g.improves(seed, {"needs": seed["needs"], "miss": None})
    fewer = seed["needs"][:-1]
    assert g.improves(seed, {"needs": fewer, "miss": None})
    assert not g.improves(seed, {"needs": fewer, "miss": True})
    assert not g.improves(seed, {"needs": ["verify-doyu"], "miss": None})


def test_disk(tmp_path, monkeypatch):
    folder = tmp_path / "scratch"
    monkeypatch.setenv("SNOWRECON_SCRATCH", str(folder))
    monkeypatch.setattr(
        g.shutil, "disk_usage", lambda path: SimpleNamespace(free=2**31 - 1)
    )
    with pytest.raises(ValueError, match="2 GiB"), g.workspace():
        pass
    monkeypatch.setattr(
        g.shutil, "disk_usage", lambda path: SimpleNamespace(free=2**31)
    )
    with pytest.raises(ValueError, match="scratch cap"), g.workspace() as t:
        with (folder / "test").open("wb") as f:
            f.truncate(g.LIMIT + 1)
        t.account()
    assert not folder.exists()


def test_network():
    prefix = "https://cyberjapandata.gsi.go.jp/xyz/"
    with g.guard():
        for url in [
            "https://www.geospatial.jp/",
            prefix + "dem1a_png/17/0/0.png",
            prefix + "dem_png/14/0/0.png",
            prefix + "rdcl/15/0/0.geojson",
        ]:
            with pytest.raises(ValueError, match="network denied"):
                urllib.request.urlopen(url)
        with socket.socket() as sock, pytest.raises(ValueError, match="network denied"):
            sock.connect(("127.0.0.1", 80))
        g.allowed(prefix + "dem5a_png/15/0/0.png")


def test_missing():
    limit = g.LocalBudget({})
    assert not limit.reserve([(1, 2)]) and limit.missing == {"17/1/2"}
    with pytest.raises(ValueError, match="uncertified"):
        g.offline_loader({})(1, 2, 17)


def test_offline_replay():
    checker.check()
