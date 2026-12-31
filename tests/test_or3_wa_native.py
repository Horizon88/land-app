"""Offline checks for the Oregon calibration and Washington native follow-up."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import snowrecon_or3_wa_native as a

src = a.read(a.OUT / "sources.json")
data = a.read(a.OUT / "results.json")
prior = a.read(a.o.OUT / "results.json")["oregon"]
cards = a.read(a.PUBLIC / "lidar-ept.json")


def test_two_control_gate():
    baker, lake = src["controls"]
    assert baker == a.read(a.o.OUT / "sources.json")["controls"][0]
    assert lake["id"] in src["candidates"]
    assert a.e.compare(lake["native"], lake["dogami"])["accepted"]
    assert lake["delta"] == {"vert_above_floor_m": -0.0120849609375, "return_m": 0.014404296875}
    assert not a.e.accepted([lake]) and not a.e.accepted([lake, lake])
    assert a.e.accepted([baker, lake])
    assert not a.e.accepted([baker, dict(lake, accepted=False)])
    assert set(src["candidates"]) == {r["snowrecon_id"] for r in a.candidates()} | {a.o.OB}


def test_identity_meter_guard():
    assert len(src["tiles"]) == 6
    for t in src["tiles"]:
        assert t["native"] == t["local"]
        chunks = sorted(
            (r["first"], r["last"])
            for r in src["attempts"]
            if r["url"] == t["url"] and r.get("http") == 206 and r["last"] != 4095
        )
        assert chunks[0][0] == 0 and chunks[-1][1] + 1 == t["bytes"]
        assert all(a[1] + 1 == b[0] for a, b in zip(chunks, chunks[1:]))
    assert (
        sum(r["bytes"] for r in src["attempts"]) + sum(r["size"] for r in src["requests"].values())
        == src["bytes"]
        <= 2**31
    )
    assert min(src["free_bytes"].values()) >= 5 * 2**30


def test_layouts_and_benchmark():
    rows = data["layouts"]
    assert set(rows) == set(prior["layouts"]) and len(rows) == 20
    assert data["excluded"] == prior["excluded"]
    assert data["best_clear"] == a.o.LOTS[2]
    r = rows[a.o.LOTS[3]]
    assert r["assessment"] == "fail" and r["gates"]["capacity"]["margin"] == -0.0686039786242305
    assert r["required_cells"] == 146895 and r["both_clear"]
    assert rows["+".join(a.o.LOTS[2:4])]["assessment"] == "pass"
    assert (
        a.o.best(
            {
                "base": dict(assessment="pass", both_clear=True),
                "base+steep": dict(assessment="steep terrain review", both_clear=True),
            }
        )
        == "base"
    )
    for key, v in rows.items():
        assert v["required_cells"] == prior["layouts"][key]["required"]
        assert v["floor_m"] == prior["floor_m"] and v["status"] == "measured"
        assert v["vertical_m"] == v["gates"]["floor"]["value"]
        assert v["return_m"] == v["gates"]["intermediate"]["value"]
        assert v["both_clear"] == all(
            q and q["inside"] and not q["sustained_hits"] for q in [v["cat"], v["descent"]]
        )
        assert (v["assessment"] == "pass") == (
            all(g["pass"] for g in v["gates"].values()) and v["both_clear"]
        )
        assert v["steep_pct"] >= 0 and "upslope_steep_within_100m" in v
    sweet = a.read(a.PUBLIC / "sweetgrass/close.json")["layouts"]["base-north-west"]
    assert set(sweet["lots"]) == {"40111708101010000", "40111705101010000", "40111707101010000"}


def test_wa():
    assert set(data["washington"]) == set(a.WA[:3])
    assert all(data["ledger"][k]["status"] == "confirmed_with_steep_review" for k in a.WA[3:])
    for k, r in data["washington"].items():
        assert r["status"] == "pending" and r["bytes"] > 0 and r["host"] == "prd-tnm.s3.amazonaws.com"
        assert r["missing"] > 0 and str(r["missing"]) in r["reason"] and "assessment" not in r
        assert set(r["adjacent"]) == set(r["lots"])
    assert sorted(x["missing"] for x in data["washington"][a.WA[1]]["prior_subsets"]) == [
        287575,
        338782,
        554326,
        569215,
    ]
    assert src["requests"]["dnr"]["http"] == 403


def test_privacy_tiers_and_links():
    from check_snowrecon_story import safe

    safe(src)
    safe(data)
    ids = set(prior["cards"]) | set(a.WA[:2]) | {a.PNW}
    safe({k: cards[k] for k in ids})
    assert not any("or3_wa" in x["source"] for x in a.read(a.n.CLAIMS).values())
    assert all(r["tier"] == "pass" for r in a.candidates() if r["snowrecon_id"] in ids)
    assert (
        next(r for r in a.read(a.PUBLIC / "pnw-sweep/index.json")["rows"] if r["snowrecon_id"] == a.PNW)[
            "tier"
        ]
        == "fail"
    )
    assert ids - {a.WA[0]} <= set(a.read(a.ROOT / "docs/snowrecon_access.json")["plots"])
