import re
import sys
from pathlib import Path
from unittest.mock import patch
import pytest

with patch.object(sys, "path", [str(Path(__file__).resolve().parents[1] / "scripts"), *sys.path]):
    import snowrecon_r2_lever as d


def test_mask_partition_and_rungs():
    report = d.load(d.OUT)
    assert report["diagnostic"] and report["shadow_only"]
    cells = d.cells()
    assert len(cells) == 123
    assert [r["cell"] for r in report["cells"]] == [r["cell"] for r in cells]
    for entry, original in zip(report["cells"], cells):
        assert {k: entry[k] for k in original} == original
        assert set(entry["evidence"]) == {"R0", "R1", "R2"}
        assert entry["query_pixels"] <= entry["road_pixels"]
        assert entry["evidence"]["R0"]["floor_m"] is None and entry["evidence"]["R2"]["floor_m"] is None
    assert (
        report["r2_qualified_cells"]
        == report["r2_shadow_passes"]
        == report["distinct_shadow_sites"]
        == 0
    )
    assert report["disk"]["peak"] < 1.5 * 2**30
    assert min(report["disk"]["before"], report["disk"]["after"]) >= 5 * 2**30


def test_fields():
    assert d.FIELDS == ["parcelnb", "jurisdicti", "landgrossa", "taxyear"]
    props = dict.fromkeys(d.FIELDS)
    assert d.attrs(dict(properties=props)) == props
    with pytest.raises(ValueError):
        d.attrs(dict(properties=dict(props, extra=1)))
    for path in (d.TABLE, d.OUT):
        assert not re.search(
            r"owner|situs|mailing|accountno|address|personal|registry", path.read_text(), re.I
        )


def test_gates_and_sites():
    report = d.load(d.OUT)
    rows = report["rows"]
    assert len({tuple(r["ids"]) for r in rows}) == len(rows)
    for r in rows:
        assert r["shadow_only"]
        assert "tier" not in r and "passed" not in r
        assert r["floor"] is r["capacity"] is None
        assert all(re.fullmatch("[0-9]{14}", key) for key in r["ids"])
        assert len(r["ids"]) <= {"single": 1, "high_point": 5, "return_directed": 8}[r["method"]]
        assert r["terrain_ready"] == (
            r["drop_m"] >= 150
            and r["return_m"] >= 150
            and r["road_m"] <= 1000
            and r["transport"]
            and not r["steep_sustained"]
        )
    assert report["site_examples"] == list(d.representatives(rows))
    assert len(report["site_examples"]) == report["terrain_ready_sites"] == 6
    assert sum(s["rows"] for s in report["site_examples"]) == report["terrain_ready"] == 56
    assert d.summary(rows) == {k: report[k] for k in d.summary(rows)}
    assert sum(r["routed"] for r in report["cells"]) == len(rows)
    assert report["max_nonsteep_return_m"] == max(
        (r["return_m"] for r in rows if not r["steep_sustained"]), default=None
    )


def test_decision_table():
    t = d.load(d.TABLE)
    assert t["diagnostic"] is t["shadow_only"] is True
    assert t["baseline"] == d.BASE and t["other_commits"][d.D2_FILE] == d.D2
    assert [t["controls"][r]["passes"] for r in ("R0", "R1", "R2")] == [12, 11, 15]
    assert "No negative controls" in t["caveat"]
    assert t["rows"]["NV"]["status"] == "pending"
    assert t["rows"]["OR"]["eastern_oregon"]["ready_rows"] == 115
    assert t["rows"]["OR"]["eastern_oregon"]["shadow_passes"] == ["10S43E02300"]
    assert [t["rows"][r]["r2_sites"] for r in ("MT", "ID", "WA", "OR", "WY")] == [12, 13, 11, 1, 0]
    assert t["rows"]["E-6-2"]["lidar_verdicts"] == {"weakened": 3, "not confirmed": 1}


def test_publish_only_diagnostics(monkeypatch):
    # Verify the complete write set without relying on a mutable baseline deck.
    writes = {}
    monkeypatch.setattr(d, "save", lambda path, value: writes.update({path: value}))
    monkeypatch.setattr(d, "report", lambda: d.load(d.OUT))
    monkeypatch.setattr(d.subprocess, "check_output", lambda *args, **kwargs: b"{}")
    monkeypatch.setattr(d, "decision_table", lambda *args: d.load(d.TABLE))
    monkeypatch.setattr(d.subprocess, "run", lambda *args, **kwargs: None)
    d.publish()
    assert set(writes) == {d.OUT, d.TABLE, d.REPORT}
    assert all(path.relative_to(d.ROOT).parts[0] == "data" for path in writes)
    assert writes[d.REPORT] == d.load(d.REPORT)
    assert all(r["shadow_only"] and r["diagnostic"] for r in writes.values())


def test_each_non_snow_gate_required():
    gates = {k: {"pass": True} for k in ("road", "steep", "intermediate", "transport", "vertical")}
    assert d.ready(gates)
    for key in gates:
        for value in (None, False):
            assert not d.ready({**gates, key: {"pass": value}})
    assert d.sites([["a", "b"], ["c", "d"], ["b", "c"]]) == [["a", "b", "c", "d"]]


def test_ledger_reconciles():
    report = d.load(d.REPORT)
    stats = report["inventory"]
    assert report["requested"] >= stats["records"] == stats["ambiguous"] + stats["screened"]
    assert stats["private"] + stats["tribal"] + stats["public"] == stats["screened"]
    assert report["qualified_cells"] == {"R0": 0, "R1": 27, "R2": 0}
    assert report["sources"]["fields"] == d.FIELDS
    assert len(report["sources"]["roads"]) == 23
    assert len(report["sources"]["tiles"]) == 36
    search = report["assembly_search"]
    assert stats["private"] == search["single"] + search.get("no_center", 0) + search.get("dtm_gap", 0)
    assert report["routed"] == sum(
        search.get(k, 0) for k in ("single", "high_point", "return_directed")
    ) - sum(search.get(k, 0) for k in ("short_relief", "invalid", "road_reject"))
    table = d.load(d.TABLE)
    assert table["rows"]["WY"]["previously_masked_cells"] + len(report["cells"]) == 158
    assert table["rows"]["WY"]["residual"]["terrain_ready_sites"] == report["terrain_ready_sites"]
    for state in ("MT", "ID", "WA", "OR", "WY", "NV"):
        r = table["rows"][state]
        assert sum(r["r0_sources"].values()) == r["r0_pass_rows"] >= r["r0_sites"]
        if state != "NV":
            assert r["r2_pass_rows"] >= r["r2_sites"] >= r["r2_sites_without_published_parcel_overlap"]


def test_lot_counts_and_discretion():
    rows = d.load(d.TABLE)["rows"]
    for state, counts, near in [
        ("MT", [9, 2, 1], 3),
        ("ID", [8, 2, 2, 1], 12),
        ("WA", [4, 4, 2, 0, 1], 14),
        ("OR", [1], 1),
        ("WY", [2, 2, 1, 0, 1], 0),
    ]:
        r = rows[state]
        groups = r["sites_by_lot_count"]
        assert groups == sorted(groups, key=lambda g: (len(g), g))
        assert [len(g) for g in groups] == [i for i, n in enumerate(counts, 1) for _ in range(n)]
        assert r["r2_near_rows"] == near
        assert r["r2_discretion_rows"] == len(r["r2_discretion"]) == int(state in ("MT", "WA"))
    for state, pid, margin in [
        ("MT", "07383224101010000", -3.74685645053273),
        ("WA", "P51096", -4.96677722081904),
    ]:
        (entry,) = rows[state]["r2_discretion"]
        assert entry["ids"] == [pid] and entry["margin"] == margin
