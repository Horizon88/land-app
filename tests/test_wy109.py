from pathlib import Path
import sys
from unittest.mock import patch

sys.path.insert(0, "scripts")
import snowrecon_wy109 as lane
import snowrecon_field102 as common
from check_snowrecon_story import safe


def test_sensitivity():
    d, cards = lane.diagnostic()
    before = lane.read(lane.PREV / "register.json")
    assert d == lane.read(lane.D / "radius.json")
    assert d["stations"]["506:WY:SNTL"]["ghcn"] == "USS0010F19S"
    assert len(d["rows"]) == len({r["key"] for r in d["rows"]}) == 259
    assert sum(r["strict62_n"] == 6 for r in d["rows"]) == 257
    for orig, row in zip(before["rows"] + [before["prior_near_miss"]], d["rows"] + [d["prior"]]):
        assert row["key"] == orig["key"] and row["status"] == orig["status"] == "floor_near_miss"
        assert not row["candidate"] and row["r0_floor_m"] is orig["floor_m"] is None
        assert row["n"] == 6 and row["r0_n"] == 5
        assert row["radius_km"] >= row["sixth_km"] > 60
        assert (row["strict62_floor_m"] is None) == (row["sixth_km"] > 62)
        assert row["floor_m"] == 1847.9681680730362 and row["r2"] == 0.6209627270633606
        assert (row["vertical_m"] is not None) == orig["native"]
    for x in cards:
        assert x["comparison"]["vertical_m"] == x["relief_m"]
        assert (
            x["fit"]["floor_m"] is None and not x["candidate"] and x["status"] == "floor_near_miss"
        )
    assert cards == lane.read(lane.DOC / "summary.json")["cards"]


def test_audit():
    rows = lane.coverage()
    assert len(rows) == len({(r["state"], r["region"]) for r in rows}) == 50
    assert rows == lane.read(lane.DOC / "summary.json")["coverage"]
    assert set(r["state"] for r in rows) == set("MT WY ID WA OR UT NV AK CA".split())
    checks = lane.inspect_margins()
    assert lane.read(lane.D / "margins.json") == dict(checked=checks, gaps=[])
    assert not any(map(lane.eligible, checks))
    for item in checks:
        if item["lane"]:
            assert not lane.eligible(dict(item, methods=[], five_or_more=5, open_geometry=True))
    assert lane.eligible(dict(methods=[], five_or_more=5, open_geometry=True, lane=None))
    assert (
        sum(x["five_or_more"] for x in checks if x["evidence"] == "676" and x["five_or_more"])
        == 8875
    )
    assert sum(x["five_or_more"] for x in checks if x["evidence"] == "671 674 684") == 58
    assert sum(x["five_or_more"] for x in checks if x["evidence"] == "662 666") == 1103
    assert len(lane.read(Path("data/snowrecon_us_warners96/windows.json"))) == 202
    assert len(lane.read(lane.ROOT / "site91/regional.json")["windows"]) == 1703
    for p in [*lane.D.glob("*.json"), lane.DOC / "summary.json"]:
        safe(lane.read(p))
        assert not any(
            token in p.read_text().lower()
            for token in ("mailaddres", "ownername", "mailcity", "grantee", "@", "wkb_hex")
        )


def test_pinned_overlap():
    box = common.sh.box
    p = box(0, 0, 20, 100)
    for width in [0.1, 4.9, 5, 5.1]:
        part = box(20 - width, 0, 20, 100)
        result, _ = common.permitted_footprint(p, {"pad": part, "sma": box(0, 0, 0.1, 100)})
        assert result.equals(p if width <= 5 else p.difference(part))
    # Isolate the two measured axes at the policy boundary. A real inscribed
    # 12 m disk cannot have a parcel edge depth of only 4.9 m.
    with patch.object(common.edge.ob, "overlap", return_value={"max_depth_m": 4.9}):
        cut, _ = common.permitted_footprint(
            p, {"pad": box(8, 0, 20, 100), "sma": box(0, 0, 4.9, 100)}
        )
        assert cut.equals(box(0, 0, 8, 100))


def test_missing_inputs_stay_open():
    rows = {r["region"]: r for r in lane.coverage()}
    for region, field in [("Gem", "corners"), ("Southcentral / Kenai", "private"), ("Southcentral / Kenai", "dossiers")]:
        assert rows[region][field].startswith("partial (unresolved,")
