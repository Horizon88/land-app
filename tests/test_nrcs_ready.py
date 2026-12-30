"""Local NOAA mirror fixtures are synthetic, never evidence of AWDB agreement."""

from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
import socket
import subprocess
import sys
from unittest.mock import patch
import pytest

with patch.object(
    sys, "path", [str(Path(__file__).resolve().parents[1] / "scripts"), *sys.path]
):
    import snowrecon_nrcs_ready as n

rows = json.loads(n.LIST.read_bytes())


@pytest.fixture(autouse=True)
def isolated(monkeypatch):
    def forbidden(*a, **kw):
        raise AssertionError("No network or dispatch in replay")

    monkeypatch.setattr(socket.socket, "connect", forbidden)
    monkeypatch.setattr(subprocess, "Popen", forbidden)
    monkeypatch.setattr(n.fetch, "request", forbidden)


def test_scope(tmp_path):
    roles = n.fetch.listed(n.LIST)
    assert Counter(roles.values()) == dict(gap=48, ak_gap=27, control=10, ak_control=51)
    assert {r["id"].split(":")[1] for r in rows if r["role"] == "control"} == set(
        n.STATES
    )
    assert all(
        r["start"]
        and r["reason"]
        and bool(r["ghcn_id"]) == r["role"].endswith("control")
        for r in rows
    )
    assert {k for k, r in roles.items() if r == "gap" and ":CO:" in k} == {
        f"{i}:CO:SNTL" for i in (1252, 1324, 1325, 1326, 1344, 387)
    }
    assert all(roles[k] == v for k, v in n.fetch.targets().items() if v != "control")
    workflow = (n.nv.ROOT / ".github/workflows/awdb-fetch.yml").read_text()
    assert str(n.LIST.relative_to(n.nv.ROOT)) in workflow
    bad = tmp_path / "bad"
    bad.write_text(json.dumps(rows + rows[:1]))
    with pytest.raises(ValueError):
        n.fetch.listed(bad)


def synthetic(folder, key, daily):
    values = [dict(date=day.isoformat(), value=cm / 2.54) for day, cm in daily.items()]
    raw = json.dumps(
        [
            dict(
                stationTriplet=key,
                data=[dict(stationElement=dict(elementCode="SNWD"), values=values)],
            )
        ]
    ).encode()
    (folder / n.fetch.filename(key)).write_bytes(raw)
    return dict(bytes=len(raw), sha256=sha256(raw).hexdigest())


def test_three_control_fixture(tmp_path):
    from datetime import date, timedelta

    d = date(2016, 7, 1)
    days = {
        d + timedelta(i): 60 if i % 2 else 0 for i in range((date(2026, 7, 1) - d).days)
    }
    controls = {r["id"]: r["ghcn_id"] for r in rows if r["role"] == "control"}
    controls = dict(list(controls.items())[:3])
    checks = []
    for k, gid in controls.items():
        manifest = dict(entries={k: synthetic(tmp_path, k, days)})
        item, error = n.nv.series(tmp_path, manifest, k, 0)
        checks.append(n.nv.comparison.comparison(k, (gid, 0, days), item, error))
    assert not n.nv.accepted(checks)
    with patch.object(n.fetch, "CONTROLS", controls):
        assert n.nv.accepted(checks)
        checks[0]["years"][0]["awdb"] += 3
        assert not n.nv.accepted(checks)


@pytest.mark.skipif(
    not (n.sl.CACHE / "awdb-stations").exists(), reason="Requires local NOAA snapshot"
)
def test_full_offline_replay(tmp_path):
    assert n.triplets() == rows
    original = {p: p.read_bytes() for p in n.nv.DECK.rglob("fits.json")}
    entries = {}
    with n.offline():
        for r in rows:
            k = r["id"]
            if r["ghcn_id"]:
                daily = n.sl.ghcn((r["ghcn_id"], 0))[2]
                entries[k] = synthetic(tmp_path, k, daily)
            else:
                entries[k] = dict(error="invalid_or_empty_response")

    def run():
        (tmp_path / "manifest.json").write_text(
            json.dumps(
                dict(
                    run_url="https://github.com/Horizon88/land-app/actions/runs/0/attempts/0",
                    commit="0" * 40,
                    end=n.sl.END,
                    entries=entries,
                )
            )
        )
        return n.replay(tmp_path)

    report = run()
    assert report["accepted"] and not report["alaska"]["accepted"]
    assert [
        (c["id"], c["reasons"]) for c in report["alaska"]["checks"] if not c["agrees"]
    ] == [("968:AK:SNTL", ["no_joint_season"])]
    assert report["alaska"]["before"] == report["alaska"]["after"]
    assert all(not v["changes"] for v in report["lower"].values())
    assert all(p.read_bytes() == raw for p, raw in original.items())
    for key in (
        "549:NV:SNTL",
        "1190:MT:SNTL",
        "807:WY:SNTL",
        "1252:CO:SNTL",
        next(r["id"] for r in rows if r["role"] == "ak_gap"),
    ):
        entries[key] = synthetic(tmp_path, key, daily)
    # Positive-path fixture only. Give the otherwise empty NOAA reference
    # one paired winter in both synthetic inputs, without changing eligibility.
    base = json.loads(n.fetch.AK.read_bytes())
    station = next(r for r in base["stations"] if r["id"] == "968:AK:SNTL")
    station["complete"] = [2026]
    mock_base = tmp_path / "synthetic-ak.json"
    mock_base.write_text(json.dumps(base))
    from datetime import date, timedelta

    season = {date(2025, 7, 1) + timedelta(i): 0 for i in range(365)}
    entries[station["id"]] = synthetic(tmp_path, station["id"], season)
    real = n.sl.ghcn

    def reference(pair):
        return (*pair, season) if pair[0] == station["ghcn_id"] else real(pair)

    with patch.object(n.fetch, "AK", mock_base), patch.object(n.sl, "ghcn", reference):
        report = run()
    assert report["alaska"]["added"] and report["lower"]["nv-sweep"]["changes"]
    assert all(p.read_bytes() == raw for p, raw in original.items())
