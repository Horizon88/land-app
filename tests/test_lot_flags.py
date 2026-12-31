"""Offline checks for reviewed evidence, without a county lookup."""

import ast
import hashlib
from pathlib import Path
import re
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import snowrecon_lot_flags as flags

out = ROOT / flags.OUT
lots = flags.read(out / "lots.json")["lots"]
cards = flags.read(out / "cards.json")
retry = flags.read(out / "retries.json")


def test_scope_and_exclusions():
    rows = {k: v["layouts"] for k, v in cards.items() if "layouts" in v}
    assert len(rows) == 32 and sum("original" in v for v in rows.values()) == 25
    assert sum("alternative" in v for v in rows.values()) == 12
    assert not rows.keys() & flags.EXCLUDE
    assert {lot for v in rows.values() for ids in v.values() for lot in ids} == set(
        lots
    )
    assert len(lots) == 53
    assert not set(lots) & set(
        "40111708101010000 40111705101010000 40111707101010000 7070007 7080091 7080092 7080117 1610000001011 1710000000100 1710000000101 1710000000103 1710000000104".split()
    )
    for folder in (flags.h.OUT, flags.d.OUT):
        for k, r in flags.read(ROOT / folder / "inputs.json").items():
            if not k.startswith(flags.d.ELKO):
                assert rows[k]["alternative"] == r["lots"]
    for k, layouts in rows.items():
        for ids in layouts.values():
            for lot in ids:
                assert flags.caption(lot, lots[lot]) in cards[k]["lines"]


def test_same_county_class_median(monkeypatch):
    def count(url, **kwargs):
        assert kwargs["where"] == "PropType='Vacant Land' AND COUNTYCD=49"
        return {"count": 4}

    def page(url, fields, where, **options):
        assert where == "PropType='Vacant Land' AND COUNTYCD=49"
        assert fields == ["OBJECTID", "PropType", "TotalValue", "TotalAcres"]
        i = options["resultOffset"]
        return {
            "features": [
                {
                    "attributes": dict(
                        OBJECTID=n, PropType="Vacant Land", TotalValue=v, TotalAcres=a
                    )
                }
                for n, (v, a) in list(enumerate([(10, 1), (40, 2), (90, 3), (999, 0)]))[
                    i : i + 2
                ]
            ]
        }

    monkeypatch.setattr(flags, "get", count)
    monkeypatch.setattr(flags, "query", page)
    sample = flags.cohort("MT", "Park", "Vacant Land", 49)
    assert sample["eligible"] == 3 and sample["median_per_ha"] == 20 / flags.HA
    assert flags.valuation(3, 1, 1 / flags.HA)["high_assessed_value"] is True
    assert flags.valuation(2.999, 1, 1 / flags.HA)["high_assessed_value"] is False
    assert flags.valuation(10, 1, 0)["ratio"] is None
    for r in lots.values():
        if r["ratio"] is None:
            assert r["county"] in ("Boundary", "Shoshone") and r[
                "high_assessed_value"
            ].startswith("not_available")
            continue
        assert r["where"].startswith(
            r["class_field"] + "=" + flags.quote(r["land_use"])
        )
        assert r["ratio"] == r["value"] / (r["acres"] * flags.HA) / r["median_per_ha"]
        assert r["high_assessed_value"] == (r["ratio"] >= 3 or r["value"] >= 1_000_000 or (r["improvements"].get("TotalBuildingValue") or 0) >= 500_000)
    assert sum(v["ratio"] is not None for v in lots.values()) == 49


def test_improvements_and_footprints():
    assert flags.flags({"TotalBuildingValue": 0}, 0)["built_on"] == "none"
    for field in ("TotalBuildingValue", "BLDG_SQFT"):
        assert flags.flags({field: 1}, 0)["built_on"] == "present"
    assert flags.flags({}, 0.001)["built_on"] == "present"
    assert sum(r["footprint_m2"] > 0 for r in lots.values()) == 8
    for r in lots.values():
        assert (
            flags.flags(r["improvements"], r["footprint_m2"])["built_on"]
            == r["built_on"]
        )


def test_retries_and_unsent_packet():
    rich = retry["Rich"]
    assert "unable to get local issuer certificate" in rich["attempts"][0]
    assert rich["system_ca"] == "/etc/ssl/cert.pem"
    assert rich["ownership"] == "ownership_unverified"
    assert set(flags.d.PAIR_LOTS) <= set(rich["matched"])
    assert retry["Elko"]["backoff_seconds"] == [0, 1, 3]
    assert all("403" in x for x in retry["Elko"]["attempts"])
    a = retry["Cache"]
    assert a["legal"] == "unknown" and a["county_record"]["objectid"] == 372
    assert a["county_m"] == a["to_m"] - a["from_lot_m"]
    assert (
        a["gap_m"] > 0
        and abs(a["unknown_m"] + a["udot_m"] + a["county_m"] - a["total_m"]) < 1e-8
    )
    draft = flags.county_draft()
    assert draft.count("DRAFT ONLY") == 1 and draft.count("lot-flags/retries.json") == 1


def test_reviewed_fields_only():
    tree = ast.parse(Path(flags.__file__).read_text())
    for call in ast.walk(tree):
        if isinstance(call, ast.Call):
            for kw in call.keywords:
                if kw.arg == "verify":
                    assert isinstance(kw.value, ast.Name) and kw.value.id == "CA"
    digest = hashlib.sha256()
    for p in sorted(out.glob("*.json")):
        assert not re.search(
            r'(?i)"(?:owner|owner_name|driver|address|contact|name|holder|email|phone|tier|verdict|claim|score|land_status)"\s*:|[\w.]+@[\w.]+',
            p.read_text(),
        )
        digest.update(p.name.encode())
        digest.update(p.read_bytes())
    assert (
        digest.hexdigest()
        == "e065497f112efd60155adb307f224c2fca46fd1cb60fe8428f9cd43fcc86d186"
    )

def test_large_lots_and_non_discriminating_housing_counts():
    assert flags.flags({"HOUSE_CNT": "1"}, 0)["built_on"] == "none"
    assert sum(r["built_on"] == "present" for r in lots.values()) == 10
    assert flags.valuation(999999, 500, 100000, 499999)["triggers"] == []
    assert flags.valuation(1000000, 500, 100000, 500000)["triggers"] == ["total", "buildings"]
    for lot, amount in [("49025932101010000", "$3,341,430"), ("49025929201010000", "$863,160"), ("230070039", "$11,256,595")]:
        text = flags.caption(lot, lots[lot])
        assert amount in text and "High value" in text and "not size-adjusted" in text
