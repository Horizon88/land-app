from copy import deepcopy
from itertools import combinations
from pathlib import Path
import re
import sys
from unittest.mock import patch

with patch.object(
    sys, "path", [str(Path(__file__).resolve().parents[1] / "scripts"), *sys.path]
):
    import snowrecon_neighbour_access_rest as n

report = n.read(n.OUT)
sites = report["sites"]


def test_full_inventory_and_exact_claims():
    ledger = {}
    assert len(sites) == 4
    for st, card in n.targets():
        uid = card["snowrecon_id"]
        site = sites[uid]
        assert site["published_tier"] == card["tier"]
        base = set(card["lots"])
        inv = site["inventory"]["rows"]
        extra = sorted(k for k, v in inv.items() if v["outcome"] == "eligible")
        assert site["basis"] == ("same_owner" if st == "mt" else "contiguity")
        for k, v in inv.items():
            assert v["acres"] > 0 and v["outcome"]
            if k not in base:
                assert max(v["shared_m"].values()) > 0
            if k in extra:
                if st == "mt":
                    assert v["same_owner"] is True
                if "overlap" in v:
                    assert v["overlap"]["max_depth_m"] <= 5
        rows = site["layouts"]
        assert [r["lots"] for r in rows] == [
            sorted(base.union(b))
            for size in range(6 - len(base))
            for b in combinations(extra, size)
        ]
        assert site["source"]["layouts"] == [r["snowrecon_id"] for r in rows]
        for r in rows:
            assert r["floor_m"] == card["floor_m"]
            assert len(r["getting_there_km"]) == 7 and 0 <= r["easement_pct"] <= 100
            footprint = "+".join(sorted(k.split(":")[1] for k in r["lots"]))
            assert footprint not in ledger
            ledger[footprint] = dict(
                parent=uid, id=r["snowrecon_id"], status=r["status"]
            )
    assert ledger == report["layout_claims"] and len(ledger) == 60


def test_coverage_routes_and_access():
    for st, card in n.targets():
        site = sites[card["snowrecon_id"]]
        rows = site["layouts"]
        if st == "mt":
            assert site["source"]["products"] == []
            assert all(r["status"] == "no_lidar" and "tier" not in r for r in rows)
            continue
        assert site["source"]["tiles"] and all(
            t["url"].startswith(
                "https://prd-tnm.s3.amazonaws.com/StagedProducts/Elevation/1m/"
            )
            for t in site["source"]["tiles"]
        )
        for r in rows:
            a = r["access"]
            assert a["nearest_published_plowed_m"] is a["unplowed_m"] is None
            assert (
                a["unverified_change_m"]
                == a["unverified_m"] - rows[0]["access"]["unverified_m"]
            )
            assert a["distance_m"] > 0 and a["direct_public_road"] == "unknown"
            assert not n.decision(r, rows[0]) and not r["improvements"]
            m = r["metrics"]
            assert m["return_line"]["polyline"] and m["cat"] and "tracked" in m
            assert "status" in m["private_road"] and m["days"] >= 3
            if st == "ut":
                assert a["winter"] == "seasonal_closure"
                assert r["tier"] == "steep_review" and r["check"]["penalty_points"] > 0
                assert m["cat_steep_cells"] == m["return_steep_cells"] == 0
            else:
                assert a["winter"] == "unknown" and r["tier"] == "pass"


def test_unrounded_boundary():
    row = sites[n.IDS["nv"][0]]["layouts"][0]
    for v, tier in [(145, "discretion"), (144.999999, "fail")]:
        m = deepcopy(row["metrics"])
        m["return_m"] = v
        assert n.e.verdict(row, m)["tier"] == tier


def test_privacy_and_meter():
    assert not re.search(
        r'ownername|owner_name|mailing|address|owner1|"owner"\s*:',
        n.OUT.read_text(),
        re.I,
    )
    meter = report["meter"]
    assert 0 < meter["used"] <= meter["limit"] == 2**31
    assert min(meter["start"], meter["low"], meter["end"]) >= 5 * 2**30
    for site in sites.values():
        assert all(v == "unknown" for v in site["additional_lots"].values())
