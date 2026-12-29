"""Run 98 regressions for the diagnostic-only search."""

import copy
import json
from pathlib import Path
import sys

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import snowrecon_rankoshi_resume as run
import check_snowrecon_rankoshi_resume as check


def report():
    return json.loads(run.REPORT.read_bytes())


def test_scope_only_pinned_records():
    cells, trim, belt, roads = run.source_rows()
    assert len(cells) == 170 and all(c["native"] == {"gate": "limit"} for c in cells)
    assert trim["gate"] == "limit" and trim["stage"] == "trim"
    assert len([r for _, r, t in belt if t is None and r["gate"] == "limit"]) == 42
    assert len([t for _, r, t in belt if t and t["gate"] == "limit"]) == 3
    assert len(roads) == 75 and all(r["gate"] == "road" and r["stage"] == "trim" for r in roads)
    groups = report()["groups"]
    check.scope(groups)
    for group in run.GROUPS:
        altered = copy.deepcopy(groups)
        altered[group]["rows"].pop(0)
        with pytest.raises(ValueError):
            check.scope(altered)


def test_threshold_no_rounding():
    assert run.road_pass(1000)
    assert not run.road_pass(1000.00001)
    assert not run.road_pass(None)


@pytest.mark.parametrize("kind", ["国道", "都道府県道", "市町村道", "市区町村道等", "その他"])
def test_in_use_public_roads_only(kind):
    fields = dict(rdCtg=kind, state="通常部")
    public = run.b.scan.public_rdcl
    assert public(fields) == (kind in ("国道", "都道府県道", "市町村道"))
    assert not public(dict(fields, state="建設中"))
    assert not public(dict(fields, lfSpanTo=True))


def test_station_never_votes_without_natural_return():
    rows = report()["groups"][run.C]["rows"]
    assert all(not run.inputs.natural_pass(r) and r["votes"] is None for r in rows)
    assert all(r["road_m"] == min(r[k]["distance_m"] for k in ["osm", "gsi"]) for r in rows)
    assert len({tuple(r["low"]) for r in rows}) == 1
    assert sum(r["replay"] == "bst" for r in rows) == run.CAPS[run.C][0]


def test_station_votes_are_grids_not_points():
    # Synthetic relative offsets, in metres. The point at exactly 10 m counts.
    stations = run.b.lidar.station_votes
    bottoms = [(i, 0, 0, 150) for i in range(11)] + [(0, 0, 0, 151), (11, 10, 0, 150), (12, 10.01, 0, 150)]
    assert next(stations(bottoms))[1] == 12
    assert next(stations(bottoms[:-2]))[1] == 11


def test_caps_and_overflow():
    for k, (slots, tiles) in run.CAPS.items():
        cap = run.budget(k)
        assert cap.reserve(set(range(tiles)), slots)
        assert not cap.reserve(set()) and not cap.reserve({tiles}, 0)
    groups = report()["groups"]
    assert groups[run.A]["funnel"]["stages"]["survey"]["limit"] == sum(
        r["gate"] == "limit" for r in groups[run.A]["rows"] if r["stage"] == "survey"
    )
    groups[run.B]["slots"] = run.CAPS[run.B][0] + 1
    with pytest.raises(ValueError, match="budget"):
        check.scope(groups)


def test_dedup_including_alternatives():
    used = run.exclusions()
    for commit in run.PINS:
        assert run.prior.book_hashes(run.pinned(commit)["sites"]) <= used
    for site in report()["sites"]:
        hashes = run.prior.book_hashes([site])
        assert len(hashes) == len(site["map"]["parcels"]) and not hashes & used
        used.update(hashes)


def test_objective_cannot_escape():
    original = run.inputs.policy()
    objective = run.Search({}, run.budget(run.A), set()).policy
    assert objective["mesh_src"] == "G02-22"
    with pytest.raises(TypeError):
        objective["mesh_src"] = "G02-12"
    with pytest.raises(TypeError):
        json.dumps(objective)
    with pytest.raises(ValueError):
        run.inputs.stamped(run.inputs.RESUME, objective)
    assert run.inputs.policy() == original and original["mesh_src"] == "G02-12"


def test_discretion_is_one_measured_miss_only():
    for value, accepted in [(145, True), (144.999, False)]:
        result = run.resume.exception(dict(relief_1a=value, median=160, p25=151))
        assert bool(result) == accepted
        if accepted:
            assert result[1]["measured_m"] == str(value) and result[1]["shortfall_m"] == "5"
    assert not run.resume.exception(dict(relief_1a=149, median=149, p25=150))


def test_privacy():
    for f in (run.REPORT, run.PACKET, run.REPORT.with_suffix(".html"), run.MANIFEST):
        check.privacy(f.read_text())
    with pytest.raises(ValueError):
        check.privacy("owner")


def test_registered_inputs_include_dedup_and_both_companions():
    inputs = run.inputs
    product = inputs.RANKOSHI_RESUME
    assert "parcel_geometries" in inputs.BATCH_READS[product]["plots"]
    assert inputs.POLICY_READS[product] == inputs.POLICY_READS[inputs.RESUME]
    assert inputs.cached_payload(product)["groups"] == report()["groups"]
    assert report()["_inputs"] == {
        **run.stamp(),
        inputs.RANKOSHI_PACKET: report()["packet_sha256"],
        inputs.RANKOSHI_MANIFEST: report()["manifest_sha256"],
    }
