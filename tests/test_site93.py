"""Frozen January checks. Never call external services from this suite."""

import sys
from pathlib import Path
from unittest.mock import patch
from collections import Counter

with patch.object(
    sys, "path", [str(Path(__file__).resolve().parents[1] / "scripts"), *sys.path]
):
    import snowrecon_site93 as s
    from check_snowrecon_story import safe


def get(k):
    return s.read(s.OUT / (k + ".json"))


def test_block():
    d = get("park")
    assert d["original_window_sha256"] == s.field["grids"]["grid-22"]["info"]["sha256"]
    assert len(d["identity"]) == 4 and not d["grid"]["missing"]
    assert all(
        x["resolution_m"] == 1 and x["valid"] and x["different"] == 0
        for x in d["identity"]
    )
    ids = set(d["ledger"])
    assert len(ids) == 6 and len({x["block"] for x in d["ledger"].values()}) == 1
    assert all(
        v["neighbours"] and s.a.m.permitted(v["sources"]) for v in d["ledger"].values()
    )
    assert {
        i
        for x in d["ledger"].values()
        for i, y in x["neighbours"].items()
        if y["reason"] == "same block"
    } == ids
    keys = {
        s.b.key([d["ledger"][i]["pid"] for i in group])
        for size in range(1, 6)
        for group in s.itertools.combinations(ids, size)
    }
    assert set(d["layouts"]) | set(d["skipped"]) == keys
    assert len(d["layouts"]) == 26 and len(d["skipped"]) == 36
    assert len({str(x["line"]) for x in d["layouts"].values()}) == 6
    assert Counter(x["comparison"] for x in d["layouts"].values()) == {
        "fail": 19,
        "discretion_with_steep_review": 7,
    }
    for key, x in d["layouts"].items():
        m = x["measurement"]
        assert (
            x["native_1m"]
            and x["connected"]
            and x["same_owner"]
            and not x["claim"]
            and not x["promote"]
        )
        assert set(x["travel"]) == s.idaho.b.TRAVEL
        assert x["fit"]["status"] == "qualified" and m["missing"] == 0
        assert x["shortfall_m"] == 150 - m["return_m"] >= 2.1502685546875
        assert x["criteria"] == s.idaho.b.criteria(x)
        assert x["queue"] == s.idaho.b.verdict(x)
        assert (x["queue"] == "discretion_candidate") == (key == d["pair"])
        assert (
            s.gate.decision(
                s.b.raw_inputs(m),
                x["fit"],
                native_verified=True,
                lots=[d["ledger"][i]["sources"] for i in x["objects"]],
                cat_clear=m["cat_clear"],
                descent_clear=m["return_line_clear"],
                land=x["land"],
            )
            == x["comparison"]
        )
        if x["comparison"] == s.idaho.b.M1:
            assert {k for k, g in m["gates"].items() if not g["pass"]} == {
                "intermediate",
                "steep",
            }
            assert (
                x["cat_clear"] and x["return_line_clear"] and 0 < x["shortfall_m"] <= 5
            )
            assert set(s.pair) <= set(x["lots"])
    orig = d["layouts"][d["pair"]]
    assert orig["measurement"]["gates"] == s.park["measurement"]["gates"]
    assert orig["exposure"] == s.park["exposure"]
    assert orig["fit"] == s.park["fit"]
    assert orig["line"] == get("routes")["return_line"]["polyline"]
    assert (
        d["decision"] == "discretion_final"
        and sum(x["handoff"] for x in d["layouts"].values()) == 1
    )
    assert get("handoff")["lots"] == s.pair and get("handoff")["group_count"] == 1


def test_land():
    assert get("instruments")["Madison"]["pct"] > 99.97
    assert get("instruments")["Park"]["pct"] == 0
    assert all(not x["exclude"] for x in get("screen")["ledger"].values())
    assert not any(any(x.values()) for x in get("park-control")["checks"].values())
    assert not any(x["tuple_match"] for x in get("indirect")["checks"].values())
    f = get("park-land")["ledger"]
    assert len(f) == 6 and all(x["land"] == "unresolved" for x in f.values())
    for i in s.pair:
        assert not f[i]["built"] and not f[i]["high_value"]
    lot = "49052034301010000"
    assert f[lot]["built"] and f[lot]["high_value"]
    assert (
        get("zoning")["subdivisions"]["hits"][lot][0]["area_m2"] == 159.01264565501748
    )
    for x in get("park")["layouts"].values():
        if lot in x["lots"]:
            assert x["flags"][lot]["built"] and x["flags"][lot]["high_value"]
    assert get("missing")["checks"]["Digital Elevation Model (DEM) 1 meter"] == []
    assert get("missing")["decision"] == "pending_lidar_final"


def test_grass():
    d = get("sweetgrass")
    assert set(d["lots"]) == set(s.grass)
    assert s.sg["base-north-west"]["status"] == "confirmed_with_steep_review"
    assert s.sg["base-north-west"]["return_m"] == 482.558837890625
    patent = s.s.close["title"]["glo"]["40111708101010000"]["rows"][0]
    text = (s.US / "sweetgrass-rule7/refresh.md").read_text()
    assert patent["accession"] == "SER-25-2022-0004" and patent["accession"] in text
    assert (
        patent["us"] == "Yes"
        and patent["mineral"] == "No"
        and get("sources")["glo"]["http"] == 401
    )
    assert {
        v["classes"]["CSE_DISP"] for x in d["lots"].values() for v in x["oil_gas"]
    } == {"Closed"}
    assert d["route"]["total_m"] == 22875.289680353882
    assert (
        sum(x["length_m"] for x in d["route"]["segments"] if x["winter"] == "plowed")
        == 19.808054486620467
    )
    assert all(
        not any(x["within250_m"].values())
        for k in ("sweetgrass", "park-title")
        for x in get(k)["listing_sources"]
    )


def test_privacy_and_meter():
    for p in [
        *s.OUT.iterdir(),
        s.US / "sweetgrass-rule7/refresh.md",
        s.US / "discretion-mt/FSE-19-recovery.md",
        s.US / "discretion-mt/park-49052034401010000.md",
    ]:
        safe(s.read(p) if p.suffix == ".json" else p.read_text())
        for term in [
            "grantee",
            "lessee",
            "ownername",
            "owneraddress",
            "owner_name",
            "agent_name",
            "mailing_address",
        ]:
            assert term not in p.read_text().lower()
    for v in get("disk")["runs"].values():
        assert (
            v["samples"]
            and v["minimum_bytes"] >= 6 * 2**30
            and 0 <= v["reserved_bytes"] <= 2**31
        )
