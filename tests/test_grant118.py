from collections import Counter
import sys
from pathlib import Path
import pytest

sys.path.insert(0, "scripts")
import snowrecon_grant118 as g
from snowrecon_search_gate2 import floor_status
from check_snowrecon_story import safe


def load(name):
    return g.read(g.D / (name + ".json"))


def test_grant_only():
    east, roots, groups = g.inventory()
    assert len(set(sum(groups, []))) == 245
    excluded = load("excluded")
    assert Counter(r["status"] for r in excluded) == {
        "resort or club land": 7,
        "ownership_unverified": 1102,
        "no verified matching edge": 151,
        "public": 134,
    }
    assert all(r["excluded"] for r in excluded[-7:])
    invalid = {r.get("key") for r in excluded}
    rows = load("layouts")
    assert len(rows) == 403 and len({r["group"] for r in rows}) == 91
    for row in rows:
        keys = set(row["lots"])
        assert 1 <= len(keys) <= 3 and keys & roots.keys() and keys.isdisjoint(invalid)
        assert any(group[0] == row["group"] and keys <= set(group) for group in groups)
        if row["fit"]:
            f = row["fit"]
            assert floor_status(f) == f["status"]
            if f["n"] == 5:
                assert row["status"] == "floor_near_miss"
        if (row["proxy"] or {}).get("status") == "estimate":
            assert row["proxy"]["best_m"] == max(
                r["proxy"]["return_m"]
                for r in rows
                if (r["proxy"] or {}).get("status") == "estimate"
                and set(r["lots"]) <= keys
            )
    assert sum(r["status"] == "floor_near_miss" for r in rows) == 152
    assert (
        sum(
            r["proxy"] is not None and r["proxy"]["status"] == "missing_cache"
            for r in rows
        )
        == 226
    )
    assert not any(r["trigger"] for r in rows)
    assert len(load("land")) == 245
    assert all(
        {"built", "high_value", "fee", "trust", "sma"} <= v.keys() | v["layers"].keys()
        for v in load("land").values()
    )


def test_native():
    rows = load("layouts")
    tnm = load("tnm")
    measured = load("measured")
    assert len(measured) == 6 and len(tnm) == 10
    for i, r in enumerate(tnm):
        assert r["lots"] == rows[i]["lots"] and rows[i]["fit"]["status"] == "qualified"
        assert all(p["valid"] >= 0 for p in r["products"])
    for i, r in enumerate(measured):
        assert r["lots"] == tnm[i]["lots"]
        assert any(
            x["url"] == r["source"] and x["valid"] == r["valid"] == x["cells"] > 0
            for x in tnm[i]["products"]
        )
        assert (
            r["fit"] == rows[i]["fit"] and r["above_within"] == 0 and r["short_m"] > 10
        )
        assert r["start_margin_m"] == r["longest"]["start_m"] - r["fit"]["floor_m"] >= 0
        assert len(r["travel"]) == 7
        assert r["longest"]["drop_m"] >= max(
            x["longest"]["drop_m"] for x in measured if set(x["lots"]) <= set(r["lots"])
        )
    assert max(x["longest"]["drop_m"] for x in measured) == 52.7890625


def test_scratch(tmp_path):
    shared = tmp_path / "shared"
    shared.mkdir()
    (shared / g.MARK).touch()
    other = tmp_path / "other"
    other.mkdir()
    for path in (shared, other):
        with pytest.raises(ValueError):
            g.remove(path, [shared])
    (other / g.MARK).touch()
    (other / "nested").symlink_to(shared)
    with pytest.raises(ValueError):
        g.remove(other, [shared])
    assert shared.exists()


def test_meter_privacy():
    log = load("disk")
    assert sum(x["bytes"] for x in log["requests"]) <= 0.3 * 2**30
    for x in log["requests"]:
        assert (
            x["free"] >= (6 if x["kind"] == "TNM metadata" else 7) * 2**30 and x["utc"]
        )
        if x["kind"] == "TNM metadata":
            assert x["bytes"] <= 1000000
    assert all(e["after"]["free"] >= 5 * 2**30 for e in log["events"])
    for p in g.D.glob("*.json"):
        data = g.read(p)
        if p.stem in ("land", "recovered"):
            for row in data.values():
                # Round-trip the entire binary polygon, including trailing bytes.
                hex_shape = row.pop("shape")
                assert g.sh.to_wkb(g.sh.from_wkb(hex_shape), hex=True) == hex_shape
        safe(data)
    assert "lead" not in (g.D / "index.html").read_text().lower()
