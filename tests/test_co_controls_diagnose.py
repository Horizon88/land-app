"""Replay the Colorado join experiment from the committed evidence only."""

import json
from pathlib import Path
import sys
from unittest.mock import patch

with patch.object(sys, "path", [str(Path(__file__).resolve().parents[1] / "scripts"), *sys.path]):
    import snowrecon_co_controls_diagnose as co

data = json.loads(co.OUT.read_bytes())
audit = data["audit"]


def test_offline_replay(monkeypatch):
    def forbidden(*args, **kwargs):
        raise AssertionError("Unexpected network, station fetch or file change")

    monkeypatch.setattr(co.sl, "fetch", forbidden)
    monkeypatch.setattr("socket.socket.connect", forbidden)
    monkeypatch.setattr(Path, "write_text", forbidden)
    monkeypatch.setattr(Path, "write_bytes", forbidden)
    config = json.dumps(co.us.CFG)
    assert co.us.file_digest(co.SOURCE) == data["source_sha256"]["controls"]
    rows = json.loads(co.SOURCE.read_bytes())["tests"]
    result = co.diagnose(audit["sites"], audit["records"], rows)
    assert all(data[key] == v for key, v in result.items())
    assert json.dumps(co.us.CFG) == config
    assert len(rows) == 15
    assert data["blocked"] == ["Monarch Mountain", "Wolf Creek"]
    assert not data["ready_for_rerun"]
    for name in data["blocked"]:
        r = data["controls"][name]
        assert r["diagnostic"] == r["r0"]
        assert r["r0"]["r2_margin"] < 0 and r["r0"]["floor_m"] is None
    assert data["terrain_pending"] == ["Telluride", "Purgatory"]
    for name in data["terrain_pending"]:
        r = data["controls"][name]
        assert r["diagnostic"]["vertical_gate"]["pass"]
        assert r["diagnostic"]["floor_tier"] == "unverified"
        assert r["diagnostic"]["n"] == r["r0"]["n"] + 1


def test_unique_elevation_filter():
    sites = {"a": dict(point=[0, 0], elev_m=100)}
    records = {"first": dict(point=[0, 0], elev_m=130), "second": dict(point=[0, 0], elev_m=130.00001)}
    assert co.joins(sites, records)[0] == {}
    for order in (records, dict(reversed(list(records.items())))):
        assert co.joins(sites, order, True)[0] == {"a": "first"}
    records["second"]["elev_m"] = 100
    assert co.joins(sites, records, True)[0] == {}
    assert co.joins(sites, {"only": dict(point=[0, 0], elev_m=200)}, True)[0] == {"a": "only"}
    assert co.joins(sites, {"far": dict(point=[1, 1], elev_m=100)}, True)[0] == {}


def test_station_evidence():
    assert len(audit["sites"]) == 118 and len(audit["records"]) == 115
    assert len(audit["r0"]) == 112
    assert audit["changes"] == {"387:CO:SNTL": "USS0007M35S"}
    assert audit["ambiguous"] == list(audit["changes"])
    assert len(audit["unjoined"]) == audit["awdb_needed"] == 5
    assert all(not audit["candidates"][k] for k in audit["unjoined"])
    for key, r in audit["records"].items():
        if r["metric"]:
            assert r["metric"]["id"] == key
            assert r["metric"]["years"] == r["complete_seasons"][-co.sl.SEASONS :]
        assert len(r["sha256"]) == 64
    assert data["disk_preflight_bytes"] >= 5 * 2**30
    assert not any(t in co.OUT.read_text().lower() for t in ("owner", "address", "mailing", "@"))


def test_builder_writes_only_diagnosis(monkeypatch):
    writes = []

    def forbidden(*args, **kwargs):
        raise AssertionError("Unexpected request")

    monkeypatch.setattr("socket.socket.connect", forbidden)
    monkeypatch.setattr(co.sl, "fetch", forbidden)
    monkeypatch.setattr(co, "audit", lambda folder: (audit["sites"], audit["records"], {}))
    monkeypatch.setattr(co, "guard", lambda: data["disk_preflight_bytes"])
    monkeypatch.setattr(Path, "write_text", lambda p, s: writes.append(p))
    monkeypatch.setattr(Path, "write_bytes", forbidden)
    co.build(co.OUT.parent)
    assert writes == [co.us.ROOT / "data/snowrecon_us_co_controls_diagnosis.json"]
