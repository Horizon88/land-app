"""Idaho queue acceptance on the published evidence."""

import sys
from pathlib import Path
from collections import Counter
from unittest.mock import patch
import pytest

with patch.object(
    sys, "path", [str(Path(__file__).resolve().parents[1] / "scripts"), *sys.path]
):
    import snowrecon_id79 as b
    from check_snowrecon_story import safe

review = b.read(b.DOC / "review.json")
rows = review["rows"]
sample = rows[review["discretion_candidates"][0]]


@pytest.mark.parametrize(
    "change",
    [
        dict(native_1m=False),
        dict(fit=dict(sample["fit"], n=5)),
        dict(fit=dict(sample["fit"], r2=0.38)),
        dict(fit=dict(sample["fit"], r2=0.39999)),
        dict(same_owner=False),
        dict(same_owner=None),
        dict(connected=False),
        dict(boundary_holds=["test"]),
        dict(cat_clear=False),
        dict(return_line_clear=False),
        dict(land=b.gate.EXCLUDED),
        dict(land="operating land review"),
        dict(unresolved_step=""),
        dict(travel={}),
        dict(handoff=False),
        dict(comparison="fail"),
        dict(shortfall_m=5.000001),
    ],
)
def test_requirements(change):
    assert b.verdict(dict(sample, **change)) not in (
        "discretion_candidate",
        "raw_pass_candidate",
    )


def test_retention():
    assert b.verdict(dict(sample, same_owner=False)) == "multi_owner_assemblage"
    assert b.verdict(dict(sample, shortfall_m=5)) == "discretion_candidate"
    passing = dict(sample, comparison="pass", shortfall_m=-1, land="clear")
    options = {
        "a": passing,
        "a+b": dict(
            sample, cat_clear=False, criteria=dict(sample["criteria"], cat=False)
        ),
    }
    assert b.recovery("a", options)["best"] is None
    assert b.verdict(options["a"]) == "raw_pass_candidate"


def test_inventory():
    records = b.read(b.OUT / "records.json")
    assert Counter(map(len, records.values())) == {1: 376, 2: 23, 3: 26}
    assert sum(map(len, records.values())) == 500
    other = b.read(b.OUT / "outside.json")
    assert {v["path"][-2] for v in other} == {"3", "66", "47", "48"}
    log = b.read(b.OUT / "usac.json")
    assert (
        log["commit"] == b.PIN and sum(r["queued"] for r in log["rows"].values()) == 12
    )
    assert not set(log["rows"]) & rows.keys()
    assert len(rows) == 519 and not review["raw_pass_candidates"]
    assert Counter(review["discretion_candidates"] + review["rest"]) == Counter(
        rows.keys()
    )
    for k, v in records.items():
        assert all(x["shortfall_m"] == 150 - x["return_m"] for x in v)
        assert rows[k]["range_m"] == [
            fn(x["shortfall_m"] for x in v) for fn in (min, max)
        ]
        assert rows[k]["recovery"] == b.recovery(k, rows)
        assert rows[k]["native_1m"]


def test_replay():
    handoff = b.read(b.DOC / "handoff.json")
    lots = b.read(b.DOC / "lots.json")
    assert handoff.keys() == rows.keys()
    assert len(lots) == 38 and all(x["neighbours"] for x in lots.values())
    assert {x["kind"] for x in lots.values()} == {
        "company_or_llc",
        "timber_or_resource_company",
    }
    for k, v in rows.items():
        ids = k.split("+")
        assert len(ids) <= 5 and ids == handoff[k]["lots"]
        assert {lots[i]["block"] for i in ids} == {v["block"]} and v["block"]
        assert v["boundary_holds"] == [
            i for i in ids if not b.a.cal.prev.m.permitted(lots[i]["cuts"])
        ]
        assert len(v["fit"]["stations"]) == v["fit"]["n"]
        if v["native_1m"]:
            assert v["missing"] == 0 and v["exposure"]["source_cell_m"] == 1
            replay = v.copy()
            b.classify(replay, v, [lots[i]["cuts"] for i in ids])
            assert replay == v and v["raw"] == "fail"
            assert v["shortfall_m"] == 150 - v["return_m"] > 0
        if k in review["discretion_candidates"]:
            assert (
                all(b.criteria(v).values()) and v["outcome"] == "discretion_candidate"
            )
        else:
            assert v["boundary_holds"] and v["failed"] == ["boundary"]


def test_budget_privacy_claims():
    for path in [*b.DOC.glob("*.json"), *b.OUT.glob("*.json")]:
        safe(b.read(path))
    audit = b.read(b.OUT / "audit.json")
    assert audit["min_free_bytes"] >= 5 * 2**30 and 0 < audit["bytes_used"] <= 2**31
    for window in audit["windows"].values():
        assert not window["missing"]
        assert all(
            x["valid"] and x["different"] == 0 and x["resolution_m"] == 1
            for x in window["identity"]
        )
    claims = b.read(b.ROOT / "data/snowrecon_us_lidar_claims.json")
    assert max(Counter(i for k in claims for i in k.split("+")).values()) == 1
