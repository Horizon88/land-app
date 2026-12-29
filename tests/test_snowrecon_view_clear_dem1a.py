import socket
import sys
import urllib.request
from copy import deepcopy
from pathlib import Path
from urllib.error import HTTPError

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import check_snowrecon_view_clear_dem1a as checker
import snowrecon_view_clear_dem1a as run


@pytest.fixture(scope="module")
def data():
    return run.inputs.cached_payload(run.inputs.VIEW_CLEAR)


@pytest.fixture(scope="module")
def cohort():
    return run.cohort(run.inputs.cached_payload(run.inputs.VIEW_FIRST))


def test_reconcile(data):
    checker.validate(data)
    assert data["preflight"]["ashibetsu"] == "no_dem1a_coverage"
    assert all(row["view"]["clear"] for row in data["rows"])
    assert not data["sites"] and len(data["rows"]) == 10


def test_guard(cohort):
    key = cohort[0]["missing"][0]
    url = run.PREFIX + key + ".png"
    with run.guarded():
        run.allowed(url)
        for denied in (
            "https://www.geospatial.jp/",
            "https://www.moj.go.jp/",
            url + "?other",
            url.replace("/17/", "/15/"),
            url.replace("jp/", "jp.example/"),
        ):
            with pytest.raises(ValueError, match="network denied"):
                urllib.request.urlopen(denied)
        with socket.socket() as sock, pytest.raises(ValueError, match="network denied"):
            sock.connect(("127.0.0.1", 443))


@pytest.mark.parametrize("status", [404, 429, 503])
def test_backoff(monkeypatch, cohort, status):
    def http(url, **kw):
        raise HTTPError(url, status, "test", {}, None)

    waits = []
    monkeypatch.setattr(urllib.request, "urlopen", http)
    monkeypatch.setattr(run.time, "sleep", waits.append)
    key = cohort[0]["missing"][0]
    if status == 404:
        assert run.fetch(key) is None and not waits
    else:
        with pytest.raises(RuntimeError, match="GSI unavailable"):
            run.fetch(key)
        assert waits == [1, 2, 4]


def test_preflight_cases(monkeypatch, cohort):
    ash = run.inputs.cached_payload(run.inputs.ASHIBETSU)
    controls, windows = run.probes(cohort, ash)
    assert len(controls) == 3 and len(windows) == len(set(windows.values())) == 5

    class Probe:
        def __init__(self, missing):
            self.missing = missing
            self.manifest = {}

        def acquire(self, keys):
            self.manifest.update(
                {k: "404" if k in self.missing else "200" for k in keys}
            )

    missing = set(windows.values())
    assert (
        run.preflight(Probe(missing), cohort, ash)["ashibetsu"] == "no_dem1a_coverage"
    )
    assert (
        run.preflight(Probe(missing | set(controls)), cohort, ash)["ashibetsu"]
        == "inconclusive"
    )
    missing.pop()
    assert run.preflight(Probe(missing), cohort, ash)["ashibetsu"] == "dem1a_available"


def test_budget(tmp_path, cohort, monkeypatch):
    requests = []
    monkeypatch.setattr(run, "fetch", requests.append)
    monkeypatch.setattr(run.view, "space", lambda: None)
    cap = run.Budget({}, 1, tmp_path)
    keys = cohort[0]["missing"]
    for k in keys[:2] * 2:
        cap.acquire([k])
    assert (
        requests == keys[:1]
        and cap.manifest == {keys[0]: "404"}
        and cap.components == 80
    )


def test_backup_order(cohort):
    footprints = {r["fingerprint"]: set(r["missing"]) for r in cohort}
    rows = run.schedule(cohort, footprints, 8)
    big = {r["fingerprint"] for r in cohort if r["ha"] > 200}
    assert {q["code"] for q in rows[-2:]} == big


@pytest.mark.parametrize(
    "kind", ["control", "gap", "window", "view", "gate", "lookup", "limit", "slot"]
)
def test_drift(data, kind):
    d = deepcopy(data)
    r = next(r for r in d["rows"] if r["gate"] == "coverage")
    if kind == "control":
        d["preflight"]["codes"][d["preflight"]["controls"][0]] = 404
    if kind == "gap":
        r["bounds"]["patches"].clear()
    if kind == "window":
        r["keys"].pop()
    if kind == "view":
        r["view"]["clear"].clear()
    if kind == "gate":
        r["gate"] = "find"
    if kind == "lookup":
        d["sites"].append({})
    if kind == "limit":
        d["limit"] = 3501
    if kind == "slot":
        d["slots"] = 81
    with pytest.raises(ValueError):
        checker.validate(d)
