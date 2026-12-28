"""Run 85. Synthetic keys only, never commit source rows."""
import sys
from pathlib import Path
from unittest.mock import patch
import pytest

with patch.object(sys, "path", [str(Path(__file__).resolve().parents[1]/"scripts"), *sys.path]):
    import snowrecon_iwate_shinrinbo as iw


def test_keys():
    assert iw.key("大字例", "１２３") == iw.key("例", "123")
    for number in ("123-4", "123の4", "１２３－４"):
        assert iw.key("例", number) == ("例", "123-4")
    assert iw.key("", "123") is None
    assert iw.key("例", "123ほか") is None
    assert iw.key("例", "123") != iw.key("別", "123")


def test_disqualifying_part():
    assert iw.flags([("04", "", "", "", ""), ("", "", "", "", "")]) == (True, False)
    assert iw.flags([("", "13", "", "11", "")]) == (True, True)
    assert iw.flags([("", "", "1", "", "")]) == (False, False)
    with pytest.raises(ValueError):
        iw.flags([("unknown", "", "", "", "")])


def test_no_inference_from_unjoined_land():
    assert iw.disposition(False, False, False, False, False) == "registry"
    assert iw.disposition(False, False, False, True, False) == "clear"
    assert iw.disposition(True, False, False, True, True) == "blocked"
    assert iw.disposition(False, True, False, False, True) == "blocked"
    assert iw.disposition(False, False, True, False, True) == "blocked"
    assert not iw.enough(0, 0) and not iw.enough(89, 100) and iw.enough(90, 100)


def test_report():
    iw.validate()


def test_unreviewed_inputs_stop(tmp_path, monkeypatch):
    monkeypatch.setattr(iw, "CACHE", tmp_path)
    for name in iw.TERMS:
        (tmp_path / name).write_bytes(b"changed")
        with pytest.raises(ValueError, match="unverified source"):
            iw.fetch(name, iw.read(iw.inputs.IWATE_SOURCES)[name])


def test_public_context_contains_no_register_fields():
    data = iw.validate()
    for town in data["towns"].values():
        assert set(town) == set("name total public snow plan joined agreement sample overlap".split())
        assert not iw.enough(town["joined"], town["plan"])
    for site in data["sites"].values():
        assert set(site) == {"code", "features"}
        for feature in site["features"]:
            assert set(feature) == ({"geometry", "kind", "地番"} if feature["kind"] == "lot"
                                    else {"geometry", "kind"})
    assert not any(r.get("pref_forest_basis") == "iwate-shinrinbo"
                   for r in iw.read(iw.inputs.BATCH)["plots"].values())
