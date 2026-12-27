"""Metre-only fixtures for Run 75."""
from pathlib import Path
import sys
from unittest.mock import patch

import pytest
import shapely as sh

with patch.object(sys, "path", [str(Path(__file__).resolve().parents[1]/"scripts"), *sys.path]):
    import snowrecon_forest as forest
    import snowrecon_batch as batch
    import snowrecon_bst as bst
    import snowrecon_inputs as inputs
    import snowrecon_merge as merge
    import snowrecon_opportunity as grid
    import check_snowrecon_privacy as privacy

LISTED = ("後志", "蘭越町")
LOT = sh.box(0, 0, 100, 100)
EMPTY = sh.Polygon()


@pytest.mark.parametrize("distance,clear", [(40, True), (30, False), (20, False), (-5, False)])
def test_screen(distance, clear):
    area = sh.box(100+distance, 0, 200, 100)
    row = forest.screened_gate(LOT, EMPTY, EMPTY, LISTED, envelope=area)
    assert (row["base_clear"] is True) == clear
    assert row["doyu_basis"] == ("outside-a13-forest" if clear else "unverified")
    assert row["skithru"] == "unverified"
    assert not any("owner" in key for key in row)


def test_contradiction_and_unlisted():
    with pytest.raises(ValueError, match="contradicts"):
        forest.screened_gate(LOT, EMPTY, EMPTY, LISTED, LOT, envelope=EMPTY)
    town = ("後志", "共和町")
    assert forest.screened_gate(LOT, EMPTY, EMPTY, town, envelope=LOT) == forest.screened_gate(LOT, EMPTY, EMPTY, town)
    assert forest.screened_gate(LOT, EMPTY, LOT, LISTED, envelope=EMPTY)["base_clear"] is False
    assert forest.screened_gate(LOT, EMPTY, EMPTY, None, envelope=EMPTY)["base_clear"] == "unverified"


def test_cells_and_layers():
    assert [forest.layer_kind(f"sample{i:02}.shp") for i in range(7,11)] == ["forest","kokuyu","private_plan","hoan"]
    assert forest.cell_screen(LOT, EMPTY) == "whole"
    assert forest.cell_screen(LOT, LOT) == "inside"
    assert forest.cell_screen(LOT, sh.box(115, 0, 200, 100)) == "partial"


def test_no_ski_credit_inside_envelope(monkeypatch):
    monkeypatch.setattr(bst.b.core, "local_crs", lambda g: None)
    monkeypatch.setattr(bst.b.core, "to_metres", lambda g, crs: g)
    ski = sh.box(100, 0, 200, 100)
    tree = sh.STRtree([sh.box(140, 0, 190, 100)])
    assert bst.outside_indices([LOT, ski], tree) == [0]
    with pytest.raises(ValueError, match="pinned"):
        bst.outside_rows([(LOT, {}, None)], tree, {})


def test_grid_partial_is_not_open():
    rows = {0: dict(screen="open", doyu_screen="partial"),
            1: dict(screen="open", doyu_screen="whole"),
            2: dict(screen="relief", doyu_screen="partial")}
    grid.finish_listed(rows)
    assert [r["screen"] for r in rows.values()] == ["doyu_partial", "open", "relief"]


def test_a13_and_ski_policy_are_independent():
    import csv
    policy = batch.read("scripts/snowrecon_policy.json")
    assert policy["accept_a13_outside"] is False
    allowed = dict(policy, accept_a13_outside=True)
    pid, original = next((k, r) for k, r in batch.read(inputs.BATCH)["plots"].items()
                         if inputs.ready(r, {}) and len(r["parcels"]) > 1)
    refs = original["parcels"]
    row = dict(original, lane="doyu-outside", base_clear=True, return_mode="natural",
               resort=None, resort_km=None, skithru_share=0, base_ha=original["area_ha"],
               skithru_ha=0, skithru_parcels=[], base_parcels=refs)
    del row["parcels"]
    assert not inputs.ready(row, allowed)
    row.update(doyu_basis=forest.OUTSIDE, doyu_pct=0, doyu_src=forest.OUTSIDE_SOURCE)
    assert not inputs.ready(row, {})
    assert not inputs.ready(row, policy)
    assert not inputs.ready(row, dict(policy, allow_skithrough=True))
    assert inputs.ready(row, allowed)
    assert not inputs.ready(dict(row, doyu_pct=1), allowed)
    assert not inputs.ready(dict(row, base_clear="unverified"), allowed)
    assert not inputs.ready(dict(row, return_mode="graded"), allowed)
    card, = merge.batch_cards({"plots": {pid: row}})
    assert card["jp_bonus"]["base_clear"] == "unverified" and card["batch"]["bst_ready"] is False
    ski = dict(row, base_parcels=refs[:-1], skithru_parcels=refs[-1:], base_ha=8, skithru_ha=2)
    both = dict(allowed, allow_skithrough=True)
    assert not inputs.ready(ski, allowed)
    assert not inputs.ready(ski, dict(policy, allow_skithrough=True))
    assert inputs.ready(ski, both)
    for plot, approved in ((row, allowed), (ski, both)):
        audit = {pid: dict(status="ok", input_sha256=inputs.parcel_digest(plot))}
        def handoff(flags):
            return csv.DictReader(inputs.batch_csv({pid: plot}, set(), audit, policy=flags).splitlines())
        assert not list(handoff(policy))
        rows = list(handoff(approved))
        assert len(rows) == len(refs) and "doyu_basis" not in rows[0]
        assert not list(handoff(dict(approved, accept_a13_outside=False)))


def test_legacy_card_does_not_promote_a13_alone():
    data = dict(forest={"fixture": dict(doyu_basis=forest.OUTSIDE, base_clear=True)}, resorts={})
    row = dict(cf="Japan", snowrecon_id="fixture")
    merge.add_japan_evidence([row], data)
    assert row["base_clear"] == row["jp_bonus"]["base_clear"] == "unverified"
    assert data["forest"]["fixture"]["base_clear"] is True


def test_unclassified_forest_alone_blocks(monkeypatch, tmp_path):
    import hashlib
    import json
    path = tmp_path / forest.ZIPS["Hokkaido"]
    path.write_bytes(b"fixture")
    (tmp_path / "data").mkdir()
    pins = {path.name: hashlib.sha256(path.read_bytes()).hexdigest()}
    (tmp_path / "data/snowrecon_permits.json").write_text(json.dumps({"_sources": pins}))
    monkeypatch.setattr(forest, "ROOT", tmp_path)
    loaded = []

    def source(path, kind, bounds, *, simplify, windowed):
        assert not simplify and windowed
        loaded.append(kind)
        return [LOT] if kind == "forest" else []

    monkeypatch.setattr(forest, "load_kind", source)
    tree = forest.load_envelope(path, LOT)
    assert loaded == ["forest", "kokuyu", "private_plan"]
    assert not forest.outside(LOT, sh.union_all(tree.geometries))
    path.write_bytes(b"altered")
    with pytest.raises(ValueError, match="unreviewed"):
        forest.load_envelope(path, LOT)


def test_registry_packet_is_allowlisted(tmp_path, monkeypatch):
    import shutil
    docs = tmp_path / "docs"
    shutil.copytree(privacy.DOCS / "evidence/run75", docs / "evidence/run75", ignore=shutil.ignore_patterns("*.jpg"))
    for directory in ("data", "scripts"):
        (tmp_path / directory).symlink_to(privacy.DOCS.parent / directory)
    monkeypatch.setattr(privacy, "DOCS", docs)
    privacy.check_forest_review()
    packet = docs / "evidence/run75/registry.csv"
    packet.write_text(packet.read_text().replace("status", "owner"))
    with pytest.raises(ValueError, match="registry"):
        privacy.check_forest_review()


def test_cli_defaults_to_priority_order(monkeypatch):
    calls = []
    monkeypatch.setattr(bst, "run", lambda towns, **kwargs: calls.append((towns, kwargs)))
    monkeypatch.setattr(sys, "argv", ["batch", "--region", "hokkaido", "--mode", "bst",
                                     "--towns", "蘭越町,ニセコ町"])
    batch.main()
    assert calls == [(["ニセコ町", "蘭越町"], {"outside": True})]


def test_mixed_batch_separates_listed_towns(monkeypatch):
    calls = []
    monkeypatch.setattr(bst, "run", lambda towns, **kwargs: calls.append((towns, kwargs)))
    args = ["batch", "--region", "hokkaido", "--mode", "bst", "--towns", "共和町,ニセコ町"]
    monkeypatch.setattr(sys, "argv", args)
    batch.main()
    assert calls == [(["ニセコ町"], {"outside": True}), (["共和町"], {"northern": False})]
    calls.clear()
    monkeypatch.setattr(sys, "argv", args + ["--doyu-mode", "exclude"])
    batch.main()
    assert calls == [(["共和町"], {"northern": False})]


@pytest.mark.parametrize("accept_a13,allow_ski", [(False, False), (True, False), (False, True), (True, True)])
def test_combined_bst_gates(accept_a13, allow_ski):
    policy = dict(accept_a13_outside=accept_a13, allow_skithrough=allow_ski)
    assert set(inputs.BST_LANES) == {"base+skithrough", "trim-bst", "doyu-outside"}
    original = next(r for r in batch.read(inputs.BATCH)["plots"].values()
                    if inputs.ready(r, {}) and len(r["parcels"]) > 1)
    refs = original["parcels"]
    ski = dict(original, lane="base+skithrough", base_clear=True, base_ha=8, skithru_ha=2,
               base_parcels=refs[:-1], skithru_parcels=refs[-1:])
    del ski["parcels"]
    trimmed = dict(ski, lane="trim-bst", parent_id=next(iter(batch.read(inputs.TRIM)["parents"])))
    outside = dict(ski, lane="doyu-outside", doyu_basis=forest.OUTSIDE,
                   doyu_src=forest.OUTSIDE_SOURCE, doyu_pct=0)
    base = dict(outside, base_parcels=refs, skithru_parcels=[], skithru_ha=0)
    assert not inputs.ready(dict(trimmed, parent_id=None), policy)
    assert not inputs.ready(dict(trimmed, skithru_parcels=[], skithru_ha=0), policy)
    for row, expected in ((ski, allow_ski), (trimmed, allow_ski), (outside, accept_a13 and allow_ski),
                          (base, accept_a13)):
        assert inputs.ready(row, policy) is expected
        for veto in (dict(base_ha=2), dict(floor="fail"), dict(road_m=1001), dict(tbar=False),
                     dict(cat=False), dict(permit="blocked"), dict(land_use="blocked"),
                     dict(return_mode="graded"), dict(coverage_ratio=.95), dict(relief_1a=149),
                     dict(steep_msr={"median": 100}), dict(handoff_lane="verify-doyu")):
            assert not inputs.ready(dict(row, **veto), policy)


def test_batch_history_only_accepts_reviewed_empty_snapshot():
    card = {"deck": "hokkaido-batch"}
    snapshot = dict(card, first_seen="2026-12-28", days_on_market=0, price_drops=[], total_drop_pct=0)
    assert privacy.checked_hb_history(card) == privacy.checked_hb_history(snapshot) == card
    assert privacy.checked_hb_history(dict(snapshot, extra=True)) == dict(card, extra=True)
    for change in (dict(first_seen="text"), dict(first_seen="2026-12-27"), dict(days_on_market=1),
                   dict(price_drops=["text"]), dict(days_on_market=False),
                   dict(total_drop_pct=1)):
        with pytest.raises(ValueError, match="batch listing history"):
            privacy.checked_hb_history(dict(snapshot, **change))
    with pytest.raises(ValueError, match="batch listing history"):
        privacy.checked_hb_history(dict(card, price_drops=[]))


@pytest.mark.parametrize("component,outside,ski,eligible", [
    (True, False, False, True),
    (True, False, True, False),
    (True, True, False, False),
    (False, True, False, True),
    (False, True, True, True),
    (False, False, False, False),
    (False, False, True, True),
])
def test_component_and_a13_parcel_roles(monkeypatch, component, outside, ski, eligible):
    monkeypatch.setattr(batch.core, "local_crs", lambda g: None)
    monkeypatch.setattr(batch.core, "to_metres", lambda g, crs: g)
    monkeypatch.setattr(batch, "ski_overlap", lambda *args: True)
    base = [(sh.box(0, 0, 200, 200), {}, None)]
    upper = [(sh.box(0, 200, 200, 300), {}, None)] if ski else []
    stats = batch.Counter()
    bst.evaluate("fixture", base, upper, None, None, stats, outside=outside,
                 component={"graded": False} if component else None)
    assert stats["blocked"] == int(eligible)
    assert stats["geometry"] == int(not eligible)


@pytest.mark.parametrize("mode", [[], ["--mode", "bst"]])
def test_restation_cannot_mix_with_outside(monkeypatch, mode):
    args = ["batch", "--region", "hokkaido", "--restation", "road", "--all-road",
            "--doyu-mode", "outside", *mode]
    monkeypatch.setattr(sys, "argv", args)
    with pytest.raises(SystemExit) as error:
        batch.main()
    assert error.value.code == 2
