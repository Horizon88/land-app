"""Offline checks of the Deschutes coverage decision and the two residuals."""

from pathlib import Path
import sys
from collections import Counter

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import snowrecon_or3_lidar as o

sources = o.read(o.OUT / "sources.json")
results = o.read(o.OUT / "results.json")
block = results["oregon"]


def test_native_and_meter():
    assert len(sources["tiles"]) == 2
    for tile in sources["tiles"]:
        assert tile["native"] == tile["local"]
        chunks = sorted(
            (r["first"], r["last"])
            for r in sources["attempts"]
            if r["url"] == tile["url"] and r["http"] == 206 and r["last"] != 4095
        )
        assert chunks[0][0] == 0 and chunks[-1][1] + 1 == tile["bytes"]
        assert all(a[1] + 1 == b[0] for a, b in zip(chunks, chunks[1:]))
    assert (
        sum(r["bytes"] for r in sources["attempts"])
        + sum(r["size"] for r in sources["requests"].values())
        == sources["bytes"]
        <= 2**31
    )
    assert min(sources["disk_free_bytes"].values()) >= 5 * 2**30


def test_dogami_not_authorized_by_single_match():
    (pair,) = sources["controls"]
    replay = o.e.compare(pair["cog"], pair["dogami"])
    assert replay["accepted"] and replay["delta"] == pair["delta"]
    assert not o.e.accepted([pair, pair]) and not sources["dogami_accepted"]
    assert all(sources["requests"][k]["http"] == 200 for k in ("viewer", "Bakerdem", "Deschutesdem"))


def test_layouts():
    rows = block["layouts"]
    assert Counter(k.count("+") + 1 for k in rows) == {1: 5, 2: 4, 3: 6, 4: 4, 5: 1}
    assert len(block["excluded"]) == 11 and all(o.LOTS[2] not in k for k in block["excluded"])
    assert rows[block["cards"][o.OR]]["missing"] == 146895
    assert all(
        v["status"] == "no_1m_source"
        and v["required"] >= v["missing"] > 0
        and v["reason"]
        and "assessment" not in v
        for v in rows.values()
    )
    assert all(
        v is None or (v["status"] == "strip" and v["max_depth_m"] <= 5)
        for v in block["overlaps"].values()
    )
    assert block["best_clear"] is None


def test_steep_extension_and_benchmark():
    rows = o.read(o.PUBLIC / "sweetgrass/close.json")["layouts"]
    assert set(rows["base-north-west"]["lots"]) == {
        "40111708101010000",
        "40111705101010000",
        "40111707101010000",
    }
    assert (
        o.best(
            {
                "base+north": dict(assessment="steep_review", both_clear=True),
                "base": dict(assessment="pass", both_clear=True),
            }
        )
        == "base"
    )


def test_final_reasons():
    nv = results["nevada"]
    assert len(nv["layouts"]) == 16 and len(nv["stations"]) == 4 and len(nv["excluded"]) == 2
    assert set(nv["blocked_km"]) == {"1310:NV:SNTL"}
    assert all(
        v["distance_km"] <= 60 and v["ghcn_id"].startswith("USS")
        for v in nv["stations"] + nv["excluded"]
    )
    assert nv["reason"].startswith("no_R0_floor")
    mt = results["jefferson"]
    assert "14/335990" in mt["reason"] and not mt["dem"] and len(mt["tiles"]) == 3


def test_parent_tiers_and_claims():
    assert not any("or3_lidar" in v["source"] for v in o.read(o.n.CLAIMS).values())
    ids = set(block["cards"])
    assert ids <= set(o.read(o.PUBLIC / "lidar-ept.json"))
    assert ids <= set(o.read(o.ROOT / "docs/snowrecon_access.json")["plots"])
    wec = o.read(o.PUBLIC / "warners-east-cascades/index.json")["rows"]
    assert {
        r["snowrecon_id"]
        for r in wec
        if r["tier"] == "pass" and r["passed"] and r["snowrecon_id"] in ids
    } == ids - {o.OB}


def test_scoped_privacy():
    from check_snowrecon_story import safe
    safe(results)
    safe(sources)
    cards = o.read(o.PUBLIC / "lidar-ept.json")
    safe({k: cards[k] for k in [*block["cards"], o.MT, o.f.C]})
