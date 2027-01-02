"""Offline evidence and viewer registration."""

import json
import sys
from pathlib import Path
from unittest.mock import patch

import pytest

with patch.object(sys, "path", [str(Path("scripts").resolve()), *sys.path]):
    import snowrecon_dossiers
    import snowrecon_peaks118 as peaks
    import snowrecon_probe118 as probe
    import snowrecon_salmon118 as lane
    from check_snowrecon_story import safe


def test_permissions():
    s = lane.us("salmon118/sources")
    assert s["decision"] == "NO-GO" and s["lookups"] == 0 and s["cap"] == 200
    log = s["requests"]
    assert all(r["free"] >= 6 * 2**30 for r in log)
    assert sum(r["bytes"] for r in log) < 0.3 * 2**30
    assert all(log[i]["epoch"] - log[i - 1]["epoch"] >= 10 for i in range(1, 4))
    assert [r["http"] for r in log[:4]] == [404, 200, 403, 403]
    assert not probe.elko_allowed([], False)
    for r in [
        {"http": 403},
        {"http": 429},
        {"http": 200, "captcha": True},
        {"http": 200, "login": True},
    ]:
        assert not probe.elko_allowed([r], True)
    ok = {"http": 200, "epoch": 0}
    assert not probe.elko_allowed([ok] * 200, True)
    with patch.object(probe.time, "time", return_value=10):
        assert probe.elko_allowed([ok], True)
        assert not probe.elko_allowed([ok], True, 11)
    assert not probe.same_record((1, (1,)), (2, (1,)))
    assert not probe.same_record((None, (1,)), (None, (1,)))


def test_disk(tmp_path, monkeypatch):
    root = tmp_path / "lane"
    root.mkdir()
    monkeypatch.setattr(probe, "W", root)
    with pytest.raises(ValueError):
        probe.clean(root / "a")
    (root / ".lane-usac").touch()
    (root / "link").symlink_to(tmp_path)
    for p in [root, root / "link", root / "link" / "shared", tmp_path / "shared"]:
        with pytest.raises(ValueError):
            probe.clean(p)
    with (
        patch.object(probe, "free", return_value=5 * 2**30),
        patch.object(probe.requests, "get") as get,
    ):
        with pytest.raises(RuntimeError):
            probe.fetch("test", "https://example.org")
        get.assert_not_called()


def test_desk():
    rows = lane.us("salmon118/layouts")
    assert len(rows) == 210 and sum("catalog" in r for r in rows) == 10
    assert all(
        not r["candidate"] and not r["measured"] and not r["discretion"] for r in rows
    )
    assert not lane.connected([0, 1], [(0, 1, 0)])
    assert lane.gate.floor_status({"r2": 0.5, "n": 5}) == "floor_near_miss"
    assert len(rows[:40]) == len(lane.us("id95/Salmon/corridors"))
    assert all(r["county"] not in ["Boise", "Valley"] for r in rows)
    for r in rows:
        if "catalog" in r:
            assert r["catalog"]["valid_cells"] is None
    with patch.dict(sys.modules, {"snowrecon_dossiers": snowrecon_dossiers}):
        assert json.loads(json.dumps(lane.desk() + [lane.archive()])) == [
            {k: v for k, v in r.items() if k != "catalog"} for r in rows
        ]
    assert sum(r["prior_blocks"] for r in lane.us("salmon118/forest")) == 562


def test_peaks():
    rows = lane.us("peaks118/peaks")
    assert rows == lane.data("snowrecon_us_peaks118/peaks")
    assert len(rows) == len(peaks.points()) == 41
    assert rows[-1]["excluded"]
    for r, v in zip(rows, peaks.points()):
        n = r["nearest"]
        assert r["centroid"] == v["point"]
        az, _, d = peaks.geo.inv(*r["centroid"], *n["point"])
        assert (
            d == pytest.approx(n["distance_m"])
            and d <= 10000
            and n["bearing_deg"] == pytest.approx(az % 360)
        )
        assert n["elevation_m"] > 0 and n["gnis"].isdigit()
        assert bool(r["photos"]) == (r["status"] == "photo_link")
        for p in r["photos"]:
            assert (
                p["title"] == "Elk Mountain (Wyoming) oblique aerial"
                and p["credit"] == "Doc Searls"
            )
            assert p["licence"] == "https://creativecommons.org/licenses/by/2.0/"
            assert (
                p["url"] == "https://commons.wikimedia.org/w/index.php?curid=23442550"
            )


def test_targets():
    targets = probe.read("docs/dossiers/targets.json")["parcels"]
    for name, key in [("salmon118", "layouts"), ("peaks118", "peaks")]:
        for f in (lane.U / name).glob("*.json"):
            safe(probe.read(f))
        rows = lane.us(name + "/" + key)
        refs = probe.read("docs/dossiers/us-" + name + ".json")
        assert len(rows) == len(refs)
        for r in refs:
            assert targets[r["label"]] == [
                "dossier-us-" + name,
                "D-us-" + name + "-" + r["id"],
            ]
