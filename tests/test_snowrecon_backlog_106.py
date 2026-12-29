import socket
import sys
import urllib.request
from copy import deepcopy
from pathlib import Path
from urllib.error import HTTPError

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import check_snowrecon_backlog_106 as checker
import snowrecon_backlog_106 as run


def test_unchanged_limits():
    t = run.growth.lift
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
    assert (run.CAP, run.SCRATCH_LIMIT) == (3000, 1536 * 1024**2)


@pytest.fixture(scope="module")
def prior():
    return run.inputs.cached_payload(run.inputs.LIFT_GROWTH)


@pytest.fixture(scope="module")
def data():
    return run.inputs.cached_payload(run.inputs.BACKLOG_106)


def test_network(prior):
    key = run.controls(run.pending(prior))[0]
    url = run.PREFIX + key + ".png"
    with run.guarded():
        run.allowed(url)
        for u in (
            "https://www.geospatial.jp/",
            "https://www.moj.go.jp/",
            url.replace("/17/", "/15/"),
            url + "?redirect",
            url.replace(".jp/", ".jp.example/"),
        ):
            with pytest.raises(ValueError, match="network denied"):
                urllib.request.urlopen(u)
        with socket.socket() as sock, pytest.raises(ValueError, match="network denied"):
            sock.connect(("127.0.0.1", 443))


@pytest.mark.parametrize("status", [404, 429, 503])
def test_preflight(monkeypatch, prior, status):
    key = run.controls(run.pending(prior))[0]
    backoff = []

    def unavailable(url, **kw):
        raise HTTPError(url, status, "test", {}, None)

    monkeypatch.setattr(urllib.request, "urlopen", unavailable)
    monkeypatch.setattr(run.time, "sleep", backoff.append)
    if status == 404:
        assert run.fetch(key) is None and not backoff
    else:
        with pytest.raises(RuntimeError, match="GSI unavailable"):
            run.fetch(key)
        assert backoff == [1, 2, 4]


def test_cap_counts_voids(monkeypatch, prior, tmp_path):
    keys = run.controls(run.pending(prior))
    requests = []
    monkeypatch.setattr(run, "fetch", requests.append)
    monkeypatch.setattr(run.growth, "space", lambda: None)
    budget = run.Budget({}, 2, tmp_path)
    for key in [*keys, *keys]:
        budget.acquire([key])
    assert requests == keys[:2] and budget.tiles109 == dict.fromkeys(keys[:2], "404")
    assert not budget.verified


def test_schedule(data, prior):
    cohort = run.pending(prior)
    by_key = {
        v["fingerprint"]: run.priority(s, v, data["margin_cm"][s["id"]])
        for s, v in cohort
    }
    assert len(cohort) == len(data["rows"]) == 140
    assert [by_key[r["fingerprint"]] for r in data["rows"]] == sorted(by_key.values())
    assert len(set(data["preflight"])) == 3


def test_packet(data, prior):
    checker.check(data, prior)
    assert data["sites"]
    for s in data["sites"]:
        assert s["tier"] == "conditional"
        assert "tbar_flag" not in s["needs"]
        assert run.packet([s]).count("#snowrecon-backlog-106") == len(
            s["map"]["parcels"]
        )


@pytest.mark.parametrize("drift", ["missing", "promoted", "lot", "pin", "lift"])
def test_detects_drift(data, prior, drift):
    report = deepcopy(data)
    site = report["sites"][0]
    winner = next(r for r in report["rows"] if r["fingerprint"] == site["fingerprint"])
    if drift == "missing":
        report["rows"].pop()
    if drift == "promoted":
        site["needs"] = []
    if drift == "lot":
        site["map"]["parcels"].pop()
    if drift == "pin":
        report["manifest"][report["preflight"][0]] = ""
    if drift == "lift":
        winner["lift"]["metrics"]["tbar_max_deg"] += 31
    with pytest.raises(ValueError):
        checker.check(report, prior)
