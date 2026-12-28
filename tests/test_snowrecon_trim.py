"""Run 74. Synthetic distances below are local metres, never geographic evidence."""
from pathlib import Path
import sys
from unittest.mock import patch

import pytest
import shapely as sh

with patch.object(sys, "path", [str(Path(__file__).resolve().parents[1] / "scripts"), *sys.path]):
    import snowrecon_trim as trim
    import snowrecon_merge as merge
    import snowrecon_bst_publish as publisher


def strips(count):
    return [sh.box(100*i, 0, 100*(i+1), 100) for i in range(count)]


def test_whole_lots_parent_first_and_national_excluded():
    lots = strips(12)
    empty = sh.STRtree([])
    public = sh.STRtree([lots[11]])
    clear, ski = trim.bst.roles(lots, sh.STRtree(lots[8:]), empty, public)
    assert clear == list(range(8)) and ski == [8, 9, 10]
    links = {i: {i+1} for i in range(11)}
    links[7].add(10)
    plans = list(trim.extensions(clear, set(ski), set(range(10)), links, lots))
    assert plans[:2] == [[8], [8, 9]]
    assert plans[-1] == [8, 9, 10]
    assert all(11 not in plan for plan in plans)
    assert trim.choose([dict(verdict="relief", base_ha=8), dict(verdict="passed", base_ha=8)])["verdict"] == "passed"


def test_split_and_growth_caps():
    lots = strips(16)
    links = {i: {i-1, i+1} for i in range(len(lots))}
    assert list(trim.extensions([0, 1, 2], set(range(3, 16)), {3}, links, lots))[-1] == list(range(3, 12))
    assert len(list(trim.extensions([0, 1, 2, 3], set(range(4, 16)), set(), links, lots))[-1]) == 10
    assert trim.choose([dict(verdict="relief", base_ha=6), dict(verdict="passed", base_ha=3)])["base_ha"] == 3


def test_majority_reconstruction_and_strict_mismatch(monkeypatch):
    monkeypatch.setattr(trim.b.core, "to_metres", lambda g, crs: g)
    monkeypatch.setattr(trim.b.core, "local_crs", lambda g: None)
    lots = strips(3)
    plot = sh.box(0, 0, 250, 100)
    ids, delta = trim.reconstruct(plot, lots)
    assert ids == {0, 1} and delta == pytest.approx(20)
    assert trim.reconstruction_gate(ids, delta) == "reconstruction_mismatch"
    assert trim.reconstruction_gate(ids, 5) == "matched"
    assert trim.reconstruction_gate(set(), 100) == "no_majority"


def test_registry_lane_does_not_inherit_clearance():
    row = {"base_clear": False, "block_basis": "hoan"}
    assert trim.eligible(row)
    assert trim.lane(("後志", "蘭越町")) == "verify-doyu"
    assert trim.lane(("後志", "共和町")) == "trim-bst"
    assert trim.lane(None) == "verify-doyu"
    assert row["base_clear"] is False
    assert not trim.eligible(dict(row, block_basis="kokuyu"))


def test_local_components_and_dropped_public_lot(monkeypatch):
    import numpy as np
    monkeypatch.setattr(trim.b.core, "to_metres", lambda g, crs: np.asarray(g) if isinstance(g, list) else g)
    monkeypatch.setattr(trim.b.core, "local_crs", lambda g: None)
    lots = strips(10)
    empty = sh.STRtree([])
    rows = [(g, {}, None) for g in lots]
    def assemble(protected, public=()):
        indices = (sh.STRtree(protected), empty, [], empty, empty, empty)
        return trim.classify(sh.union_all(lots), rows, indices, sh.STRtree(public), empty)

    report, plans = assemble(lots[8:])
    assert report["parent_lots"] == 10
    assert plans[-1]["base_ids"] == list(range(8)) and plans[-1]["ski_ids"] == [8, 9]
    report, plans = assemble(lots[8:], [lots[9]])
    assert report["dropped_ids"] == [9] and plans[-1]["ski_ids"] == [8]
    _, split = assemble([lots[4]])
    assert [p["base_ha"] for p in split] == [4, 5]
    assert trim.choose([dict(p, verdict="passed") for p in split])["base_ids"] == list(range(5, 10))
    links = {i: {i-1, i+1} for i in range(10)}
    assert trim.grow_base([0, 1], range(10), {0, 1}, links, lots) == [0, 1, 2]


def test_trim_card_policy_and_csv_require_audit(monkeypatch):
    import csv
    import json
    inputs = trim.inputs
    plots = trim.b.read(inputs.BATCH)["plots"]
    pid, original = next((k, r) for k, r in plots.items() if inputs.ready(r, {}) and len(r["parcels"]) > 1)
    row = original.copy()
    refs = row.pop("parcels")
    row.update(lane=trim.LANE, parent_id=trim.FIRST[0], base_parcels=refs[:-1], skithru_parcels=refs[-1:],
               base_ha=8, skithru_ha=2, skithru_share=.2, base_clear=True, return_mode="natural",
               resort=None, resort_km=None, added_base=0, added_ski=0, approximate=False)
    data = {pid: row}
    card, = merge.batch_cards({"plots": data})
    assert card["handoff_lane"] == "hokkaido-batch" and card["batch"]["parent_id"] == row["parent_id"]
    assert not inputs.ready(row, {})
    policy = inputs.ROOT / "scripts/snowrecon_policy.json"
    read = Path.read_bytes
    monkeypatch.setattr(Path, "read_bytes", lambda p: inputs.encode_policy({"allow_skithrough": True})
                        if p == policy else read(p))
    assert not list(csv.DictReader(inputs.batch_csv(data, set(), {}).splitlines()))
    audit = {pid: dict(input_sha256=inputs.parcel_digest(row), status="ok")}
    handoff = list(csv.DictReader(inputs.batch_csv(data, set(), audit).splitlines()))
    assert [r["role"] for r in handoff] == ["base"] * (len(refs)-1) + ["skithru"]
    assert all(r["parent_id"] == row["parent_id"] for r in handoff)
    row.update(road_src="gsi_rdcl", rdCtg="市町村道")
    combined = list(csv.DictReader(inputs.batch_csv(data, set(), audit).splitlines()))
    assert all(r["parent_id"] == row["parent_id"] and r["road_src"] == row["road_src"]
               and r["rdCtg"] == row["rdCtg"] and r["parcel_municipality"] == row["municipality"]
               for r in combined)
    assert [r["role"] for r in combined] == [r["role"] for r in handoff]
    assert all(set(p) == {"所在", "地番", "area_m2"} for p in inputs.parcel_refs(row))
    with pytest.raises(ValueError):
        inputs.batch_csv(data, {row["parent_id"]}, audit)


def test_trim_funnel_rejects_free_text():
    from scripts.check_snowrecon_privacy import check_trim
    data = trim.inputs.cached_payload(trim.inputs.TRIM)
    forest = trim.inputs.cached_payload(trim.inputs.FOREST)
    check_trim(data, forest)
    data["parents"][trim.FIRST[0]]["owner"] = ""
    with pytest.raises(ValueError):
        check_trim(data, forest)


def test_ten_lot_valley_runs_multiscale_and_withholds_registry(monkeypatch):
    """Synthetic metres. Exercise the actual terrain engine with stub site services."""
    import numpy as np
    from rasterio.transform import from_origin

    b = trim.b
    lots = [sh.box(0, 54*i, 200, 54*(i+1)) for i in range(10)]
    rows = [(g, {}, None) for g in lots]
    empty = sh.STRtree([])
    indices = (sh.STRtree(lots[8:]), empty, [], empty, empty, empty)
    monkeypatch.setattr(b.core, "local_crs", lambda g: None)
    monkeypatch.setattr(b.core, "to_metres", lambda g, crs: np.asarray(g) if isinstance(g, list) else g)
    monkeypatch.setattr(b.core, "transformer", lambda *args: lambda x, y: (x, y))
    monkeypatch.setattr(b.lidar, "prefetch", lambda g: None)
    monkeypatch.setattr(b.lidar, "surface", lambda g: (None, None, 1, 180, "0"*64))

    def resample(g, raw, src, step, origin_offset=(0, 0)):
        height = 540 // step + 1
        z = np.repeat(np.arange(height, dtype=float)[::-1, None], 66, axis=1) * step / 3
        return z, from_origin(0, height * step, step, step), np.ones_like(z, dtype=bool)

    monkeypatch.setattr(b.lidar, "resample", resample)
    monkeypatch.setattr(b, "access", lambda low, roads: (0, low))
    monkeypatch.setattr(b, "floor", lambda *args, **kwargs: "pass")
    monkeypatch.setattr(trim.bst, "cat_route", lambda *args: dict(feasible=True, cat_route_km=1))
    monkeypatch.setattr(trim.bst, "lift_line", lambda *args: (dict(tbar_len_m=200), sh.LineString([(10, 5), (10, 205)])))
    def publish_trim(*args, outside=False):
        assert outside is False
        return args[-3]

    monkeypatch.setattr(publisher, "make_row", publish_trim)
    monkeypatch.setattr(publisher, "anchors", lambda: {})
    monkeypatch.setattr(b.scan, "resort_view", lambda *a: {})
    report, plans = trim.classify(sh.union_all(lots), rows, indices, empty, empty)
    assert report["parent_lots"] == 10
    result = trim.evaluate(plans[-1], rows, indices, empty, "", "Shiribeshi", trim.LANE)
    assert result["verdict"] == "passed" and result["passed"] == list(trim.GATES)
    assert len(result["result"]["return_msr"]["estimates"]) == 16
    held = trim.evaluate(plans[-1], rows, indices, empty, "", "Shiribeshi", "verify-doyu")
    assert held["result"] is None and held["lane"] == "verify-doyu"


def test_funnel_gate_counts_must_reconcile():
    reports = trim.inputs.cached_payload(trim.inputs.TRIM)["parents"]
    batch = trim.inputs.cached_payload(trim.inputs.BATCH)["plots"]
    audits = trim.inputs.load_audit()
    trim.validate(reports, batch, audits)
    record = next(r for r in reports.values() if r["assemblies"])
    record["gates"]["tbar"] += 1
    with pytest.raises(ValueError, match="trim evidence"):
        trim.validate(reports, batch, audits)


@pytest.mark.parametrize("failure,stop", [
    (None, "registry"), ("relief", "relief"), ("return", "return"),
    ("track", "return"), ("steep", "steep"), ("pending", "coverage"),
])
def test_bounded_trim_counts_accepted_prefix(monkeypatch, failure, stop):
    """A bounded registry hold passes terrain. A failed gate stops the prefix."""
    b = trim.b
    rows = [(sh.box(0, 0, 200, 200), {}, None), (sh.box(0, 200, 200, 300), {}, None)]
    plan = dict(base_ids=[0], ski_ids=[1])
    monkeypatch.setattr(b.core, "local_crs", lambda g: None)
    monkeypatch.setattr(b.core, "to_metres", lambda g, crs: g)
    monkeypatch.setattr(b, "seam_overlap", lambda *args: False)
    monkeypatch.setattr(b, "ski_overlap", lambda *args: False)
    monkeypatch.setattr(b, "status", lambda *args: "none")
    monkeypatch.setattr(b.inputs, "policy", lambda: {"accept_bounded_voids": True})
    monkeypatch.setattr(b.lidar, "prefetch", lambda g: None)
    monkeypatch.setattr(b.lidar, "verify", lambda *args, **kwargs: dict(
        coverage_ratio=.995, relief_1a=None, graded_3m=None, graded_5m=None, dem1a_sha256=None))

    def bounded(*args, evidence, **kwargs):
        evidence["low"] = ({}, {}, None, None, None, None, None)
        return dict(coverage_ratio=.995)

    monkeypatch.setattr(b.lidar, "verify_bounded", bounded)
    monkeypatch.setattr(b.lidar, "bounded_pass", lambda report: True)
    monkeypatch.setattr(b, "terrain_failure", lambda row: failure)
    report = trim.evaluate(plan, rows, [None]*5, None, "", "Shiribeshi",
                           "verify-doyu" if failure is None else trim.LANE)
    assert report["result"] is None and report["verdict"] == stop
    assert report["passed"] == [g for g in trim.GATES if trim.STAGES.index(g) < trim.STAGES.index(stop)]
