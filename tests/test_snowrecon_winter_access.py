from pathlib import Path
from unittest.mock import patch
import sys
import pytest
import shapely as sh

with patch.object(sys, "path", [str(Path(__file__).resolve().parents[1] / "scripts"), *sys.path]):
    import snowrecon_winter_access as w


def test_preserved_site_profiles_and_source_decisions():
    # Frozen at 6153d4c4, excluding build stamps.
    for deck, expected in [
        (w.WEST, "0f792df616c9b05abe1a74011859c7813ebf52766333ce4ae6e4fbb2a3dd8e53"),
        (w.PNW, "7a83eb92164642584db2312d47c7f0207fd15547c09a2772d13037db6a6981e2"),
    ]:
        rows = w.a.read(w.OUT / deck / "index.json")["rows"]
        assert (
            w.a.digest(
                [[r[k] for k in ("snowrecon_id", "passed", "gates", "tier", "calibration")] for r in rows]
            )
            == expected
        )
    assert (
        w.a.digest(w.a.read(w.profiles.FILE)["sites"])
        == "baeaba705c9bd2f23785b0fbda67967084160ac5d7b53daf7f1d6c60889579b8"
    )


def test_published_paths():
    w.check()
    for deck, count in [(w.WEST, 17), (w.PNW, 3)]:
        data = w.a.read(w.ROOT / w.product(deck))
        assert len(data["paths"]) == count
        for path in data["paths"]:
            assert path["segments"]
            cited = {
                s["name"]
                for s in path["sources"]
                if s["role"] == "maintenance" and s["url"] and s["query"] and s["hits"]
            }
            if path["access_winter_status"] == "plowed":
                assert cited and all(s["source"] in cited for s in path["segments"])
                assert path["boundary_gap_m"] == 0
            if not cited:
                assert path["access_winter_status"] == "unknown"
                assert path["nearest_published_plowed_m"] is None


def test_full_coverage_and_gap():
    info = dict(
        name="MDT", role="maintenance", hits=1, url=w.profiles.MDT, query={"where": w.LAYERS["MDT"][1]}
    )
    segments = [dict(length_m=10, source="MDT"), dict(length_m=25, source="MDT")]
    assert w.verdict(segments, info, 0) == ("plowed", 0)
    for source in [
        None,
        dict(info, hits=0),
        dict(info, url=""),
        dict(info, query={}),
        dict(info, role="context"),
    ]:
        assert w.verdict(segments, source, 0) == ("unknown", None)
    assert w.verdict(segments, info, 2) == ("partly_plowed", 2)
    segments[0]["source"] = None
    assert w.verdict(segments, info, 2) == ("partly_plowed", 12)
    segments[1]["source"] = None
    assert w.verdict(segments, info, 0) == ("unknown", None)


def test_match_excludes_crossings_and_local_roads():
    road = sh.LineString([(0, 0), (300, 0)])
    cross = sh.LineString([(150, -150), (150, 150)])
    assert not w.match([("S1200", road)], [cross])
    assert not w.match([("S1400", road)], [road])
    assert w.match([("S1200", road)], [road])[0] == [(0, 300)]


def test_network_starts_at_boundary_and_takes_shorter_path():
    route = [
        ("S1400", sh.LineString([(-10, 0), (0, 0), (100, 0)])),
        ("S1400", sh.LineString([(0, 0), (0, 40), (100, 0)])),
        ("S1200", sh.LineString([(100, 0), (400, 0)])),
    ]
    poly = sh.box(-15, -5, -5, 5)
    result = w.approach(route, poly, [], None, lambda x, y: (x, y))
    assert result["local_m"] == pytest.approx(105)
    assert result["segments"][0]["line"][0] == [-5, 0]
    assert result["access_winter_status"] == "unknown"


def test_unverified_route_cannot_be_promoted():
    data = w.payload(w.product(w.WEST), w.a.read(w.ROOT / w.product(w.WEST)))
    path = next(p for p in data["paths"] if p["access_winter_status"] == "unknown")
    path["access_winter_status"] = "plowed"
    with pytest.raises(ValueError):
        w.validate(w.WEST, data)
