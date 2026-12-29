"""Central Cascades acceptance tests. Prior PR windows are pinned in the fixture."""

import ast
import json
import sys
from decimal import Decimal
from pathlib import Path
from unittest.mock import patch

import pytest

SCRIPTS = Path(__file__).resolve().parents[1] / "scripts"
with patch.object(sys, "path", [str(SCRIPTS), *sys.path]):
    import snowrecon_central_cascades as cc
    import snowrecon_mountain_checks as checks
    from check_snowrecon_privacy import coordinates


def table(script, name):
    for n in ast.parse((SCRIPTS / ("snowrecon_" + script + ".py")).read_bytes()).body:
        if isinstance(n, ast.Assign) and getattr(n.targets[0], "id", None) == name:
            return ast.literal_eval(n.value)
    raise AssertionError(name)


def test_no_overlap():
    prior = json.loads(
        Path(__file__).with_name("central_cascades_windows.json").read_bytes()
    )
    assert {k.split("@")[0] for k in prior} == {
        "162",
        "164",
        "167",
        "172",
        "173",
        "183",
        "184",
        "185",
        "186",
        "bear",
    }
    prior["170"] = cc.w.WINDOWS
    prior["163"] = {n: r[-1] for n, r in table("wave2", "ZONES").items()}
    prior["165"] = {
        n: (x - 0.1, y - 0.08, x + 0.1, y + 0.08)
        for n, (y, x) in table("swmt", "WINDOWS").items()
    }
    prior["western"] = cc.west.ZONES
    prior["Bitterroot"] = {"Ravalli": tuple(map(float, cc.br.BOX.split(",")))}
    for name, bounds in cc.WINDOWS.items():
        p = cc.box(*bounds)
        for ref, windows in prior.items():
            for old, b in windows.items():
                assert p.intersection(cc.box(*b)).area == 0, (name, ref, old)


def test_distinct_sites_transitive():
    rows = [
        {"county": "Lane", "parcel": p, "passed": True}
        for p in ["a + b", "c + d", "d + b", "e"]
    ]
    rows.extend(
        [
            {"county": "Lane", "parcel": "a + e", "passed": False},
            {"county": "Linn", "parcel": "a", "passed": True},
        ]
    )
    assert cc.distinct_pass_sites(rows) == 3


@pytest.mark.parametrize(
    ("changes", "tier"),
    [
        ({}, "pass"),
        ({"return_15_25_m": 145}, "discretion"),
        ({"return_15_25_m": 144.9999}, "fail"),
        ({"vert_above_snowline_m": 147}, "fail"),
        ({"drop": 149.999}, "discretion"),
        ({"return_15_25_m": 147, "capacity_days": None}, "fail"),
        (
            {
                "return_15_25_m": 147,
                "vert_above_snowline_m": None,
                "ski_ac_above_floor": None,
                "capacity_days": None,
            },
            "unverified",
        ),
        ({"vert_above_snowline_m": 145.2867459309398, "steep_sustained": True}, "fail"),
        ({"return_15_25_m": 147, "drop": 149}, "fail"),
        ({"capacity_days": 2.25}, "near"),
    ],
)
def test_discretion(changes, tier):
    row = {
        "road_m": 1000,
        "drop": 200,
        "return_15_25_m": 150,
        "capacity_days": 3,
        "cat": {"feasible": True},
        "vert_above_snowline_m": 150,
        "ski_ac_above_floor": 5,
        "steep_sustained": False,
        "se_m": 100,
        **changes,
    }
    cc.decide(row)
    assert row["tier"] == tier and row["passed"] == (tier == "pass")
    if tier in {"discretion", "unverified"}:
        assert row["shortfall_m"] == str(
            Decimal(150) - Decimal(str(next(iter(changes.values()))))
        )
    else:
        assert row["shortfall_m"] is None


def test_bundle(tmp_path):
    data = json.loads((cc.OUT / "index.json").read_bytes())
    assert data["rows"] == [] and data["passes"] == data["distinct_pass_sites"] == 0
    assert set(data["screened"]) == set(cc.WINDOWS)
    totals = cc.Counter()
    for region in data["screened"].values():
        s = region["Central Cascades"]
        assert s["screened"] == sum(
            s[k] for k in ("private", "public", "tribal", "invalid_id")
        )
        assert s["above_floor"] + s["pairs"] == sum(s["tiers"].values())
        totals.update({k: v for k, v in s.items() if k != "tiers"})
    assert [
        totals[k]
        for k in (
            "records",
            "screened",
            "private",
            "tribal",
            "above_floor",
            "pairs",
            "steep_rejects",
        )
    ] == [15099, 2598, 1285, 51, 2, 0, 2]
    out = tmp_path / "snowrecon_us" / cc.OUT.name
    out.mkdir(parents=True)
    (out / "README.md").touch()
    file = out / "index.json"
    file.write_text(json.dumps(data))
    checks.check_privacy(tmp_path, coordinates)
    checks.check_polygons(tmp_path, None)
    data["screened"]["Linn"]["Central Cascades"]["unexpected"] = 1
    file.write_text(json.dumps(data))
    with pytest.raises(ValueError):
        checks.check_privacy(tmp_path, coordinates)


def test_field_allowlist():
    assert {c: s[1] for c, s in cc.SOURCES.items()} == {
        "Klamath": "MAPTAXLOT_",
        "Linn": "PIN",
        "Marion": "TAXLOT",
        "Lane": "maptaxlot",
        "Deschutes": "TAXLOT",
        "Jefferson": "MapTaxlot",
    }


@pytest.mark.parametrize(
    ("field", "key"), [("drop", "vertical"), ("return_15_25_m", "intermediate")]
)
@pytest.mark.parametrize(
    ("value", "short"), [(145, "5"), (149.987654321, "0.012345679"), (144.99, None)]
)
def test_unknown_snow_margin(field, key, value, short):
    row = {
        "drop": 200,
        "return_15_25_m": 150,
        "road_m": 0,
        "steep_sustained": False,
        "cat": {"feasible": True},
        "vert_above_snowline_m": None,
        "ski_ac_above_floor": None,
        "capacity_days": None,
        "se_m": None,
        field: value,
    }
    cc.decide(row)
    assert row["shortfall_m"] == short and not row["passed"]
    assert row["tier"] == ("unverified" if short else "fail")
    assert row["binding_gate"] == key
