"""Follow-up controls, including phase ordering and the shared download cap."""

import json, sys
from unittest.mock import patch

with patch.object(sys, "path", ["scripts", *sys.path]):
    import snowrecon_ak121 as m
    from check_snowrecon_story import safe


def load(key):
    return m.read(m.D / (key + ".json"))


def test_mt():
    ring = load("ring")
    assert sorted(len(v["neighbors"]) for v in ring.values()) == [7, 9, 10, 11]
    for v in ring.values():
        assert not v["added"] and not v["missing"]
        assert v["rule10"]["affiliation"] == "unresolved"
    assert len(load("operating")) == 2
    assert all(
        v["extent"] == "unknown" and not v["mail_hit"] and not v["name_hit"]
        for v in load("operating")
    )
    layouts = load("blocks")
    assert len(layouts) == 14
    assert {k for k, v in layouts.items() if v["status"] == "floor_sensitive"} == load(
        "replay"
    ).keys()
    for k, v in load("replay").items():
        prior = m.read(m.BASE / "finds.json")[k]
        for key in ("identity", "fit", "travel", "exposure", "route_lots"):
            assert v[key] == prior[key]
        assert v["exposure"]["area_m2"] == 10694 and not v["lead"]
        assert v["status"] == "floor_sensitive" and not v["discretion"]
        assert v["fit"]["floor_m"] is None and v["fit"]["n"] == 5
        assert layouts[k]["fit"] == v["fit"] and "stops" not in v
        assert v["sensitivity"]["stops"] == prior["sensitivity"]["stops"]
        assert v["sensitivity"]["fit"]["n"] == 6
        assert v["metrics"]["return_m"] == 150.232666015625


def test_catalog_coverage():
    data = load("catalog")
    assert len(data) == 2
    selected = []
    for area, bounds, fits in m.windows():
        block = data[area]
        assert block["bounds"] == bounds and block["fits"] == fits
        assert not block["tnm_dem"] and len(block["products"]) == 6
        assert all(not f["floor_m"] for f in fits)
        for t in block["products"]:
            assert t["control"].endswith("_" + t["tile"] + ".tif")
            assert t["url"].endswith("_" + t["tile"] + ".laz")
            assert t["control_grid_m"] <= 1 and t["ground_class"] == 2
            assert t["selected"] == bool(t["centers"])
            if t["selected"]:
                selected.append(t)
            assert t["gate"] == t["status"] == "unresolved"
            assert not t["solver_run"] and not t["processed"]
            assert all(
                t[k] is None
                for k in ["supported", "comparisons", "aligned", "max_error_m"]
            )
    assert len(selected) == 3
    (attempted,) = [t for t in selected if t["bytes_received"]]
    assert attempted["native_window"]["valid"] == 2601
    assert 0 < attempted["bytes_received"] < attempted["bytes_available"]
    assert "429" in attempted["reason"]
    kenai = load("kenai")
    assert kenai["03524006"]["supported"] == 5
    assert kenai["03524009"]["supported"] is None
    assert all(not t["gate"] and t["status"] == "unresolved" for t in kenai.values())


def test_meter_and_privacy():
    from datetime import datetime

    rows = list(map(json.loads, (m.D / "disk.jsonl").read_text().splitlines()))
    assert rows[-1]["stage"] == "end"
    split = next(i for i, r in enumerate(rows) if r.get("stage") == "MT complete")
    assert all(
        r["region"] == ("MT" if i < split else "AK")
        for i, r in enumerate(rows)
        if "kind" in r
    )
    assert sum(r.get("bytes", 0) for r in rows) < m.p.GiB
    assert all(r["free"] >= 6 * m.p.GiB for r in rows if "kind" in r)
    assert all(r["after"]["free"] >= 5 * m.p.GiB for r in rows if "stage" in r)
    calls = [r for r in rows if r.get("kind") == "Anchorage LAZ"]
    assert [v["status"] for v in calls] == [206, 206, 206, 429, 429]
    assert (
        datetime.fromisoformat(calls[-1]["utc"])
        - datetime.fromisoformat(calls[-2]["utc"])
    ).total_seconds() >= calls[-2]["retry_after"]
    for path in m.D.glob("*.json"):
        safe(m.read(path))
