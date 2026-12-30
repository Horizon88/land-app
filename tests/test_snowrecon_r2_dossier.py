from pathlib import Path
import json
import re
import sys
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


def test_schema_and_no_tier_writes():
    with pytest.raises(ValueError):
        shared.dossier(
            "MT", 1, parcels=[], snow={}, terrain={}, access={}, land={}, sources={}, verdict="pass"
        )
    with pytest.raises(ValueError):
        shared.dossier(
            "MT",
            1,
            parcels=["x"],
            snow={},
            terrain={},
            access={},
            land={},
            sources={"x": 1},
            verdict="no",
        )
    source = {"n": 3, "samples": [{"r": 1.5}]}
    out = shared.shadow_numbers(source)
    check_scope(out)
    assert source == {"n": 3, "samples": [{"r": 1.5}]}


def test_publication_scope_and_counts():
    src = read(ROOT / "docs/snowrecon_us/mtid-gaps/shadow.json")
    groups = sorted(src["summary"]["states"]["MT"]["shadow_sites"], key=lambda ids: (len(ids), ids))
    shard = read(OUT / "mt.json")
    assert shard["shadow_only"]
    assert [r["parcels"] for r in shard["rows"] if r["would_pass_if_R2"] == "yes"] == groups
    assert [len(r["parcels"]) for r in shard["rows"]] == [1] * 10 + [2, 2, 3]
    assert read(OUT / "summary.json")["states"] == shared.summarize(OUT)
    assert [len(g) for g in groups] == [1] * 9 + [2, 2, 3]
    assert len({r["snowrecon_id"] for r in shard["rows"]}) == 13
    summary = read(OUT / "summary.json")
    assert summary["states"]["MT"] == dict(yes=12, discretion=1, no=0)
    assert summary["diagnostic"] and summary["shadow_only"]
    assert summary["disk_bytes"]["after"] >= 5 * 2**30
    assert all(r["shadow_only"] and r["snowrecon_id"].startswith("R2-MT-") for r in shard["rows"])
    assert not re.search(
        r'"(?:tier|passed|owner[^"]*|mailing[^"]*|address|accountno|situs|registry)"\s*:',
        json.dumps(shard),
        re.I,
    )


@pytest.mark.parametrize("n", range(1, 14))
def test_montana_dossier(n):
    card = read(OUT / "mt.json")["rows"][n - 1]
    d = read(ROOT / card["dossier"])
    assert card["profile_data"] == d
    check_scope(d)
    assert (
        d["badge"] == shared.BADGE
        and d["diagnostic"]
        and d["would_pass_if_R2"] == card["would_pass_if_R2"]
    )
    assert d["sources"] and d["units"] and d["profile"] == "full"
    ids = card["parcels"]
    assert ids == [p["id"] for p in d["parcels"]]
    assert all(
        re.fullmatch("[0-9]{17}", p["id"]) and p["county"] and p["acres"] > 0 for p in d["parcels"]
    )
    assert sum(p["acres"] for p in d["parcels"]) * shared.us.ACRE == pytest.approx(card["m2"])
    src = read(ROOT / d["sources"]["source"])
    (row,) = [
        r
        for c in src["cells"]
        if c["state"] == "MT"
        for r in c.get("sites", [])
        if sorted(r["ids"]) == ids and r["shadow_tier"] in ("pass", "discretion")
    ]
    if row["shadow_tier"] == "discretion":
        assert ids == ["07383224101010000"] and d["would_pass_if_R2"] == "discretion"
        assert d["shortfall"] == dict(row["shortfall"], shadow_only=True)
        assert d["snow"]["snodas_floor_m"] is None and d["snow"]["r0_comparison"] == "fail"
    else:
        assert d["would_pass_if_R2"] == "yes"
    snow = d["snow"]
    assert snow["fits"]["R2"]["floor_m"] == row["evidence"]["R2"]["floor_m"] == card["floor_m"]
    assert bool(snow["r0_reasons"]) == (row["evidence"]["R0"]["floor_m"] is None)
    assert len(snow["stations"]) == row["evidence"]["R2"]["n"]
    assert all(
        s["complete_seasons"] == len(s["years"]) and s["coop"] == ("SNTL" not in s["id"])
        for s in snow["stations"]
    )
    t = d["terrain"]
    assert t["return_line"]["vertical_m"] == row["gates"]["intermediate"]["value"]
    assert t["return_line"]["length_m"] == 30 * (len(t["return_line"]["polyline"]) - 1)
    assert t["vertical_above_floor_m"] == row["vert_above_floor_m"]
    assert t["days_without_refill"] == row["gates"]["capacity"]["value"]
    assert t["at_least_3_days"] and t["at_least_5_days"] == (t["days_without_refill"] >= 5)
    assert d["access"]["road_m"] == row["gates"]["road"]["value"]
    assert d["bitterroot"] == any(p["county"] == "Ravalli" for p in d["parcels"])
    if d["bitterroot"]:
        assert (
            d["lidar"]["confirmed"] == 0
            and d["lidar"]["studied"] == 14
            and not d["lidar"]["parcel_match"]
        )
    assert card["geometry"]["type"] == "Polygon"
    assert card["neighbors"]["type"] == "GeometryCollection"
