"""Offline checks for the no-clear decision experiment."""

from pathlib import Path
import sys
from copy import deepcopy
import urllib.request
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import snowrecon_skithrough_preview as run
from snowrecon_skithrough_preview import inputs
from check_snowrecon_skithrough_preview import validate


def test_scope_and_holds():
    report, rows, held = run.scope()
    assert len(rows) == 54 and not set(held).intersection(rows)
    assert len([v for v in rows.values() if v["gate"] == "return"]) == 50
    assert all(
        r["lot_hold"] and r["town"] == "小樽市" for r in report["rows"] if r["fingerprint"] in held
    )
    assert run.queue(rows, 4000) == run.queue(dict(reversed(list(rows.items()))), 4000)


def test_guard():
    with run.prev.guarded():
        for url in (
            "https://geospatial.jp/",
            "https://example.org/MOJ.zip",
            "https://cyberjapandata.gsi.go.jp/xyz/dem1a_png/16/0/0.png",
        ):
            with pytest.raises(ValueError, match="network denied"):
                urllib.request.urlopen(url)


def test_preflight_aborts(monkeypatch, tmp_path):
    _, rows, _ = run.scope()
    monkeypatch.setattr(run, "CACHE", tmp_path)
    monkeypatch.setattr(run.prev, "tile", lambda *a: dict(status=404))
    with pytest.raises(ValueError, match="GSI unavailable"):
        run.preflight(rows, 4000)


def test_budget_stops_before_network(monkeypatch):
    monkeypatch.setattr(run.prev, "tile", lambda *a: pytest.fail("over cap"))
    cap = run.Budget(dict(native={}), dict(manifest={}), {}, 0)
    assert not cap.reserve({(0, 0)})
    assert cap.used == 0 and cap.missing
    cap.used = run.SLOTS
    assert not cap.reserve(set())
    assert cap.used == run.SLOTS


def test_decision_stays_off():
    assert not inputs.policy().get("allow_skithrough")
    assert inputs.policy().get("mesh_src", "G02-12") == "G02-12"


def test_evidence():
    d = deepcopy(inputs.cached_payload(inputs.SKITHROUGH_PREVIEW))
    validate(d)
    assert run.packet(d["sites"]) == (inputs.ROOT / inputs.SKITHROUGH_PREVIEW_PACKET).read_text()
    a = next(r for r in d["rows"] if r["trials"])
    t = a["trials"][0]
    t["ski_lots"] = []
    with pytest.raises(ValueError, match="roles"):
        validate(d)


def test_scope_cannot_shrink():
    d = deepcopy(inputs.cached_payload(inputs.SKITHROUGH_PREVIEW))
    d["rows"].pop()
    with pytest.raises(ValueError, match="scope"):
        validate(d)


def test_no_geometry_promotion():
    d = deepcopy(inputs.cached_payload(inputs.SKITHROUGH_PREVIEW))
    diagnostic = next(t for r in d["rows"] for t in r["trials"] if t.get("diagnostic"))
    diagnostic["gate"] = "find"
    with pytest.raises(ValueError, match="geometry veto"):
        validate(d)


def test_missing_tiles_stay_visible():
    d = deepcopy(inputs.cached_payload(inputs.SKITHROUGH_PREVIEW))
    r = next(r for r in d["rows"] if r.get("outside_study"))
    r["missing"] = []
    with pytest.raises(ValueError, match="B coverage"):
        validate(d)


def test_winning_trial_is_checked():
    d = deepcopy(inputs.cached_payload(inputs.SKITHROUGH_PREVIEW))
    r = next(r for r in d["rows"] if len(r["trials"]) > 1)
    t = next(t for t in r["trials"] if t["fingerprint"] != r["best"])
    r["best"] = t["fingerprint"]
    with pytest.raises(ValueError, match="best return|comparison evidence"):
        validate(d)


def test_visibility_and_slots():
    for bad in ("ski_view", "slot"):
        d = deepcopy(inputs.cached_payload(inputs.SKITHROUGH_PREVIEW))
        t = next(t for r in d["rows"] for t in r["trials"] if "ski_view" in t)
        if bad == "ski_view":
            t["ski_view"]["visible"] = -1
        else:
            t["slot"] = 0
        with pytest.raises(ValueError, match="view counts|slot"):
            validate(d)
