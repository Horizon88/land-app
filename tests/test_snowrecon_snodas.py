import gzip
import io
import json
from pathlib import Path
import re
import sys
import tarfile
from unittest.mock import patch

import numpy as np
import pytest

with patch.object(sys, "path", [str(Path(__file__).resolve().parents[1] / "scripts"), *sys.path]):
    import snowrecon_snodas_truth as truth

sn = truth.sn


def test_threshold_endianness_leap_day_and_missing(monkeypatch, tmp_path):
    assert sn.YEARS == tuple(range(2017, 2027))
    assert sum(len(list(sn.days(y))) for y in sn.YEARS) == 1212
    assert sn.date(2024, 2, 29) in sn.days(2024)
    monkeypatch.setattr(sn, "WIDTH", 4)
    monkeypatch.setattr(sn, "ROWS", slice(0, 1))
    monkeypatch.setattr(sn, "COLS", slice(0, 4))
    stream = io.BytesIO()
    with tarfile.open(fileobj=stream, mode="w") as archive:
        for prod in ("1034", "1036"):
            data = np.array([0] * 4 if prod == "1034" else [499, 500, 501, -9999], dtype=">i2")
            blob = gzip.compress(data.tobytes())
            member = tarfile.TarInfo(f"us_ssmv1{prod}tS__T0001TTNATS2024010105HP001.dat.gz")
            member.size = len(blob)
            archive.addfile(member, io.BytesIO(blob))
    stream.seek(0)
    snow, valid = sn.sample(stream, sn.date(2024, 1, 1))
    assert snow.tolist() == [[False, True, True, False]]
    assert valid.tolist() == [[True, True, True, False]]
    for y in sn.YEARS:
        np.savez(tmp_path / f"{y}.npz", valid=valid * len(list(sn.days(y))), count=snow * 100)
    np.testing.assert_equal(sn.counts(tmp_path), [[0.0, 100.0, 100.0, np.nan]])


def test_reference_crossing_and_uncertainty():
    x = np.arange(1200.0, 2000.0, 100)
    y = np.array([70, 85, 91, 98, 102, 113, 115, 118])
    fitted = truth.us.sl.fit([dict(elev_m=a, snow_days=float(b)) for a, b in zip(x, y)])
    floor, se = truth.us.sl.crossing(fitted, 113.24, "elev_m")
    fit = sn.fit(x, y)
    assert fit["snodas_floor_m"] == pytest.approx(floor)
    assert fit["se_m"] == pytest.approx(se)
    assert not fit["extrapolated"]
    assert sn.fit(x, y - 50)["extrapolated"]
    for invalid in (y[::-1], np.zeros_like(y)):
        assert sn.fit(x, invalid)["snodas_floor_m"] is None
    assert truth.vertical(100, 300, 153) == 147
    assert truth.vertical(100, 300, 305) == 0
    assert truth.vertical(100, 300, None) is None


def test_safety_limits(monkeypatch, tmp_path):
    from types import SimpleNamespace

    monkeypatch.setattr(sn.shutil, "disk_usage", lambda _: SimpleNamespace(free=5 * 2**30 - 1))
    with pytest.raises(RuntimeError):
        sn.guard(tmp_path)


def test_comparison_denominators():
    def row(kind, base, h):
        return dict(id=str(base), base_m=base, kind=kind, rungs={"R0": dict(floor_m=h, se_m=10)})

    rows = [row("operating", b, 100) for b in [89, 90, 91]]
    rows.extend([row("negative", 101, 100), row("negative", 103, None)])
    result = truth.validation(rows, "R0")
    assert result["operating"]["false_negatives"] == 1
    assert result["negative"]["false_positives"] == result["negative"]["evaluated"] == 1
    assert result["negative"]["unverified"] == ["103"]
    assert truth.calibration([])["rmse_m"] is None


def test_packet_replay_and_no_deck_changes(tmp_path, monkeypatch):
    packet = json.loads(truth.OUT.read_bytes())
    rows = packet["rows"]
    assert packet["diagnostic"] and all(r["diagnostic"] for r in rows)
    assert packet["source"]["days"] == 1212
    assert packet["disk"]["cache_bytes"] <= packet["disk"]["peak_scratch_bytes"] < 500_000_000
    assert min(packet["disk"]["free_before"], packet["disk"]["free_after"]) >= 5 * 2**30
    assert all(r["rungs"]["R2"]["shadow_tier"] == "pass" for r in rows if r["kind"] == "shadow")
    assert not re.search(r"owner|mailing|situs|legal_description|accountno", json.dumps(packet), re.I)
    assert len(packet["bitterroot"]) == 5
    assert {s: v["sites"] for s, v in packet["shadow"].items()} == {"MT": 12, "ID": 13}
    assert sum(r["kind"] == "supplement" for r in rows) == 19
    assert {r["id"] for r in rows if r["kind"] == "negative"} == set(truth.CONTROLS)
    assert all(r["station_snow_days"] < 113.24 / 4 for r in rows if r["kind"] == "negative")
    assert sum(r["kind"] == "operating" for r in rows) == 17
    assert sum(r["kind"] == "calibration" for r in rows) == 180
    for r in rows:
        rr, cc = sn.pixels(r["lat"], r["lon"])
        indices = set(rr * sn.WIDTH + cc)
        assert len(indices) == r["pixels"]
        assert {i for i, _, _ in r["samples"]} <= indices
        assert len({i for i, _, _ in r["samples"]}) == len(r["samples"])
        assert all(0 <= days <= 1212 for _, _, days in r["samples"])
        xy = np.array(r["samples"]).reshape(-1, 3)
        fit = sn.fit(xy[:, 1], xy[:, 2] / 10)
        actual = r["rungs"]["SNODAS"]
        for key, value in fit.items():
            got = actual["floor_m" if key == "snodas_floor_m" else key]
            if isinstance(value, float):
                assert got == pytest.approx(value)
            else:
                assert got == value
        for f in r["rungs"].values():
            assert f["vert_above_floor_m"] == truth.vertical(r["base_m"], r["top_m"], f["floor_m"])
    for k, v in truth.summarize(rows).items():
        if k in ("calibration", "bracketed_calibration", "including_idaho_backups"):
            assert packet[k] == pytest.approx(v)
        else:
            assert packet[k] == v

    def snapshot():
        return {
            p: (p.stat().st_mtime_ns, p.stat().st_size)
            for p in (truth.ROOT / "docs").rglob("*")
            if p.is_file()
        }

    before = snapshot()
    monkeypatch.setattr(truth, "ROOT", tmp_path)
    monkeypatch.setattr(truth, "OUT", tmp_path / "data" / truth.OUT.name)
    truth.OUT.parent.mkdir()
    truth.publish(rows, packet["disk"], packet["source"]["negative_controls_sha256"])
    monkeypatch.undo()
    assert snapshot() == before
