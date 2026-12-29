"""Offline Run 105 contract and regression checks."""

import copy
import json
import socket
import subprocess
import sys
import urllib.request
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import check_snowrecon_cache_complete as check
from check_snowrecon_cache_complete import run, inputs


@pytest.fixture(scope="module")
def report():
    return inputs.cached_payload(inputs.CACHE_COMPLETE)


@pytest.fixture(scope="module")
def original(tmp_path_factory):
    try:
        return run.reference(tmp_path_factory.mktemp("r104"))
    except subprocess.CalledProcessError:
        pytest.skip("field replay needs the pinned Run 104 git object")


def test_reconcile(report):
    check.main()
    assert sum(t[run.GROUPS[0]]["total"] for t in report["towns"].values()) == 67
    assert {r["group"] for r in report["rows"]} == set(run.GROUPS)


def test_source_projection(report, original):
    v, prior = original
    assert check.projection(prior, True) == check.projection(report)
    assert sorted(prior["native"]) == report["native"]
    used = {h for r in prior["rows"] for h in r["lots"]}
    for r in report["rows"]:
        if r["group"] == run.GROUPS[1]:
            assert not used.intersection(r["lots"])


def test_guard(original):
    v, _ = original
    with run.guarded(v):
        for url in (
            "https://www.geospatial.jp/ckan/",
            "https://example.org/moj.zip",
            "https://cyberjapandata.gsi.go.jp/xyz/dem1a_png/17/0/0.png",
            "https://cyberjapandata.gsi.go.jp/xyz/dem_png/14/0/0.png",
            "https://cyberjapandata.gsi.go.jp/xyz/dem5a_png/15/0/0.png?other",
        ):
            with pytest.raises(ValueError, match="network denied"):
                urllib.request.urlopen(url)
        with socket.socket() as sock, pytest.raises(ValueError, match="network denied"):
            sock.connect(("localhost", 80))
        with pytest.raises(ValueError, match="nonlocal"):
            subprocess.run(["curl", "localhost"])
        for layer in ("dem5a_png", "dem_png"):
            v.allowed(run.b.lidar.dem.GSI.format(layer=layer, z=15, x=0, y=0))


def test_storage_and_native_guard(original, monkeypatch):
    v, _ = original
    from types import SimpleNamespace

    monkeypatch.setattr(v.shutil, "disk_usage", lambda path: SimpleNamespace(free=2**31 - 1))
    with pytest.raises(ValueError, match="under 2 GiB"):
        v.space()
    with pytest.raises(ValueError, match="uncertified"):
        v.offline_loader({})(0, 0, 17)


@pytest.mark.parametrize("field", ["keys", "missing", "gate", "coverage"])
def test_pending_drift(report, field):
    data = copy.deepcopy(report)
    row = next(r for r in data["rows"] if r["missing"])
    if field in ("keys", "missing"):
        row[field].pop()
    elif field == "gate":
        row["gate"] = "find"
    else:
        row["coverage"]["known"] += 1
    with pytest.raises(ValueError):
        check.validate(data)


def test_view_never_admits(report):
    data = copy.deepcopy(report)
    row = next(r for r in data["rows"] if not r["missing"])
    row["gate"] = "find"
    with pytest.raises(ValueError):
        check.validate(data)


def test_unknown_profile(report):
    point = next(r["view"]["point"] for r in report["rows"] if r.get("view", {}).get("point"))
    targets = {k: t["point"] for k, t in report["targets"].items()}
    view = run.views_from([point], targets, lambda x, y: None)
    assert view["unknown"] == 1 and not view["clear"]
    assert all(v is None for v in view["margins"].values())


def test_priority_and_needs(report):
    rows = report["rows"]
    assert rows == sorted(rows, key=run.priority)
    assert not report["sites"]
    assert report["slots"] <= run.SLOTS
    assert not any("needs" in r for r in rows if r["missing"])


def test_pruned_rays_match_complete_profiles(report):
    # Compare against full #131 profiles on flat and obstructed test surfaces.
    points = [r["view"]["point"] for r in report["rows"] if r.get("view", {}).get("point")]
    targets = {k: t["point"] for k, t in report["targets"].items()}
    for z in (min(p[2] for p in points), max(p[2] for p in points)):

        def sample(x, y):
            return z

        got = run.views_from(points, targets, sample)
        clear = []
        for point in points:
            margins = {k: run.resorts.clearance(point, t, sample) for k, t in targets.items()}
            clear.append(
                sorted(
                    k for k, v in margins.items() if v is not None and v >= inputs.MIN_VIEW_CLEARANCE_M
                )
            )
        best = max(range(len(points)), key=lambda i: (len(clear[i]), "yotei" in clear[i], points[i][2]))
        assert got["point"] == points[best]
        assert got["clear"] == clear[best]
        assert got["visible"] == sum(map(bool, clear))
        assert got["counts"] == dict(run.Counter(t for names in clear for t in names))


def test_snow_margin_recomputed(report):
    data = copy.deepcopy(report)
    last = next(r for r in data["rows"] if r["group"] == run.GROUPS[1])
    last["margin_cm"] += 1
    with pytest.raises(ValueError, match="snow priority"):
        check.validate(data)


def test_lot_discrepancies_cannot_promote(report):
    data = copy.deepcopy(report)
    discrepancy = next(r for r in data["rows"] if "lot_delta" in r)
    discrepancy["bounds"] = {}
    with pytest.raises(ValueError, match="unresolved fingerprint"):
        check.validate(data)
