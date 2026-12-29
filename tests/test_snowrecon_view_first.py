"""Run 104 must stay reproducible without opening field caches in CI."""

import socket
import subprocess
import sys
import urllib.request
from pathlib import Path
from types import SimpleNamespace
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import snowrecon_view_first as v
import check_snowrecon_view_first as checker


def test_guard(monkeypatch):
    monkeypatch.setattr(urllib.request.OpenerDirector, "open", lambda *_: "allowed")
    prefix = "https://cyberjapandata.gsi.go.jp/xyz/"
    with v.guard():
        for layer in ["dem5a_png", "dem_png"]:
            assert urllib.request.urlopen(prefix + layer + "/15/1/2.png") == "allowed"
        for url in [
            "https://www.geospatial.jp/ckan/",
            "https://moj.go.jp/",
            prefix + "dem1a_png/17/1/2.png",
            prefix + "dem5a_png/17/1/2.png",
            prefix + "dem_png/15/1/2.png?redirect",
            prefix + "dem_png/14/1/2.png",
        ]:
            with pytest.raises(ValueError, match="denied"):
                urllib.request.urlopen(urllib.request.Request(url))
        with socket.socket() as sock, pytest.raises(ValueError, match="denied"):
            sock.connect(("localhost", 80))
        with pytest.raises(ValueError, match="subprocess"):
            subprocess.run(["git", "fetch"])


def test_limits(tmp_path, monkeypatch):
    folder = tmp_path / "scratch"
    monkeypatch.setenv("SNOWRECON_SCRATCH", str(folder))
    monkeypatch.setattr(
        v.shutil, "disk_usage", lambda _: SimpleNamespace(free=2**31 - 1)
    )
    with pytest.raises(ValueError, match="free"), v.workspace():
        pytest.fail()
    monkeypatch.setattr(v.shutil, "disk_usage", lambda _: SimpleNamespace(free=2**31))
    monkeypatch.setattr(v, "LIMIT", 1)
    with pytest.raises(ValueError, match="scratch cap"), v.workspace() as t:
        (folder / "cache").write_bytes(b"12")
        t.account()
    assert not folder.exists()
    monkeypatch.setattr(v, "MAX_CACHE", 1)
    monkeypatch.setattr(v.fringe, "download", lambda _: b"12")
    with pytest.raises(ValueError, match="z15 cap"), v.workspace() as t:
        t.tile(15, 0, 0)
    assert not folder.exists()


def test_native_partial_and_drift(monkeypatch, tmp_path):
    budget = v.LocalBudget({"17/1/2": "pin"})
    assert not budget.reserve({(1, 2), (2, 2)})
    assert budget.missing == {"17/2/2"} and budget.used == 0
    assert budget.reserve({(1, 2)})
    p = tmp_path / "tile"
    p.write_bytes(b"changed")
    monkeypatch.setattr(v, "native_path", lambda _: p)
    loader = v.offline_loader(budget.verified)
    with pytest.raises(ValueError, match="drift"):
        loader(1, 2, 17)
    with pytest.raises(ValueError, match="uncertified"):
        loader(2, 2, 17)


def test_priority():
    row = dict(
        clear=["yotei"],
        margin_cm=2,
        km={"niseko": 5},
        relief=200,
        road="osm",
        fingerprint="x",
    )
    for change in [
        dict(clear=["furano"]),
        dict(margin_cm=1),
        dict(km={"niseko": 6}),
        dict(relief=199),
        dict(road=None),
    ]:
        assert v.rank_key(row) < v.rank_key(dict(row, **change))
    assert v.rank_key(dict(row, clear=["furano", "niseko"])) < v.rank_key(row)


def test_published():
    checker.check()


def test_surface_digest_requires_every_tile(monkeypatch, tmp_path):
    import hashlib
    import numpy as np

    keys = ["17/1/1", "17/2/1"]
    monkeypatch.setattr(v, "keys", lambda _: keys)
    monkeypatch.setattr(v, "native_path", lambda key: tmp_path / key.replace("/", "-"))
    monkeypatch.setattr(
        v.b.core,
        "read_tile",
        lambda p, japan: np.frombuffer(p.read_bytes(), dtype="<f8"),
    )
    h = hashlib.sha256()
    for key in keys:
        path = v.native_path(key)
        path.write_bytes(np.zeros((2, 2), dtype="<f8").tobytes())
        h.update((key + ":").encode() + path.read_bytes())
    assert set(v.surface_pins(None, h.hexdigest())) == set(keys)
    path.write_bytes(np.ones((2, 2), dtype="<f8").tobytes())
    assert not v.surface_pins(None, h.hexdigest())
    path.unlink()
    assert not v.surface_pins(None, h.hexdigest())


def test_screen_unknown_and_margin(monkeypatch):
    monkeypatch.setattr(v.resorts, "highest", lambda *args: (0, 0, 0))
    monkeypatch.setattr(v.resorts, "clearance", lambda source, target, sample: target)
    monkeypatch.setattr(v, "near_road", lambda *args: None)
    monkeypatch.setattr(v, "keys", lambda _: ["17/1/2"])
    from shapely.geometry import box

    for margin, gate in [
        (None, "view_unknown"),
        (4.999999, "blocked"),
        (5, "dem1a_pending"),
    ]:
        row = dict(lots=["lot"], codes=["mesh"])
        v.screen(
            "town",
            box(0, 0, 1, 1),
            row,
            {"mesh": 0},
            {"yotei": dict(point=margin)},
            {},
            None,
            {},
        )
        assert row["gate"] == gate
    assert row["missing"] == row["keys"]


def test_discretion_does_not_promote_or_demote():
    def row(value, gate):
        return dict(
            margins=dict(furano=None, yotei=value),
            clear=["yotei"] if value is not None and value >= 5 else [],
            gate=gate,
        )

    rows = [row(x, "dem1a_pending") for x in (None, -0.001, 0, 4.999999, 5, 10, 10.001)]
    assert v.classify_views(rows) == ["furano"]
    assert [bool(r["discretion"]) for r in rows] == [
        False,
        False,
        True,
        True,
        True,
        True,
        False,
    ]
    assert [r["gate"] for r in rows] == ["view_unknown"] + ["blocked"] * 3 + [
        "dem1a_pending"
    ] * 3
    assert rows[3]["discretion"]["yotei"] < 0
    assert rows[4]["discretion"]["yotei"] == 0
    assert all("rank" not in r for r in rows)
    assert v.classify_views(rows[:1]) == ["furano", "yotei"]
    assert rows[0]["gate"] == "view_unknown"


def test_published_review_band():
    from collections import Counter

    d = v.inputs.cached_payload(v.inputs.VIEW_FIRST)
    assert d["unavailable_targets"] == ["furano"]
    assert Counter(r["gate"] for r in d["rows"]) == dict(
        blocked=43, view_unknown=24, road=1, dem1a_pending=10
    )
    assert sum(len(r["discretion"]) for r in d["rows"]) == 49
    assert sum(bool(r["discretion"]) and "rank" not in r for r in d["rows"]) == 19
