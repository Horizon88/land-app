"""Offline regression checks for the connected few-lot search."""

import sys
from pathlib import Path
from copy import deepcopy
import urllib.request
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import snowrecon_fewlot as f
from check_snowrecon_fewlot import validate


def evidence():
    return deepcopy(f.inputs.cached_payload(f.inputs.FEWLOT))


def test_connected_and_unique():
    edges = {0: {1, 2, 3}, 1: {0, 2}, 2: {0, 1}, 3: {0}, 4: set()}
    sets = f.connected(reversed(list(edges)), edges)
    assert sets == f.connected(edges, edges)
    assert len(sets) == len(set(sets))
    assert [x for x in sets if len(x) == 3] == [(0, 1, 2), (0, 1, 3), (0, 2, 3)]
    assert (4,) in sets and (1, 3) not in sets
    assert f.grow([(0, 1, 2)], edges) == [(0, 1, 2, 3)]


def test_guard_and_cap(monkeypatch):
    with f.prev.guarded():
        for url in (
            "https://geospatial.jp/",
            "https://example.org/MOJ.zip",
            "https://cyberjapandata.gsi.go.jp/xyz/dem1a_png/16/0/0.png",
        ):
            with pytest.raises(ValueError, match="network denied"):
                urllib.request.urlopen(url)
    monkeypatch.setattr(f.prev, "tile", lambda *a: pytest.fail("unexpected download"))
    budget = f.Budget(dict(native={}))
    assert not budget.reserve({(i, 0) for i in range(f.CAP + 1)})
    budget.used = f.SLOTS
    assert not budget.reserve({(0, 0)})
    assert not budget.manifest


def test_size_precedes_view_and_needs():
    rows = evidence()["rows"]
    first = dict(rows[0], lot_count=1, clear=[])
    second = dict(first, lot_count=2, clear=["yotei"])
    assert f.priority(first) < f.priority(second)
    a = dict(
        lot_count=1,
        needs=["tbar_flag"],
        view=dict(clear=[]),
        snow_robust=False,
        km=first["km"],
        cat_km_per_100m=0,
        road_m=0,
        steep=0,
        fingerprint="",
    )
    assert f.rank(a) < f.rank(dict(a, lot_count=2, needs=[]))


def test_core_requires_both_graded_grids():
    assert f.best(dict(median=129, graded_3m=142, graded_5m=128)) < 130
    assert f.best(dict(median=130)) == 130
    assert f.best(dict(graded_3m=130, graded_5m=131)) == 130


def test_complete():
    data = evidence()
    validate(data)
    assert f.packet(data["sites"]) == (f.inputs.ROOT / f.inputs.FEWLOT_PACKET).read_text()
    assert f.packet([]).startswith("lot_count,")
    assert len(set(data["parents"])) == 7


def test_no_silent_shrink():
    data = evidence()
    data["rows"].pop()
    data["census"] = f.counts(data["rows"])
    with pytest.raises(ValueError, match="enumeration|backup scope"):
        validate(data)


def test_no_extra_fields():
    data = evidence()
    next(iter(data["parcels"].values()))["extra"] = True
    with pytest.raises(ValueError, match="lot fields"):
        validate(data)


def test_not_a_pass():
    data = evidence()
    row = next(r for r in data["rows"] if r["gate"].startswith("coarse_"))
    row["gate"] = "find"
    data["census"] = f.counts(data["rows"])
    with pytest.raises(ValueError, match="prefilter"):
        validate(data)


def test_graph_keys_survive_evaluation():
    from types import SimpleNamespace

    data = evidence()
    row = deepcopy(next(r for r in data["rows"] if r["lot_count"] == 3))
    keys = list(row["lots"])
    base = {k: (f.sh.geometry.shape(data["parcels"][k]["geometry"]), {}, None) for k in keys}

    def stop(trial, parts, *_):
        trial.update(gate="limit", lots=len(parts))

    runner = SimpleNamespace(test=stop, budget=SimpleNamespace(used=0, missing=set()))
    f.measure(row, base, runner, None, None, None, None, None)
    assert row["lots"] == keys and row["gate"] == "pending"
