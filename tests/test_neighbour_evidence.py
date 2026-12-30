"""Offline reconciliation of exact lidar footprints and the Plot Swipe notes."""

import json, re, sys
from pathlib import Path
from unittest.mock import patch

with patch.object(sys, "path", [str(Path(__file__).resolve().parents[1] / "scripts"), *sys.path]):
    import snowrecon_neighbour_evidence as n

packet = n.read(n.OUT / "adjacency.json")
table = packet["lots"]
ledger = n.read(n.OUT / "layouts.json")
cards = n.read(n.ROOT / "docs/snowrecon_us/neighbour-evidence.json")


def test_scope_and_layout_order():
    assert len(n.scope()) == len(cards) == 88
    assert len(table) == 76
    assert all(x["status"] == "checked" for x in table.values())
    assert all("401117" not in k for k in table)
    for r in n.plans():
        item = n.read(n.DD / (r["id"] + ".neighbours.json"))["neighbour_evidence"]
        assert item == n.summarize(r, table, ledger)
        assert item["note"] == cards[r["id"]]
        keys = item["layout_keys"]
        assert keys == sorted(set(keys), key=lambda k: (k.count("+"), k))
        assert max(k.count("+") for k in keys) < 5
        assert n.key(r["lots"]) in keys
        assert set(item["table"]) == set(r["lots"])
        assert "tier" not in item


def test_meter_and_claims():
    info = n.read(n.OUT / "windows.json")
    assert 0 < packet["bytes_reserved"] <= info["bytes_reserved"] <= n.LIMIT
    assert min(packet["start_free"], packet["end_free"], info["free_after"]) >= 5 * 2**30
    claims = n.read(n.CLAIMS)
    assert len({frozenset(k.split("+")) for k in claims}) == len(claims)
    added = {k for k, r in claims.items() if r["lane"] == n.LANE}
    previous = {lot for k, r in claims.items() if r["lane"] != n.LANE for lot in k.split("+")}
    lots = [lot for k in added for lot in k.split("+")]
    assert len(lots) == len(set(lots)) and not previous.intersection(lots)
    sites = [(r, n.summarize(r, table, ledger)) for r in n.plans()]
    assert claims == n.selected_claims(claims, sites)
    assert added <= {e["best_measured"] for r, e in sites if not r["shadow_only"]}
    travel = n.read(n.OUT / "travel.json")
    for k, record in ledger.items():
        assert len(travel[k]) == 7
        assert record["basis"] == n.basis(k, table)
        for x in record["fits"].values():
            if x["status"] == "measured":
                assert all(info["windows"][w]["source_m"] == 1 for w in x["windows"])
            elif x["status"] == "pending_retry":
                assert x["host"]
    for k, r in claims.items():
        if r["lane"] == n.LANE:
            assert r["id"] == k and any(x["status"] == "measured" for x in ledger[k]["fits"].values())


def test_regression_and_rules():
    root = next(r for r in n.scope() if r["id"] == "CW-MT-06090614101010000")
    result = ledger[n.key(root["lots"])]["fits"][str(root["snow"]["floor_m"])]
    assert result["return_m"] == root["return_m"]
    assert result["vertical_m"] == root["snow"]["vertical_m"]
    for layout in ledger.values():
        for x in layout["fits"].values():
            if x.get("assessment") in ("steep terrain review", "pass", "discretion"):
                assert x["cat_clear"] and x["return_clear"]
            if x.get("assessment") == "discretion":
                s = x["shortfall"]
                assert (
                    -n.w.us.CFG["discretion_margin_m"]
                    <= n.w.us.gate(s["value"], s["threshold"])["margin"]
                    == s["margin"]
                    < 0
                )
                assert s["value"] == x["gates"][s["gate"]]["value"]
    assert n.ob.classify(result, True, False)[0] == "fail"
    assert n.ob.classify(result, False, True)[0] == "fail"


def test_privacy():
    for v in table.values():
        assert set(v) == {"neighbours", "date", "url", "status"}
        for a in v["neighbours"]:
            assert set(a) == {"lot", "acres", "contact", "basis"}
            assert re.fullmatch("[A-Za-z0-9._ -]+", a["lot"])
            assert a["basis"] in {"same_owner", "different_owner", "contiguity_only"}
    for file in [
        *n.OUT.glob("*.json"),
        *n.DD.glob("*.neighbours.json"),
        n.ROOT / "docs/snowrecon_us/neighbour-evidence.json",
    ]:
        assert not re.search(
            r'(?i)ownername|"owner"|mailing|address|grantee|holder|@', file.read_text()
        )


def test_named_rows_and_shoshone_shortfall():
    named = [
        r for r in n.plans() if r["id"].startswith(("CW-MT-060906", "MT-", "OBW-ID-57", "OBW-ID-D3"))
    ]
    assert len(named) == 8
    for r in named:
        v = n.summarize(r, table, ledger)
        assert v["measured"] == len(r["plans"])
        best = v["best_measured"]
        if best:
            assert not ledger[best]["boundary_review"]
            assert ledger[best]["basis"] != "contiguity_only"
    trio = next(r for r in named if r["id"].startswith("OBW-ID-D3"))
    fit = ledger[n.key(trio["lots"])]["fits"][str(trio["snow"]["floor_m"])]
    assert fit["assessment"] == "discretion"
    assert all(
        str(value) in cards[trio["id"]]
        for value in (fit["return_m"], -fit["shortfall"]["margin"], trio["return_m"])
    )
