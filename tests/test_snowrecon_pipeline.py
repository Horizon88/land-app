"""Run 80 inventory, gate ordering and read-only control assertions."""
import json
from pathlib import Path
import sys
from unittest.mock import patch

import pytest

with patch.object(sys, "path", [str(Path(__file__).resolve().parents[1] / "scripts"), *sys.path]):
    import snowrecon_pipeline as pipeline

b = pipeline.batch
bst = pipeline.bst
grid = pipeline.grid
inputs = pipeline.inputs


def test_pre_run80_boundary():
    rows = grid.extend({}, b.read(inputs.GRID))
    counts = pipeline.cohort(rows)
    assert sum(c["limit"] for c in counts.values()) == 385
    assert sum(c["unknown"] for c in counts.values()) == 322
    prior = next(k for k,r in rows.items() if r["town"] in b.BELT_TOWNS and r.get("resumed_from"))
    rows[prior] = dict(rows[prior], screen="snow")
    with pytest.raises(ValueError, match="outside"):
        pipeline.cohort(rows)


def test_pinned_windows_and_no_previous_targets():
    codes = {Path(r["url"]).name[:5] for r in b.read(pipeline.MANIFEST)}
    windows = bst.windows(pipeline.TOWNS, resumed=True)
    delta = set(b.resumed_cells(pipeline.TOWNS))
    assert len(delta) == 240
    assert {k for _, ids, *_ in windows for k in ids} == delta
    assert all(w[4] and set(w[4]) <= codes for w in windows)
    assert delta.isdisjoint(b.resumed_cells(b.BELT_TOWNS))
    assert delta.isdisjoint(grid.A13_EXTENSION)
    assert set(pipeline.TOWNS).isdisjoint(grid.OUTSIDE_TOWNS)
    prior = b.read(inputs.TARGETS)["v2"]
    assert delta.isdisjoint(b.town_targets(prior, b.NORTH_KINDS, pipeline.TOWNS))
    assert not (set(pipeline.TOWNS) & {name for _,name in b.japan.LISTED})


def test_pipeline_scoped_cli(monkeypatch):
    args = ["batch", "--region", "hokkaido", "--mode", "bst", "--targets-since", "v3", "--towns"]
    with patch.object(bst, "run") as run:
        monkeypatch.setattr(sys, "argv", args + [",".join(reversed(pipeline.TOWNS))])
        with pytest.raises(SystemExit):
            b.main()
        monkeypatch.setattr(sys, "argv", args + [",".join(pipeline.TOWNS), "--doyu-mode", "outside"])
        with pytest.raises(SystemExit):
            b.main()
        run.assert_not_called()
        monkeypatch.setattr(sys, "argv", args + [",".join(pipeline.TOWNS)])
        b.main()
        run.assert_called_once_with(pipeline.TOWNS, resumed=True, pipeline=True)


def test_shared_lot_and_reordering_are_rejected():
    plots = b.read(inputs.BATCH)["plots"]
    pid, row = next(iter(plots.items()))
    with pytest.raises(ValueError, match="shared"):
        pipeline.preservation(plots, dict(plots, duplicate=row))
    with pytest.raises(ValueError, match="changed"):
        pipeline.preservation(plots, {**plots, pid: dict(row, planner_rank=None)})


def test_no_policy_promotion():
    stats = dict.fromkeys(["cells", "parcels", "clear", "bases", "adjacent", "grown", *bst.GATES], 1)
    assert pipeline.blocking({}, dict(stats, graded_only=1)) == "graded_only"
    assert pipeline.blocking({}, dict(stats, policy_hold=1)) == "policy_hold"
    assert pipeline.blocking({}, dict(stats, floor=0)) == "floor"
    assert pipeline.blocking({"forest": 1}, {"cells": 0}) == "forest"


def test_station_stage_requires_batch_cli(tmp_path, monkeypatch):
    # Dispatch depends on the batch interface, never an auxiliary filename.
    monkeypatch.setattr(pipeline, "ROOT", tmp_path)
    with patch.object(pipeline, "cli") as invoke:
        assert pipeline.station_stage() == "ran"
        invoke.assert_called_once_with("batch", "--region", "hokkaido", "--restation", "road", "--all-road")


def test_graded_hold_follows_shared_policy():
    plots = b.read(inputs.BATCH)["plots"]
    default = b.read("scripts/snowrecon_policy.json")
    enabled = dict(default, return_graded=True)
    assert bst.policy_hold(plots["HB-021"], default) == "graded_only"
    assert bst.policy_hold(plots["HB-021"], enabled) is None
    # The independent Kamikawa floor still applies.
    assert bst.policy_hold(plots["HB-029"], enabled) == "policy_hold"


def test_published_funnel():
    report = inputs.cached_payload(inputs.PIPELINE)
    assert list(report["towns"]) == pipeline.TOWNS
    assert report["ranked"] == len(b.read(inputs.BATCH)["plots"])
    assert report["audit"] == len(inputs.load_audit())
    rows = inputs.cached_payload(inputs.RESTATION)["rows"]
    assert report["station_rows"] == len(rows)
    counts = pipeline.cohort(grid.extend({}, b.read(inputs.GRID)))
    for name, r in report["towns"].items():
        assert r["screens"] == counts[name]
        stats = r["bst"]
        assert stats["cells"] == len(set(b.resumed_cells([name])))
        assert r["blocking_gate"] == pipeline.blocking(counts[name], stats)
        assert r["published"] or r["blocking_gate"]
        assert all(v >= 0 and type(v) is int for v in stats.values())
        chain = [stats.get(g, 0) for g in ("bases", "adjacent", "grown", *bst.GATES)]
        assert chain == sorted(chain, reverse=True)
        from scripts.check_snowrecon_privacy import check_component_counts
        check_component_counts(r["components"], stats["cells"])
        assert r["components"].get("seeds", 0) == stats.get("grown", 0)
        assert r["station"] == "ran"
        assert r["station_rows"] == sum(row["town"] == name for row in rows)


def test_daily_hb_history_is_closed():
    from scripts.check_snowrecon_privacy import checked_hb_history
    history = dict(first_seen="2026-12-28", days_on_market=0, price_drops=[], total_drop_pct=0)
    assert checked_hb_history(history) == {}
    for bad in (dict(price_drops=["text"]), dict(first_seen="text"), dict(days_on_market=True),
                dict(total_drop_pct="0")):
        with pytest.raises(ValueError):
            checked_hb_history({**history, **bad})


def test_component_uses_complete_cohort_and_closed_counts(monkeypatch, tmp_path):
    import snowrecon_components as components
    from scripts.check_snowrecon_privacy import check_component_counts

    output = tmp_path / "counts.json"
    args = ["components", "--pipeline-output", str(output), "--towns"]
    with patch.object(components, "build") as build:
        monkeypatch.setattr(sys, "argv", args + [",".join(pipeline.TOWNS[:-1])])
        with pytest.raises(SystemExit):
            components.main()
        build.assert_not_called()
        monkeypatch.setattr(sys, "argv", args + [",".join(pipeline.TOWNS)])
        components.main()
        build.assert_called_once_with(pipeline=output)
    town = inputs.cached_payload(inputs.PIPELINE)["towns"][pipeline.TOWNS[0]]
    for change in (dict(stops={"text": 1}), dict(lots="text"), dict(study=-1)):
        with pytest.raises(ValueError):
            check_component_counts({**town["components"], **change}, town["bst"]["cells"])


def test_hourly_view_snapshot():
    from scripts import check_snowrecon_privacy as privacy
    from scripts.shards import Store

    store = Store(privacy.DOCS)
    with store.locked():
        cards = store.read_parts(store.manifest(), want={"Japan"})
    views = privacy.check_batch_views(cards)
    assert len(views) == 11
    card = next(c for c in cards if c.get("snowrecon_id") in views)
    original = card.pop("view_v")
    with pytest.raises(ValueError, match="batch views"):
        privacy.check_batch_views(cards)
    card["view_v"] = str(original)
    with pytest.raises(ValueError, match="batch views"):
        privacy.check_batch_views(cards)
