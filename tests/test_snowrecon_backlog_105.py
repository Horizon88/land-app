"""Backlog replay contracts. No live connections, cache or archives needed."""

import copy
import socket
import subprocess
import sys
import urllib.request
from pathlib import Path

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import snowrecon_backlog_105 as run
from snowrecon_backlog_105 import inputs, old


@pytest.fixture(scope="module")
def rows():
    return run.pending()


def test_greedy_projection(rows):
    assert len(rows) == 90
    order = run.ordered(rows, 4000)
    assert order == run.ordered(dict(reversed(list(rows.items()))), 4000)
    assert len({x["code"] for x in order}) == 90
    assert order[-1]["cumulative"] == len({k for r in rows.values() for k in r["missing"]})
    assert len(run.controls(order, rows)) == 3


def test_guard():
    with run.guarded():
        for layer, z in (("dem1a_png", 17), ("dem_png", 15), ("dem5a_png", 15)):
            run.view.allowed(run.b.lidar.dem.GSI.format(layer=layer, z=z, x=0, y=0))
        for url in (
            "https://www.geospatial.jp/ckan/",
            "https://example.org/moj.zip",
            "https://cyberjapandata.gsi.go.jp/xyz/dem_png/14/0/0.png",
            "https://cyberjapandata.gsi.go.jp/xyz/dem1a_png/17/0/0.png?url=moj",
            "https://cyberjapandata.gsi.go.jp/xyz/experimental_rdcl/16/0/0.geojson",
        ):
            with pytest.raises(ValueError, match="network denied"):
                urllib.request.urlopen(url)
        with socket.socket() as sock, pytest.raises(ValueError, match="network denied"):
            sock.connect(("localhost", 80))
        with pytest.raises(ValueError, match="nonlocal"):
            subprocess.run(["curl", "localhost"])


def test_failed_control(rows, monkeypatch, tmp_path):
    order = run.ordered(rows, 4000)
    keys = run.controls(order, rows)
    visited = []

    def fail(k, control=False):
        visited.append(k)
        if k == keys[1]:
            raise TimeoutError()
        return dict(status=200)

    monkeypatch.setattr(run, "tile", fail)
    monkeypatch.setattr(run, "CACHE", tmp_path)
    with pytest.raises(RuntimeError, match="GSI unavailable"):
        run.fetch(rows, order, 4000)
    assert sorted(visited) == sorted(keys)


def test_404_stops_town_and_backup_limit(rows, monkeypatch, tmp_path):
    order = run.ordered(rows, 1500)
    first = rows[order[0]["code"]]
    key = first["missing"][0]
    monkeypatch.setattr(run, "tile", lambda k, control=False: dict(status=404 if k == key else 200))
    monkeypatch.setattr(run, "CACHE", tmp_path)
    _, manifest = run.fetch(rows, order, 1500)
    assert manifest[key]["status"] == 404 and len(manifest) <= 1500
    assert manifest.keys() <= {
        k
        for pos, x in enumerate(order[:30])
        if not pos or rows[x["code"]]["town"] != first["town"]
        for k in rows[x["code"]]["missing"]
    }


@pytest.mark.parametrize("kind", ["clear", "blocked", "gap", "mixed"])
def test_batched_views_match_run105(kind):
    prior = inputs.cached_payload(inputs.CACHE_COMPLETE)
    points = [r["view"]["point"] for r in prior["rows"] if r.get("view", {}).get("point")]
    targets = {k: v["point"] for k, v in prior["targets"].items()}

    def sample(x, y):
        if kind == "gap":
            return None
        if kind == "clear":
            return 0.0
        if kind == "blocked":
            return max(p[2] for p in points)
        return np.median([p[2] for p in points]) if x > points[0][0] else None

    def ground(x, y):
        if kind == "mixed":
            return np.where(x > points[0][0], np.median([p[2] for p in points]), np.nan)
        return np.full(len(x), sample(0, 0), dtype=float)

    assert run.batch_views(points, targets, ground, sample) == old.views_from(points, targets, sample)


def test_public_evidence():
    from check_snowrecon_backlog_105 import validate

    d = copy.deepcopy(inputs.cached_payload(inputs.BACKLOG_105))
    validate(d)
    (site,) = d["sites"]
    for key, replacement, message in (
        ("needs", [], "needs"),
        ("tier", "pass", "return"),
        ("hoan_pct", 1, "land"),
    ):
        value = site[key]
        site[key] = replacement
        with pytest.raises(ValueError, match=message):
            validate(d)
        site[key] = value
    row = next(r for r in d["rows"] if r["missing"])
    key = row["missing"].pop()
    with pytest.raises(ValueError, match="remaining keys"):
        validate(d)
    row["missing"].append(key)
    d["manifest"][d["preflight"][0]]["sha256"] = ""
    with pytest.raises(ValueError, match="native pin"):
        validate(d)


def test_no_partial_route(rows, monkeypatch, tmp_path):
    row = next(r for r in rows.values() if len(r["missing"]) >= 2)
    request = row["missing"][:2]
    data = dict(
        rows=[
            dict(
                town=row["town"],
                fingerprint=row["fingerprint"],
                gate="dem1a_pending",
                no_data=[],
                missing=[],
                extra_missing=request,
            )
        ],
        cap=1,
        manifest={},
    )
    monkeypatch.setattr(run, "tile", lambda *a: pytest.fail("partial window"))
    run.routes(data, tmp_path)
    assert not data["manifest"]
    assert data["route_requests"][row["fingerprint"]] == request
    assert data["rows"][0]["extra_missing"] == request


def test_legacy_overlay_isolated(monkeypatch):
    from unittest.mock import Mock

    audit = run.fringe.resume.preview.audit
    legacy, current = Mock(is_valid=True), Mock(is_valid=True)
    projected = Mock(is_valid=False)
    repaired = Mock()
    plot = Mock(area=100)
    difference = Mock(area=2)
    change = Mock(return_value=3)

    def transform(fn, g):
        if g is legacy:
            return projected
        return plot if g is current else difference

    monkeypatch.setattr(audit.compare, "reconstruction", lambda *_: legacy)
    monkeypatch.setattr(audit, "transform", transform)
    monkeypatch.setattr(audit.compare, "change", change)
    monkeypatch.setattr(run.sh, "make_valid", lambda x: repaired)
    with run.historical_overlay():
        old_shape = audit.compare.reconstruction(current, None)
        old_projection = audit.transform(None, old_shape)
        assert audit.compare.change(plot, plot, plot) == 3
        change.assert_called_once_with(plot, plot, plot)
        assert audit.compare.change(plot, old_projection, plot) == 2
        change.assert_called_with(plot, repaired, plot)
        legacy.symmetric_difference.assert_called_once_with(current)
        change.return_value = 1
        with pytest.raises(ValueError, match="ambiguous historical comparison"):
            audit.compare.change(plot, old_projection, plot)
    assert audit.compare.change is change
