import copy
from collections import Counter
from pathlib import Path
import sys
from unittest.mock import patch

import pytest

ROOT = Path(__file__).resolve().parents[1]
with patch.object(sys, "path", [str(ROOT / "scripts"), *sys.path]):
    import snowrecon_honshu_ledger as ledger
    import check_snowrecon_privacy as privacy

inputs = ledger.inputs


@pytest.fixture(scope="module")
def data():
    return inputs.cached_payload(inputs.HONSHU_LEDGER)


def row_by_label(data, code, place, labels):
    found = [
        r
        for r in data["rows"]
        if r["code"] == code
        and {(p["所在"], p["地番"]) for p in r["parcels"]} == {(place, i) for i in labels}
    ]
    assert len(found) == 1
    return found[0]


def test_replays(data):
    base = row_by_label(data, "02210", "小国和古婦沢", ["1-6"])
    assert base["lane"] == "strict" and base["relief_m"] == 184
    assert base["robustness"]["median_m"] == 157.19 and base["robustness"]["passed"]
    assert base["snow_cm"] == 210 and (base["snow_v1"], base["snow_v2"]) == ("fail", "pass")
    assert base["key"] not in data["packet"]
    assert base["snow_g02_22_cm"] == 151 and base["snow_g02_22_v2"] == "fail"
    assert base["first_stop"] == "snow_fail_g02_22"
    assert base["morioka"]["km"] == 138.62 and not base["morioka"]["inside_80km"]
    both = row_by_label(data, "02210", "小国和古婦沢", ["1-6", "1-3"])
    assert both["lane"] == "base+ski-through" and both["key"] not in data["packet"]
    iwate = row_by_label(data, "03214", "古屋敷", ["99-7", "99-8"])
    assert (iwate["relief_m"], iwate["return_m"]) == (202, 144)
    assert iwate["growth"]["attempts"] > 0
    assert iwate["vertical"]["median_m"] < 145 and iwate["vertical"]["p25_m"] < 135
    assert "p25" in iwate["label"] and "151 cm" in base["label"]
    assert any(r["site"] == "HON-003" and r["relief_m"] == 147 for r in data["rows"])


def test_identity_and_deduplication(data):
    all_rows = data["rows"] + data["alternatives"]
    keys = {r["key"] for r in all_rows}
    assert len(keys) == len(all_rows)
    used = set()
    for row in data["rows"]:
        assert ledger.fingerprint(row["code"], row["parcels"][::-1]) == row["key"]
        for p in row["parcels"]:
            k = row["lane"], ledger.identity(row["code"], p)
            assert k not in used
            used.add(k)
    assert {o["key"] for o in data["overlap"]} == {r["key"] for r in data["alternatives"]}
    assert all(o["key"] in keys and set(o["with_keys"]) <= keys for o in data["overlap"])
    for r in all_rows:
        assert r["registry"] == {"status": "hold"}
        assert r["first_stop"] not in ("verified", "unmeasured", None)
        assert (r["snow_v1"], r["snow_v2"]) == ledger.thresholds(r["snow_cm"])
        if r["first_stop"] == "no_dem":
            assert r["tile_ids"]
        if r.get("growth"):
            assert r["growth"]["attempts"] <= 200
            assert r["growth"]["best"] is None or r["growth"]["best"] in keys
        if r["first_stop"] == "registry":
            assert all(r["gates"].values()) and r["robustness"]["passed"] and not r["provisional"]
    assert data["dem1a_tiles"] <= 3000
    assert Counter(
        (r["stage"], r["lane"])
        for r in all_rows
        if r["stage"] in ("resort", "pool") and r["code"] not in ledger.NEW_TOWNS
    ) == {
        ("resort", "strict"): 40,
        ("resort", "base+ski-through"): 15,
        ("pool", "strict"): 94,
        ("pool", "base+ski-through"): 40,
    }
    assert sum(r["origin"] == "B" for r in all_rows) == 53


def test_cache_publication(data, tmp_path, monkeypatch):
    monkeypatch.setattr(ledger, "CACHE", tmp_path)
    corridor = inputs.cached_payload(inputs.HONSHU_CORRIDORS_B)
    original = inputs.stamped
    monkeypatch.setattr(inputs, "ROOT", tmp_path)
    (tmp_path / "docs").mkdir()
    monkeypatch.setattr(inputs, "stamped", lambda key, obj: original(key, obj, ROOT))
    for _ in range(2):
        ledger.publish_products(data, corridor)
        for path in (inputs.HONSHU_LEDGER, inputs.HONSHU_PACKET, inputs.HONSHU_CORRIDORS_B, ledger.B_PACKET):
            assert (tmp_path / path).read_bytes() == (ROOT / path).read_bytes()


@pytest.mark.parametrize("field", ["所有者", "氏名", "住所", "owner", "name_of", "address", "holder"])
def test_closed_schema(data, field):
    bad = copy.deepcopy(data)
    bad["rows"][0]["registry"][field] = None
    with pytest.raises(ValueError, match="restricted field"):
        privacy.check_honshu_ledger(bad)
    packet = (ROOT / inputs.HONSHU_PACKET).read_text()
    with pytest.raises(ValueError, match="restricted CSV"):
        privacy.check_honshu_ledger(data, packet.replace("checks", field, 1))


def test_packet_matches(data):
    privacy.check_honshu_ledger(data)
    selected = [r for r in data["rows"] if r["key"] in data["packet"]]
    lookup = {r["key"]: r for r in data["rows"]}
    assert (
        ledger.csv_text(selected[::-1], [lookup[k] for k in data["inquiries"]])
        == (ROOT / inputs.HONSHU_PACKET).read_text()
    )


def test_extension(data):
    assert set(data["extension"]) == set(ledger.NEW_TOWNS)
    assert data["p2_acceptance"] == "pending acceptance"
    rows = data["rows"] + data["alternatives"]
    for code, counts in data["extension"].items():
        expected = Counter(r["first_stop"] for r in rows if r["code"] == code and r["stage"] != "resort")
        assert counts["first_stops"] == expected
        assert sum(expected.values()) == counts.get("assemblies", 0) + counts["growth"] + counts["subsets"]
    for r in rows:
        copy_row = copy.deepcopy(r)
        ledger.climate_record(copy_row, r["snow_g02_22_cm"])
        assert r == copy_row
        if r["code"].startswith("03"):
            assert r["p2"] in ("clear", "hold", "block")
            if "parcels" in r:
                assert len(r["p2_coverage"]) == len(r["parcels"])
        else:
            assert r["p2"] == "n/a"


def test_packet_priority_and_contract_only():
    import csv

    def candidate(code, status):
        return dict(
            key=code,
            code=code,
            p2=status,
            lane="strict",
            snow_v1="pass",
            road_m=50,
            robustness={"median_m": 160},
            parcels=[dict(所在="TEST", 地番="1", area_m2=10, through=False)],
        )

    rows = list(csv.reader(ledger.csv_text([candidate("A", "hold"), candidate("B", "clear")]).splitlines()))
    assert rows[1][0] == "B" and rows[1][-1] == ledger.CONTRACT
    assert rows[2][0] == "A" and rows[2][-1] == ledger.CHECKS


@pytest.mark.parametrize(
    "value,tier", [(145, "discretion"), (149, "discretion"), (144, "fail"), (144.99, "fail")]
)
def test_one_shortfall(data, value, tier):
    ref = next(r for r in data["rows"] if r["site"] == "HON-003")
    margin = ledger.a.read(inputs.HONSHU_GATES)["discretion_margin_m"]
    assert margin == 5
    for field, gate in (("relief_m", "G4"), ("return_m", "G6")):
        row = dict(
            ref,
            relief_m=160,
            return_m=160,
            registry={"status": "hold"},
            snow_g02_22_v2="pass",
            robustness={"passed": True},
            gates=dict.fromkeys(ref["gates"], True),
        )
        row.pop("tier")
        row[field] = value
        row["gates"][gate] = False
        result = ledger.discretion_review(row, margin)
        assert result["tier"] == tier
        assert result["misses"][gate]["tier"] == tier
        if tier == "discretion":
            assert result["misses"][gate]["measured_m"] == value
            assert result["misses"][gate]["shortfall_m"] == str(150 - value)
            row["discretion_review"] = result
            assert ledger.eligible_for_lookup(row)
            row["snow_g02_22_v2"] = None
            row["gates"]["G7"] = None
            unresolved = ledger.discretion_review(row, margin)
            assert unresolved["snow"] == "unverified" and unresolved["tier"] == "unverified"
            assert not ledger.eligible_for_lookup(row)


def test_hon003_separate_misses(data):
    row = next(r for r in data["rows"] if r["site"] == "HON-003")
    review = row["discretion_review"]
    assert review["tier"] == "fail"
    assert review["misses"] == {
        "G4": {"tier": "discretion", "measured_m": 147, "shortfall_m": "3"},
        "G6": {"tier": "fail", "measured_m": 78, "shortfall_m": "72"},
    }
    assert row["key"] not in data["packet"]
    assert "147 m" in row["label"] and "78 m" in row["label"]


@pytest.mark.parametrize("depth", [None, 172])
def test_unverified_registry_stop(data, depth):
    row = copy.deepcopy(data["rows"][0])
    row["first_stop"] = "registry"
    ledger.climate_record(row, depth)
    assert row["first_stop"] == "snow_unverified_g02_22"
    assert row["gates"]["G7"] is None
    assert not ledger.eligible_for_lookup(row)


def test_inquiries_require_lookup_eligibility(data):
    assert not data["packet"] and not data["inquiries"]
    assert len((ROOT / inputs.HONSHU_PACKET).read_text().splitlines()) == 1


def test_discretion_reaches_packet_on_hold(data):
    row = copy.deepcopy(next(r for r in data["rows"] if r["site"] == "HON-003"))
    row.update(
        relief_m=147,
        return_m=160,
        first_stop="relief",
        gates=dict.fromkeys(row["gates"], True),
        snow_g02_22_cm=210,
        robustness={"passed": True, "median_m": 160},
        provisional=False,
        public_or_contract_30m=False,
        p2="hold",
    )
    row["gates"]["G4"] = False
    assert row["registry"] == {"status": "hold"}
    row.update(ledger.vertical_tier(147, 160, 145, snow="pass"))
    row["snow_g02_22_v2"] = "pass"
    north = {"data": {"rows": [row], "alternatives": []}, "extra": []}
    assert ledger.combine(north, {})["packet"] == [row["key"]]
    assert ledger.eligible_for_lookup(row)
    assert row["key"] in ledger.csv_text([row])
    row["snow_g02_22_v2"] = "marginal"
    assert not ledger.eligible_for_lookup(row)


@pytest.mark.parametrize(
    "value,tier", [(145.00, "discretion"), (144.99, "fail"), (150.00, "pass"), (149.999, "discretion")]
)
def test_exact_tier(value, tier):
    assert ledger.DISCRETION_MARGIN_M == 5
    us = ROOT / "scripts/snowrecon_us_gates.json"
    if us.exists():
        assert ledger.a.read(us).get("discretion_margin_m", 5) == ledger.DISCRETION_MARGIN_M
    for args in [(value, 150, 140), (150, value, 140)]:
        result = ledger.vertical_tier(*args, snow="pass")
        assert result["tier"] == tier and result["snow_status"] == "pass"
        pending = ledger.vertical_tier(*args)
        assert pending["snow_status"] == "unverified"
        assert pending["tier"] == ("fail" if tier == "fail" else "unverified")
        if tier == "discretion":
            assert pending["shortfall_m"] == result["shortfall_m"]
            assert "snow unverified" in pending["label"]
            assert "included" not in pending["label"]
    assert ledger.vertical_tier(147, 147, 140)["tier"] == "unverified"
    assert ledger.vertical_tier(150, 147, 137, snow="pass")["tier"] == "discretion"
    assert ledger.vertical_tier(150, 150, 135, snow="pass")["tier"] == "discretion"
    assert (
        ledger.vertical_tier(150, 147.31, 140, snow="pass")["label"]
        == "return 147.31 m - 2.69 m under 150 m, included by discretion"
    )
    for kw in [dict(provisional=True), dict(other=False), dict(snow="fail")]:
        assert ledger.vertical_tier(150, 147, 140, **kw)["tier"] == "fail"


def test_r2_funnels(data):
    assert len({r["key"] for r in data["uncapped"]}) == 408
    assert all(r["first_stop"] for r in data["uncapped"])
    assert all(t["screened"] == t["pairs"] and not t["pair_cap_omitted"] for t in data["extension"].values())
    assert all(r["tier"] == "fail" for r in data["rows"] + data["alternatives"])
    assert data["ingest"]["snowbelt"]["rows"] == 358
    corridors = inputs.cached_payload(inputs.HONSHU_CORRIDORS_B)
    assert corridors["order"] == ledger.NORTH
    for code, town in corridors["towns"].items():
        rows = [r for r in corridors["corridors"] if r["code"] == code]
        assert not town["unmeasured"] and len(rows) == town["corridors"]
        assert Counter(r["first_stop"] for r in rows) == town["first_stops"]
        assert sum(town["tiers"].values()) == town["measured"]
        for r in rows:
            assert r["vertical_m"] >= 145 and r["road_m"] <= 1000
            assert r["snow_cm"] >= corridors["floors_cm"][code[:2]]
            assert r["p2"] in ("hold", "clear", "block", "n/a")
            assert all(
                f"snow_g02_{edition}_v{version}" in r["snow"] for edition in (12, 22) for version in (1, 2)
            )
            if r["covered"]:
                assert ledger.fingerprint(code, r["lot_cover"]) == r["key"]
    bad = copy.deepcopy(corridors)
    bad["corridors"][0]["owner"] = None
    with pytest.raises(ValueError, match="restricted field"):
        privacy.check_honshu_ledger(data, corridors=bad)


@pytest.mark.parametrize(
    "snow,connected,tier",
    [
        ("pass", False, "fail"),
        ("pass", True, "pass"),
        ("marginal", True, "unverified"),
        (None, True, "unverified"),
        ("fail", True, "fail"),
    ],
)
def test_retier_connected_and_snow(data, tmp_path, monkeypatch, snow, connected, tier):
    row = copy.deepcopy(data["rows"][0])
    row.update(
        gates=dict.fromkeys(row["gates"], True),
        site=None,
        provisional=False,
        p2="hold",
        public_or_contract_30m=False,
        relief_m=160,
        return_m=160 if connected else 120,
        first_stop="return" if not connected else "robustness",
        snow_g02_22_v2=snow,
        morioka={"km": 1},
    )
    row["gates"]["G6"] = connected
    monkeypatch.setattr(ledger, "CACHE", tmp_path)
    ledger.save(row["key"] + ".raw", dict(relief_m=160, median_m=152, p25_m=141, max_steep_m=10))
    ledger.retier(row, row["parcels"])
    assert row["tier"] == tier
    assert ledger.eligible_for_lookup(row) == (tier == "pass")


@pytest.mark.parametrize(
    "depth,connected,tier",
    [(None, 160, "unverified"), (172, 160, "unverified"), (220, 120, "fail"), (220, 160, "discretion")],
)
def test_imported_rechecks_before_selection(data, depth, connected, tier):
    row = copy.deepcopy(data["rows"][0])
    row.update(
        gates=dict.fromkeys(row["gates"], True),
        provisional=False,
        p2="hold",
        public_or_contract_30m=False,
        relief_m=147,
        return_m=connected,
        first_stop="discretion",
        snow_g02_22_cm=depth,
        tier="discretion",
        morioka={"km": 1},
        robustness=dict(median_m=152, p25_m=141, max_steep_m=10),
    )
    row["gates"]["G4"] = False
    result = ledger.imported(row, "corridors_a", set(row))
    assert result["tier"] == tier
    if tier == "unverified":
        assert result["shortfall_m"] == "3"
        assert result["first_stop"] == "snow_unverified_g02_22"
        live = copy.deepcopy(row)
        live.update(snow_g02_22_v2="pass", snow_status="pass")
        north = {"data": {"rows": [result, live], "alternatives": []}, "extra": []}
        assert ledger.combine(north, {})["rows"] == [live]


@pytest.mark.parametrize(
    "change", [dict(extra=1), dict(first_stop="unknown"), dict(key="invalid"), dict(code="00000")]
)
def test_uncapped_schema(data, change):
    audit = [dict(data["uncapped"][0], **change), *data["uncapped"][1:]]
    with pytest.raises(ValueError, match="uncapped"):
        privacy.check_honshu_ledger(dict(data, uncapped=audit))


def test_v5_off_matches_r2(data):
    import hashlib

    original = ledger.validate_evidence(data)
    stamp = inputs.stamped(inputs.HONSHU_LEDGER, original)
    stamp["_inputs"].pop(inputs.KOKUYU_2025)
    assert hashlib.sha256((ledger.encode(stamp) + "\n").encode()).hexdigest() == ledger.a.read(
        "scripts/snowrecon_kokuyu2025_sources.json"
    )["ledger_r2"]
    assert list(data["diagnostics"]) == ["farm_skiover", "national_resolved"]
    assert not data["packet"] and not data["inquiries"]
    assert data["diagnostics"] == {"national_resolved": [], "farm_skiover": []}
    bad = copy.deepcopy(data)
    bad["rows"][0]["kokuyu2025"] = {}
    with pytest.raises(ValueError, match="forest columns"):
        ledger.validate_evidence(bad)


@pytest.mark.parametrize("span,tier", [(144.999, "fail"), (145, "discretion"), (149.999, "discretion")])
def test_retier_limiting_span(data, tmp_path, monkeypatch, span, tier):
    row = copy.deepcopy(data["rows"][0])
    row.update(
        gates=dict.fromkeys(row["gates"], True), site=None, provisional=False, p2="hold",
        public_or_contract_30m=False, relief_m=149, return_m=round(span), first_stop="relief",
        snow_g02_22_v2="pass", morioka={"km": 1},
    )
    row["gates"].update(G4=False, G6=row["return_m"] >= 150)
    monkeypatch.setattr(ledger, "CACHE", tmp_path)
    metrics = dict(relief_m=149, median_m=148, p25_m=137, max_steep_m=10)
    ledger.save(row["key"] + ".raw", metrics)
    monkeypatch.setattr(ledger, "exact_metrics", lambda lots: dict(metrics, connected_m=span))
    ledger.retier(row, row["parcels"])
    assert row["tier"] == tier
    assert row["return_m"] == span and row["gates"]["G6"] is False
    assert ledger.eligible_for_lookup(row) == (tier == "discretion")
