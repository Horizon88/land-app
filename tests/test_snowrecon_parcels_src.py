"""Small synthetic MOJ geometry, no registry data."""
import io
import json
import sys
import zipfile
from pathlib import Path
from unittest.mock import patch

import pytest
from shapely.geometry import mapping

with patch.object(sys, "path", [str(Path(__file__).resolve().parents[1] / "scripts"), *sys.path]):
    import check_snowrecon_privacy as privacy
    import snowrecon_parcel_compare as compare
    import snowrecon_parcels_src as parcels
    import snowrecon_scan as scan
    from snowrecon_inputs import parcel_source
    from snowrecon_shard import encode


def sample(system="公共座標12系"):
    def position(x, y):
        return (f"<GM_PointArray.column><GM_Position.direct><X>{x}</X><Y>{y}</Y>"
                "</GM_Position.direct></GM_PointArray.column>")

    return f"""<地図 xmlns="urn:test">
    <座標系>{system}</座標系>
    <GM_Point id="p"><X>0</X><Y>0</Y></GM_Point>
    <GM_Curve id="a"><GM_PointArray.column>
      <GM_Position.indirect><GM_PointRef.point idref="p"/></GM_Position.indirect>
    </GM_PointArray.column>{position(0, 200)}{position(100, 200)}</GM_Curve>
    <GM_Curve id="b">{position(0, 0)}{position(100, 0)}{position(100, 200)}</GM_Curve>
    <GM_Curve id="c"><GM_OrientablePrimitive.orientation>-</GM_OrientablePrimitive.orientation>
      <GM_OrientablePrimitive.primitive idref="b"/></GM_Curve>
    <GM_Surface id="s"><GM_Ring>
      <GM_CompositeCurve.generator idref="a"/><GM_CompositeCurve.generator idref="c"/>
    </GM_Ring></GM_Surface>
    <筆><形状 idref="s"/><ignored>discard-me</ignored></筆></地図>""".encode()


def archive(name, raw):
    stream = io.BytesIO()
    with zipfile.ZipFile(stream, "w") as z:
        z.writestr(name, raw)
    return stream.getvalue()


def test_public_plane_axis_order_and_cache(monkeypatch, tmp_path):
    raw = archive("inner.zip", archive("map.xml", sample()))
    g, = parcels.archive_polygons(raw)
    assert g.bounds == pytest.approx((142.25, 44, 142.25249, 44.0009), abs=0.00001)
    monkeypatch.setenv("SNOWRECON_PARCEL_SOURCE", "mojxml")
    key = (1, 2)
    path = parcels.tile_path(tmp_path, key)
    path.write_bytes(encode([mapping(g)]))
    assert b"discard-me" not in path.read_bytes()
    assert parcels.fude(tmp_path, key) == [g]
    assert list(parcels.tile(None, *key, tmp_path)) == [({}, g)]
    privacy.check_parcel_cache(tmp_path)
    rows = json.loads(path.read_bytes())
    rows[0]["properties"] = {}
    path.write_bytes(encode(rows))
    with pytest.raises(ValueError):
        privacy.check_parcel_cache(tmp_path)


def test_arbitrary_coordinates_ignored():
    assert not list(parcels.polygons(io.BytesIO(sample("任意座標系"))))


def test_no_silent_fallback(monkeypatch, tmp_path):
    monkeypatch.delenv("SNOWRECON_PARCEL_SOURCE", raising=False)
    assert parcel_source()["name"] == "amx2024"
    key = (1, 2)
    (tmp_path / "amx-1-2.json").write_bytes(encode([]))
    assert parcels.fude(tmp_path, key) == []
    monkeypatch.setenv("SNOWRECON_PARCEL_SOURCE", "mojxml")
    with pytest.raises(FileNotFoundError):
        parcels.fude(tmp_path, key)
    monkeypatch.setenv("SNOWRECON_PARCEL_SOURCE", "typo")
    with pytest.raises(ValueError):
        parcels.fude(tmp_path, key)


def test_dry_run_never_publishes(monkeypatch, capsys):
    monkeypatch.setenv("SNOWRECON_PARCEL_SOURCE", "mojxml")
    monkeypatch.setattr(sys, "argv", ["scan", "resort_belt"])
    with pytest.raises(SystemExit):
        scan.main()
    sys.argv.extend(["--dry-run", "--landuse-cache", "unused"])
    with patch.object(scan, "resolve", return_value={}), patch.object(scan, "boundaries"), \
            patch.object(scan, "search_area", return_value=({}, [])), \
            patch.object(scan, "discover"), patch.object(scan, "funnel", return_value=({}, [])), \
            patch.object(scan, "publish") as publish:
        scan.main()
        publish.assert_not_called()
    assert json.loads(capsys.readouterr().out.splitlines()[-1])["source"]["name"] == "mojxml"


@pytest.mark.parametrize("cached", [False, True])
def test_screen_refuses_xml_publication(monkeypatch, tmp_path, cached):
    monkeypatch.setenv("SNOWRECON_PARCEL_SOURCE", "mojxml")
    monkeypatch.setattr(scan.screen, "ROOT", tmp_path)
    if cached:
        monkeypatch.setenv("SNOWRECON_SCREEN_LOTS", str(tmp_path / "lots.json"))
    else:
        monkeypatch.delenv("SNOWRECON_SCREEN_LOTS", raising=False)
    output = tmp_path / scan.screen.SCREEN
    output.parent.mkdir()
    output.write_bytes(b"existing screen")
    with pytest.raises(ValueError, match="pinned to amx2024"):
        scan.screen.main()
    assert output.read_bytes() == b"existing screen"


def test_index_keeps_whole_geometry_and_distinguishes_empty(monkeypatch, tmp_path):
    monkeypatch.setenv("SNOWRECON_PARCEL_SOURCE", "mojxml")
    a, b, empty = (14600, 6000), (14601, 6000), (14602, 6000)
    polygon = compare.bounds(a).union(compare.bounds(b)).buffer(-0.001)
    compare.index_tiles([a, b, empty], [[polygon]], tmp_path)
    for key in (a, b):
        assert parcels.fude(tmp_path, key) == [polygon]
    assert parcels.fude(tmp_path, empty) == []
    privacy.check_parcel_cache(tmp_path)
    with pytest.raises(FileNotFoundError):
        parcels.fude(tmp_path, (14603, 6000))
    monkeypatch.setenv("SNOWRECON_PARCEL_SOURCE", "amx2024")
    with pytest.raises(ValueError):
        compare.index_tiles([a], [[polygon]], tmp_path)


def test_change_detects_equal_area_shift():
    from shapely.geometry import box
    original = box(0, 0, 100, 100)
    assert compare.change(original, original, box(1, 0, 101, 100)) == 2


def test_amx_cache_discards_properties(monkeypatch, tmp_path):
    monkeypatch.setenv("SNOWRECON_PARCEL_SOURCE", "amx2024")
    g, = parcels.polygons(io.BytesIO(sample()))
    with patch.object(parcels, "amx_tile", return_value=[({"ignored": "discard-me"}, g)]):
        assert parcels.fude(tmp_path, (1, 2))[0].equals(g)
    path = tmp_path / "amx-1-2.json"
    assert b"discard-me" not in path.read_bytes()
    privacy.check_parcel_cache(tmp_path)
    path.write_text('[{"type":"Point","coordinates":[0,0]}]')
    with pytest.raises(ValueError):
        privacy.check_parcel_cache(tmp_path)
