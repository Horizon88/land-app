"""Compare the installed R2 scenario shards with the original diagnostics."""

import ast
import json
import re
import sys
from pathlib import Path
from unittest.mock import patch

import pytest

ROOT = Path(__file__).resolve().parents[1]
with patch.object(sys, "path", [str(ROOT / "scripts"), *sys.path]):
    import snowrecon_r2_west as w
    import snowrecon_r2_dossier_west_vendor as vendor


def test_parity():
    # Exact shared module from the MT deck at 27b4eb8c, even in a shallow checkout.
    assert w.us.file_digest(Path(vendor.__file__)) == "c73a5ba0dbbbdcff4e8a2b47ca5a846ffc5d1d846ecf462418982b8b0a0daa8c"
    canonical = ROOT / "scripts/snowrecon_r2_dossier.py"
    if canonical.exists():
        assert ast.dump(ast.parse(canonical.read_text())) == ast.dump(
            ast.parse(Path(vendor.__file__).read_text())
        )
    assert w.shared.BADGE == vendor.BADGE == "R2 shadow — not adopted — not a pass"
    assert vendor.summarize(w.OUT) == w.shared.summarize(w.OUT)


def check_labels(value):
    if isinstance(value, dict):
        assert value["shadow_only"] is True
        assert not {"tier", "passed"}.intersection(value)
        for v in value.values():
            check_labels(v)
    if isinstance(value, list):
        for v in value:
            check_labels(v)


def test_diagnostic_only():
    summaries = w.shared.summarize(w.OUT)
    assert summaries["WA"] == dict(yes=11, discretion=1, no=0)
    assert summaries["OR"] == dict(yes=1, discretion=0, no=0)
    for state, total in [("WA", 12), ("OR", 1), ("NV", 1)]:
        data = w.load(w.OUT / (state.lower() + ".json"))
        assert data["shadow_only"]
        assert not re.search(
            r'"(?:owner[^"]*|mailing[^"]*|situs|address|accountno|registry|passed|tier)"\s*:',
            json.dumps(data),
            re.I,
        )
        rows = data["rows"]
        assert len(rows) == len({r["snowrecon_id"] for r in rows}) == total
        counts = [len(r["parcels"]) for r in rows]
        assert counts == sorted(counts) and max(counts) <= 2
        for n, r in enumerate(rows, 1):
            assert r["state"] == state and r["shadow_only"] and w.sh.geometry.shape(r["geometry"]).is_valid
            d = w.load(ROOT / r["dossier"])
            assert d == r["profile_data"] and d["id"] == f"{state}-{n}"
            check_labels(d)
            assert d["badge"] == w.shared.BADGE and d["profile"] == "full"
            assert [p["id"] for p in d["parcels"]] == r["parcels"]
            assert sum(p["acres"] for p in d["parcels"]) * w.us.ACRE == pytest.approx(r["m2"], abs=1)
            t = d["terrain"]
            line = t["return_line"]
            assert line["length_m"] == 30 * (len(line["polyline"]) - 1)
            assert line["vertical_m"] == r["return_m"]
            assert t["at_least_3_days"] and t["at_least_5_days"] == (t["days_without_refill"] >= 5)
            assert (
                t["days_without_refill"]
                == w.us.capacity(t["ski_ac"], r["vertical_m"], "private_tracked")["days_without_refill"]
            )
            assert d["snow"]["r0_status"] == "unverified" and d["snow"]["r0_reasons"]
            assert r["floor_m"] == d["snow"]["fits"]["R2"]["floor_m"]
            assert all(
                s["complete_seasons"] == len(s["years"]) and s["coop"] == ("SNTL" not in s["id"])
                for s in d["snow"]["stations"]
            )
            assert d["access"]["road_m"] == r["road_m"] and d["access"]["road_classes"]
            assert d["sources"] and d["units"]


def test_washington_both_floors_and_oregon():
    source = w.load(w.gaps.OUT / "shadow.json")
    published = source["sites"] + source["cards"]
    for state in ("WA", "OR"):
        result = w.load(w.OUT / (state.lower() + ".json"))["rows"]
        for card in result:
            (row,) = [
                r
                for r in published
                if r["state"] == state
                and w.ids(r) == card["parcels"]
                and card["area"].startswith(r["county"] + ",")
            ]
            d = card["profile_data"]
            s = d["snow"]
            for rung in row["rungs"]:
                for field in ("floor_m", "se_m", "n", "r2"):
                    assert s["fits"][rung["rung"]][field] == rung["fit"][field]
            assert s["r1_result"] == row["rungs"][0]["shadow_tier"]
            assert card["return_m"] == row["return_15_25_m"]
            assert card["vertical_m"] == row["rungs"][1]["vert_above_floor_m"]
            if d["would_pass_if_R2"] == "discretion":
                assert d["binding_gate"] == "intermediate" and card["parcels"] == ["P51096"]
                assert 0 < -d["terrain"]["shortfall"]["margin"] <= w.us.CFG["discretion_margin_m"]
        if state == "WA":
            assert sum(c["profile_data"]["snow"]["r1_result"] == "pass" for c in result) == 4


def test_nevada_refit_handoff():
    (card,) = w.load(w.OUT / "nv.json")["rows"]
    assert card["parcels"] == ["8090013"]
    assert card["floor_m"] == 2467.2540833820044
    assert card["vertical_m"] == 169.1389830242456
    assert not w.superseded(None, 300)
    update = dict(
        rule="R0",
        D_star=w.us.D_STAR,
        radius_km=w.us.CFG["radius_km"],
        accepted=True,
        nevada=dict(cells=[dict(cell=300, after=dict(floor_m=None))]),
    )
    assert not w.superseded(update, 300)
    update["nevada"]["cells"][0]["after"]["floor_m"] = card["floor_m"]
    assert w.superseded(update, 300)
    assert not w.superseded(dict(update, accepted=False), 300)
    if w.REFIT.exists():
        assert card["superseded_by_r0"] == w.superseded(w.load(w.REFIT), 300)
