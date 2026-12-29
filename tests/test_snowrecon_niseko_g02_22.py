"""Regression checks for the listed-town preview."""

import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import snowrecon_niseko_g02_22 as run
import check_snowrecon_niseko_g02_22 as check


def report():
    return json.loads(run.REPORT.read_bytes())


def test_census_and_marginals():
    cells = run.inputs.cached_payload(run.inputs.FLOOR_CURRENCY)["cells"]
    for (town, data), counts in zip(run.census().items(), [(38, 10), (131, 61), (13, 6)]):
        assert tuple(r["pass"] for r in data["census"].values()) == counts
        assert all(cells[r["code"]][5] == "pass" and cells[r["code"]][0] == town for r in data["cells"])
        assert len(data["cells"]) == sum(counts)


def test_objective_not_serialisable():
    before = run.inputs.policy()
    policy = run.Search(run.TOWNS[0]).policy
    assert policy["mesh_src"] == "G02-22"
    with pytest.raises(TypeError):
        policy["mesh_src"] = before["mesh_src"]
    with pytest.raises(TypeError):
        json.dumps(policy)
    with pytest.raises(ValueError):
        run.inputs.stamped(run.inputs.RESUME, policy)
    assert run.inputs.policy() == before and before["mesh_src"] == "G02-12"


def test_registry_and_minimal_needs():
    site = report()["sites"][0]
    check.check_lane(site)
    for k, v in (("tier", "verified"), ("lane", "base"), ("needs", site["needs"] + ["tbar_flag"])):
        with pytest.raises(ValueError):
            check.check_lane(dict(site, **{k: v}))
    assert run.resume.needs(True, True, None, True) == ["mesh_src=G02-22", "verify-doyu"]
    assert run.resume.needs(False, False, None, True) == [
        "mesh_src=G02-22",
        "return_graded",
        "tbar_flag",
        "verify-doyu",
    ]
    with pytest.raises(ValueError):
        run.resume.needs(True, True, True, True)


def test_shared_margin():
    for v, expected in ((145, True), (144.99, False)):
        miss = run.resume.exception(dict(relief_1a=170, return_msr=dict(median=v, p25=140)))
        assert bool(miss) == expected
        if expected:
            assert miss[1]["shortfall_m"] == "5"


def test_caps_and_overflow():
    data = report()
    check.check_scope(data)
    for k, t in data["towns"].items():
        assert t["funnel"]["cell_limits"] == [
            r["code"] for r in t["cells"] if r["native"]["gate"] == "limit"
        ]
        assert all("gaps" in r for r in t["trials"] if r["gate"] == "coverage")
    cell = data["towns"][run.TOWNS[0]]["cells"][0]
    budget = run.c.Budget(0, 0)
    assert run.survey(cell, budget) == dict(gate="limit")
    assert not budget.keys
    data["towns"][run.TOWNS[1]]["slots"] += 1
    with pytest.raises(ValueError, match="budget"):
        check.check_scope(data)


def test_book_alternatives_are_excluded():
    used = run.reserved()
    groups = run.book()["groups"]
    assert run.book_hashes(groups) <= used
    assert run.book_hashes([a for g in groups for a in g["alternatives"]]) <= used
    assert not run.book_hashes(report()["sites"]) & used


def test_private_fields_rejected():
    check.privacy(
        run.REPORT.read_text() + run.PACKET.read_text() + run.REPORT.with_suffix(".html").read_text()
    )
    with pytest.raises(ValueError):
        check.privacy("owner")


def test_registered_stamps_and_map_links():
    inputs = run.inputs
    data = inputs.cached_payload(inputs.NISEKO_SEARCH)
    assert report()["_inputs"] == inputs.stamp(inputs.dependencies(inputs.NISEKO_SEARCH))
    assert inputs.NISEKO_PACKET in report()["_inputs"]
    assert run.packet(data["sites"]) == run.PACKET.read_text()
    for site in data["sites"]:
        link = f"/{run.MAP_REVISION}/docs/snowrecon_niseko_g02_22.html#{site['id']}"
        assert run.PACKET.read_text().count(link) == len(site["map"]["parcels"])


def test_bounds_never_release_a_coverage_stop():
    data = report()
    stopped = [r for town in data["towns"].values() for r in town["trials"] if "gaps" in r]
    assert stopped and all(r["gate"] == "coverage" for r in stopped)
    assert {r["outline"] for r in stopped}.isdisjoint(s["fingerprint"] for s in data["sites"])
