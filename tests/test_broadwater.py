import json, sys
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
import pytest

root = Path(__file__).resolve().parents[1]
with patch.object(sys, "path", [str(root / "scripts"), *sys.path]):
    import snowrecon_broadwater as bw
    import snowrecon_owner_blocks as ob

data = bw.t.read(bw.OUT / "audit.json")
rows = data["layouts"]
cards = bw.t.read(bw.OUT / "cards.json")


def test_scope_and_meter():
    assert set(cards) == set(bw.IDS)
    assert data["meter_bytes"] <= 2**31 and min(data["start_free"], data["end_free"]) >= 5 * 2**30
    assert data["dem"]["source_m"] == 1 and all(x["cog"] for x in data["dem"]["windows"])
    assert len(rows) == 13 and len({r["id"] for r in rows}) == 13
    originals = bw.t.read(root / "docs/snowrecon_us/swan-bigbelt/index.json")["rows"]
    assert {
        r["snowrecon_id"]: r["tier"] for r in originals if r["snowrecon_id"] in cards
    } == dict.fromkeys(cards, "pass")
    for site in cards:
        (best,) = [x for x in rows if x["site"] == site and x["best"]]
        assert all(
            abs(x["reference"]["return_m"] - best["reference"]["return_m"]) <= 5
            for x in rows
            if x["site"] == site
        )
        assert str(best["measurement"]["return_m"]) in str(cards[site])
        assert "published tier unchanged" in str(cards[site])


def test_claims():
    occupied = set()
    for key in bw.t.read(root / "data/snowrecon_us_lidar_claims.json"):
        lots = key.split("+")
        assert occupied.isdisjoint(lots)
        occupied.update(lots)


def test_routes_and_dd():
    for row in rows:
        m = row["measurement"]
        assert m["cat_clear"] and m["return_clear"] and m["lidar_class"] == "confirmed"
        assert all(x["pass"] for x in m["gates"].values())
        for route in [m["cat"], m["tracked"], m["return_line"], m["road_link"]["route"]]:
            assert len(route["polyline"]) > 1
        assert all(15 <= abs(x) <= 25 for x in m["return_line"]["grade_deg"])
        assert bool(m["excluded_m2"]) == any(max(v.values()) for v in row["boundary"].values())
        d = bw.t.read(bw.t.DD / (row["id"] + ".json"))
        assert 1 <= len(d["parcels"]) <= 3 and d["parcels"] == row["lots"]
        assert set(d["title"]) == set(d["parcels"])
        assert d["owner_type"]["owners_count"] == 1 and d["owner_type"]["result"] == "ranch_entity"
        assert d["easements"]["easement_pct"] == 0 and len(d["easements"]["layers"]) == 3
        assert d["sale_status"] == d["access"]["legal_access"] == d["access"]["winter_road"] == "unknown"
        assert len(d["getting_there_km"]) == 7
        for term in ["ownername", "holder_name", "grantee", "mailing", "claimant", "lessee"]:
            assert term not in json.dumps(d).lower()


@pytest.mark.parametrize("drop,tier", [(145, "discretion"), (144.999999, "fail"), (150, "pass")])
def test_exact_rule(drop, tier):
    r = ob.us.evaluate(
        dict(
            vert_above_floor_m=200,
            ski_ac_above_floor=20,
            road_m=10,
            steep_sustained=False,
            return_15_25_m=drop,
            transport=True,
            models={ob.us.CFG["active"]: {"days_without_refill": 5}},
        )
    )
    r["status"] = ob.audit.classify(r)
    b = SimpleNamespace(ob=ob)
    m = bw.classify(b, r, True, True)
    assert m["proposed_tier"] == tier
    if tier == "discretion":
        assert "145 m, 5.0 m under 150 m" in bw.note(m)
    r["gates"]["steep"]["pass"] = False
    if tier == "pass":
        assert bw.classify(b, r, True, True)["proposed_tier"] == "steep terrain review"
        for flags in [(True, False), (False, True)]:
            assert bw.classify(b, r, *flags)["proposed_tier"] == "fail"
