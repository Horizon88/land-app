import json
import re
import sys
from pathlib import Path
from unittest.mock import patch

import pytest

ROOT = Path(__file__).resolve().parents[1]
with patch.object(sys, "path", [str(ROOT / "scripts"), *sys.path]):
    import snowrecon_r2_dossier as shared

OUT = ROOT / "docs/snowrecon_us/r2-shadow"


def read(path):
    return json.loads(path.read_bytes())


def check_scope(value):
    if isinstance(value, dict):
        assert value["shadow_only"] is True
        assert {"passed", "tier"}.isdisjoint(value)
        for v in value.values():
            check_scope(v)
    if isinstance(value, list):
        for v in value:
            check_scope(v)


def test_idaho_leads():
    src = read(ROOT / "docs/snowrecon_us/mtid-gaps/shadow.json")
    groups = src["summary"]["states"]["ID"]["shadow_sites"]
    choices = [
        r
        for c in src["cells"]
        if c["state"] == "ID"
        for r in c.get("sites", [])
        if r["shadow_tier"] == "pass"
    ]
    cards = read(OUT / "id.json")["rows"]
    assert len(cards) == len(groups) == 13
    assert [len(r["parcels"]) for r in cards] == [1] * 10 + [2, 2, 3]
    for group in groups:
        (card,) = [r for r in cards if set(r["parcels"]) <= set(group)]
        options = [r for r in choices if set(r["ids"]) <= set(group)]
        best = min(
            options,
            key=lambda r: (
                len(r["ids"]),
                -r["gates"]["intermediate"]["value"],
                sorted(r["ids"]),
            ),
        )
        assert card["parcels"] == sorted(best["ids"])
        assert card["shadow_only"] and card["snowrecon_id"].startswith("R2-ID-")
    assert sum(r["r0_comparison"] == "pass" for r in cards) == 1
    assert sum(r["days_without_refill"] >= 5 for r in cards) == 1
    assert read(OUT / "id-summary.json")["states"]["ID"]["yes"] == 12
    assert shared.summarize(OUT)["ID"]["yes"] == 12
    (overlap,) = [r for r in cards if r.get("superseded_by_r0")]
    assert overlap == cards[11]
    (live,) = [p for p in read(OUT.parent / "panhandle/index.json")["rows"]
               if p["snowrecon_id"] == overlap["superseded_by_r0"]]
    assert live["tier"] == "pass"
    assert set(overlap["parcels"]) < set(live["parcel"].split(" + "))
    assert not re.search(
        r'"(?:tier|passed|owner[^"]*|mailing[^"]*|address|accountno|situs|registry)"\s*:',
        json.dumps(cards),
        re.IGNORECASE,
    )


@pytest.mark.parametrize("n", range(1, 14))
def test_idaho_dossier(n):
    card = read(OUT / "id.json")["rows"][n - 1]
    d = read(ROOT / f"data/snowrecon_us_r2_dossiers/ID-{n}.json")
    assert card["profile_data"] == d
    check_scope(d)
    assert (
        d["badge"] == shared.BADGE
        and d["diagnostic"]
        and d["would_pass_if_R2"] == "yes"
    )
    assert d["sources"] and d["units"] and d["profile"] == "full"
    ids = card["parcels"]
    assert ids == [p["id"] for p in d["parcels"]]
    assert all(
        re.fullmatch("[A-Z0-9]{12,15}", p["id"]) and p["county"] and p["acres"] > 0
        for p in d["parcels"]
    )
    assert sum(p["acres"] for p in d["parcels"]) * shared.us.ACRE == pytest.approx(
        card["m2"]
    )
    src = read(ROOT / d["sources"]["source"])
    (row,) = [
        r
        for c in src["cells"]
        if c["state"] == "ID"
        for r in c.get("sites", [])
        if sorted(r["ids"]) == ids and r["shadow_tier"] == "pass"
    ]
    snow = d["snow"]
    assert (
        snow["fits"]["R2"]["floor_m"]
        == row["evidence"]["R2"]["floor_m"]
        == card["floor_m"]
    )
    assert bool(snow["r0_reasons"]) == (row["evidence"]["R0"]["floor_m"] is None)
    assert len(snow["stations"]) == row["evidence"]["R2"]["n"]
    assert all(
        s["complete_seasons"] == len(s["years"])
        and s["coop"] == ("SNTL" not in s["id"])
        for s in snow["stations"]
    )
    t = d["terrain"]
    assert t["return_line"]["vertical_m"] == row["gates"]["intermediate"]["value"]
    assert t["return_line"]["length_m"] == 30 * (len(t["return_line"]["polyline"]) - 1)
    assert t["vertical_above_floor_m"] == row["vert_above_floor_m"]
    assert t["days_without_refill"] == row["gates"]["capacity"]["value"]
    assert t["at_least_3_days"] and t["at_least_5_days"] == (
        t["days_without_refill"] >= 5
    )
    assert d["access"]["road_m"] == row["gates"]["road"]["value"]
    assert d["access"]["nearest_published_plowed_m"] is None
    assert d["access"]["winter_access"] == "unknown"
    assert card["geometry"]["type"] == "Polygon"
    assert card["neighbors"]["type"] == "GeometryCollection"
    assert card["lat"] == row["lat"] and card["lon"] == row["lon"]
    assert snow["snodas_floor_m"] is not None
    assert all(gate["pass"] for gate in row["gates"].values())


def test_alaska_no_validation_at_screen_time():
    baseline = read(ROOT / "data/snowrecon_us_ak_snowfit_2.json")["after"]
    assert set(baseline) == {"Southcentral", "Chugach", "Interior", "Southeast"}
    assert all(r["verdict"] == "not_validated" for r in baseline.values())
    assert "AK unchanged: not_validated" in (OUT / "id.md").read_text()
