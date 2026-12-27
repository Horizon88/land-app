"""Offline regressions for the Run 54 shared helpers."""
from pathlib import Path
import shutil
import subprocess
import sys

from PIL import Image
from pyproj import Geod
import pytest
from shapely.geometry import LineString, box

from scripts import snowrecon_core as core, snowrecon_dem as dem


# Native RGB pixels (column 123, row 87) from the resort and terrain PNG
# caches. Store only the observed pixel and reconstruct a sparse tile in CI.
@pytest.mark.parametrize("key,lon,lat,rgb,expected", [
    ("dem5a_png-15-29119-12080", 139.9161887169, 42.6796748841, (0, 56, 164), 145.0),
    ("dem5a_png-15-29120-12081", 139.9271750450, 42.6715977039, (0, 129, 249), 332.73),
    ("dem_png-14-14559-6040", 139.9105024338, 42.6769142473, (0, 74, 240), 191.84),
    ("terrarium-15-6020-11572", -113.8570046425, 46.6468583797, (134, 70, 201), 1606.78515625),
    ("terrarium-15-5624-11805", -118.2075905800, 44.8609946814, (136, 117, 167), 2165.65234375),
])
def test_cached_elevation(tmp_path, monkeypatch, key, lon, lat, rgb, expected):
    monkeypatch.setenv("SNOWRECON_DEM_CACHE", str(tmp_path))
    monkeypatch.setattr(dem, "_raw", {})
    monkeypatch.setattr(dem, "fetch", lambda *a, **kw: pytest.fail("network on cache hit"))
    tile = Image.new("RGB", (256, 256), (128, 0, 0))
    if key.startswith("dem_png"):
        tile.save(tmp_path / "dem5a_png-15-29118-12080.png")  # GSI void
    tile.putpixel((123, 87), rgb)
    tile.save(tmp_path / (key + ".png"))
    core.dem_tile.cache_clear()
    try:
        assert core.elev_at(lon, lat) == pytest.approx(expected, abs=1e-9)
    finally:
        core.dem_tile.cache_clear()


@pytest.mark.parametrize("lon,lat,epsg", [(140.7, 42.9, 32654), (-114.35, 48.48, 32611)])
def test_projection(lon, lat, epsg):
    lot = box(lon, lat, lon + .01, lat + .01)
    assert core.local_crs(lot) == epsg
    back = core.from_metres(core.to_metres(lot, epsg), epsg)
    geod = Geod(ellps="WGS84")
    for a, b in zip(lot.exterior.coords, back.exterior.coords):
        assert geod.inv(*a, *b)[2] < .01


def test_sampling():
    line = LineString([(140, 43), (140.001, 43)])
    assert core.sample_line(line, 50, lambda x, y: x) == pytest.approx([140, 140.00061, 140.001])
    assert core.sample_polygon(box(140, 43, 140.001, 43.001), 500,
                               sample=lambda x, y: y) == pytest.approx([43.0005])
    with pytest.raises(ValueError):
        core.sample_polygon(line.buffer(.01), 0)


def test_distances():
    assert core.hav_km((0, 0), (0, 1)) == pytest.approx(111.194927)
    assert core.hav_km((51.5074, -.1278), (40.7128, -74.006)) == pytest.approx(5570.22, abs=.01)
    assert core.hav_km((43, 140), (43, 140)) == 0


def test_overpass_fallback_and_cache(monkeypatch, tmp_path):
    calls = []

    def post(endpoint, query, timeout):
        calls.append(endpoint)
        if endpoint == core.OVERPASS[0]:
            raise TimeoutError
        return {"elements": []}

    monkeypatch.setattr(core, "post", post)
    monkeypatch.setattr(core.time, "sleep", lambda _: None)
    for _ in range(2):
        assert core.overpass("out;", cache=tmp_path) == {"elements": []}
    assert calls == [core.OVERPASS[0]] * 3 + [core.OVERPASS[1]]


@pytest.mark.parametrize("code", [
    "def tile_xy(lat, lon, z): pass",
    "def haversine(a, b): pass",
    "def distance(x): return 12742 * asin(sin(x) * cos(x))",
    "URL = 'https://overpass-api.de/api/interpreter'",
    "def decode_terrarium(arr): pass",
    "def tile(r, g, b): return r * 256 + g + b / 256 - 32768",
])
def test_planted_duplicate(tmp_path, code):
    checker = Path(__file__).resolve().parents[1] / "scripts/check_snowrecon_core_usage.py"
    shutil.copy(checker, tmp_path)
    (tmp_path / "snowrecon_planted.py").write_text(code)
    result = subprocess.run([sys.executable, checker.name], cwd=tmp_path, capture_output=True, text=True)
    assert result.returncode == 1
    assert "snowrecon_planted.py:1: duplicate" in result.stderr


def test_forest_keeps_native_z13(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "scripts"))
    import snowrecon_forest as forest

    calls = []
    monkeypatch.setattr(forest, "dem_tile", lambda x, y, z: calls.append((x, y, z)))
    assert forest.elev_at(139.9161887169, 42.6796748841) is None
    assert calls == [(7279, 3020, 13)]


def test_overpass_does_not_cache_partial_results(tmp_path, monkeypatch):
    monkeypatch.setattr(core.time, "sleep", lambda _: None)
    monkeypatch.setattr(core, "post", lambda *args, **kwargs: {"remark": "timeout", "elements": []})
    with pytest.raises(ValueError, match="incomplete"):
        core.overpass("out;", cache=tmp_path)
    assert not list(tmp_path.iterdir())


def test_publicland_keeps_zone_11_for_arrays():
    from scripts import snowrecon_publicland
    from shapely.geometry import Point

    points = [Point(-117, 45), Point(-110, 45)]
    west, east = snowrecon_publicland.project(points, 4326)
    assert west.x == pytest.approx(500000)
    assert east.x > 1000000  # Same zone even across a UTM boundary.
    assert west.equals(snowrecon_publicland.project(points[0], 4326))


@pytest.mark.parametrize("error", [ConnectionResetError, "incomplete"])
def test_interrupted_post(monkeypatch, tmp_path, error):
    from http.client import IncompleteRead
    from io import BytesIO
    from unittest.mock import Mock

    failure = IncompleteRead(b"{") if error == "incomplete" else error()
    response = BytesIO()
    response.read = Mock(side_effect=failure)
    open_url = Mock(side_effect=[response, BytesIO(b'{"elements":[]}')])
    monkeypatch.setattr(core.urllib.request, "urlopen", open_url)
    monkeypatch.setattr(core.time, "sleep", lambda _: None)
    assert core.overpass("out;", cache=tmp_path) == {"elements": []}
    assert open_url.call_count == 2


def test_cache_age(monkeypatch, tmp_path):
    from unittest.mock import Mock

    now = 100
    monkeypatch.setattr(core.time, "time", lambda: now)
    post = Mock(return_value={"elements": []})
    monkeypatch.setattr(core, "post", post)
    core.overpass("out;", cache=tmp_path)
    now += 6 * 86400
    core.overpass("out;", cache=tmp_path)
    now += 2 * 86400
    core.overpass("out;", cache=tmp_path, max_age=None)
    assert post.call_count == 1
    core.overpass("out;", cache=tmp_path)
    assert post.call_count == 2
    now += 11
    core.overpass("out;", cache=tmp_path, max_age=10)
    assert post.call_count == 3


@pytest.mark.parametrize("url", ["https://example.org", "http://example.org/api/interpreter",
                                 "https:///api/interpreter", "https://example.org/api/other"])
def test_invalid_mirror(url, monkeypatch, tmp_path):
    monkeypatch.setattr(core, "OVERPASS", [url])
    monkeypatch.setattr(core.urllib.request, "urlopen", lambda *a, **kw: pytest.fail("network"))
    with pytest.raises(ValueError, match="mirror"):
        core.overpass("out;", cache=tmp_path)
