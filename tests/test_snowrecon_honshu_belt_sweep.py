"""Snowbelt controls and offline census. Gate edges also exercised by test_snowrecon_honshu_sweep."""

from pathlib import Path
import sys
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import snowrecon_honshu_belt_sweep as belt


def test_inventory():
    data = belt.s.inputs.cached_payload(belt.OUT)
    sources = belt.read(belt.SOURCES)
    belt.check(data, sources)
    assert {t["code"]: t["name"] for t in data["towns"] if t["code"] in {"20206", "20425"}} == {
        "20206": "諏訪市",
        "20425": "木祖村",
    }
    assert sum(t["funnel"]["qualified"] for t in data["towns"]) == 3407
    assert sum(len(t["cells"]) for t in data["towns"]) == 12017
    band = "unresolved_near_miss"
    roots = [r for t in data["towns"] for r in t["roots"] if r[2] == band]
    groups = [v for t in data["towns"] for _, _, v in t["assemblies"] if v["first_stop"] == band]
    assert len(roots) == 204 and max(r[1] for r in roots) == pytest.approx(144.95)
    assert len(groups) == 1350 and max(v["span_m"] for v in groups) == pytest.approx(144.98)
    assert all(140 <= r[1] < 145 for r in roots)
    assert all(140 <= v["span_m"] < 145 and "tier" not in v for v in groups)
    assert belt.packet(data["rows"]) == Path(belt.PACKET).read_text()
    r = next(a for t in data["towns"] for a in t["assemblies"])
    r[2]["owner"] = "injected"
    with pytest.raises(ValueError):
        belt.check(data, sources)


def test_no_coarse_promotion():
    assert belt.diagnostic(147.04) == "fail"
    assert belt.diagnostic(147.05) == "marginal"
    assert belt.diagnostic(171) == "pass"
    assert belt.s.rules.vertical(145, 150, 140)[0] == "discretion"
    assert belt.s.rules.vertical(145, 149, 140)[0] == "fail"
    assert belt.s.rules.steep(100, True, True) == "steep_penalty"


def test_control():
    control = belt.read(belt.OUT)["control"]
    belt.s.regression([control])
    control["depth_m"] += 1e-8
    with pytest.raises(ValueError):
        belt.s.regression([control])


def test_resume_matches_frozen_order():
    import json
    import hashlib

    data = belt.s.inputs.cached_payload(belt.OUT)
    sources = belt.read(belt.SOURCES)
    meta = sources["uonuma"]
    t = next(t for t in data["towns"] if t["code"] == "15225")
    belt.check_resume(t, sources)
    assert t["funnel"]["unique"] == sum(t["funnel"]["stops"].values()) == 44861
    assert meta["indices"][0] == 19321
    pending = set(meta["indices"][meta["measured"] :])
    assert {i for cell in t["cells"].values() for i in cell.get("deferred_roots", [])} == {
        i for i, _, _, links, *_ in t["roots"] if pending.intersection(links)
    }
    # Restoring the deferred placeholders must reproduce every #499 assembly,
    # including its fingerprint, component lot indexes and position.
    for n in meta["indices"]:
        t["assemblies"][n][2] = dict(first_stop="deferred_budget", reason="time")
    raw = json.dumps(
        [v["assemblies"] for v in data["towns"]],
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
    ).encode()
    assert (
        hashlib.sha256(raw).hexdigest()
        == "5bf690fdc866c218533c6640fa3b59cad83d281d59116522129e86fe556967fa"
    )
    meta["indices"].reverse()
    with pytest.raises(ValueError):
        belt.check_resume(t, sources)


def test_sugawa_one_site_and_holds():
    data = belt.s.inputs.cached_payload(belt.OUT)
    town = next(t for t in data["towns"] if t["code"] == "15225")
    rows = data["rows"]
    site = next(r for r in rows if r["site"] == "HON-SW-3946e2f5")
    variants = [r for r in rows if r["selected"] == site["key"]]
    assert sorted(len(r["parcels"]) for r in variants) == [4, 5, 5]
    assert site["tier"] == "discretion" and site["misses"] == [
        dict(metric="p25", value_m=137.33823020012505, shortfall_m=2.6617697998749463)
    ]
    assert site["steep_review"] and site["return_avoids"] and site["cat_terrain_only"]["max_deg"] < 25
    assert all(line["type"] == "LineString" for line in site["routes"].values())
    assert all(p["地番"] in belt.packet(rows) for p in site["parcels"])
    assert site["area_m2"] == 721747.8068038662
    assert site["registry"] == {"status": "hold"} and site["card_pending"] == "story_regen_pending"
    assert site["getting_there"]["direct_km"][0][-1] == 30.0
    for row in variants:
        ids = set(row["lot_indices"])
        assert all(r["operating_area_m"] > 0 and r["buildings"] == 0 for r in row["rule10"])
        # Reversing the boundary traversal can change the final floating point bit.
        edges = {
            ((i, j) if i in ids else (j, i)): m for i, j, m in town["edges"] if (i in ids) != (j in ids)
        }
        assert {(i, j): m for i, j, m, *_ in row["neighbours"]} == pytest.approx(edges, rel=1e-14)
    site["rule10"][0]["owner"] = "injected"
    with pytest.raises(ValueError):
        belt.check_sites(rows, town)
