import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import snowrecon_rule10_us34 as screen

CARDS = json.loads(
    (Path(__file__).parents[1] / screen.OUT / "cards.js")
    .read_text()
    .removeprefix("export default ")
    .strip()
    .removesuffix(";")
)


def test_decision():
    assert (
        screen.strictest([screen.CLEAR, screen.BLOCK, screen.UNKNOWN]) == screen.BLOCK
    )
    assert screen.strictest([screen.UNKNOWN, screen.CLEAR]) == screen.UNKNOWN
    assert screen.inside(5) and not screen.inside(5.000001)
    for plat in [0, 1]:
        for match in [0, 1]:
            assert screen.built_out(plat, match) == bool(plat and match)
    assert screen.classify("SKI RESORT") == "resort_operator"
    assert screen.classify("HOA") == "club_or_hoa"
    assert screen.classify("") == "unresolved"


def test_scoped_evidence():
    assert set(CARDS) == set(screen.SITES.values())
    for st, site in screen.SITES.items():
        card = CARDS[site]
        assert set(card) == {"outcome", "land_status", "lots", "sources"}
        assert (
            card["outcome"]
            == screen.strictest(r["outcome"] for r in card["lots"].values())
            == screen.UNKNOWN
        )
        assert card["land_status"] == screen.STATUS[screen.UNKNOWN]
        assert set(card["lots"]) == set(screen.IDS[st])
        assert card["sources"]["sha256"] == screen.PBF[st][1]
        for lot, row in card["lots"].items():
            assert set(row) - {"naip"} == {
                "outcome",
                "triggers",
                "unresolved",
                "assessor",
                "ski",
                "community",
                "flags",
                "affiliation",
                "operating_boundary_m",
                "subdivision",
            }
            assert any("USFS special-use" in item for item in row["unresolved"])
            assert (
                row["flags"]["assessment_review"]
                == "high assessed value, review improvements"
            ) == (lot in {"1610000001011", "1710000000101"})
            a = row["assessor"]
            assert set(a) <= {
                "url",
                "owner_class",
                "built_on",
                "assessed_value_usd",
                "status",
                "accounts",
                "account_assessments_usd",
                "public_record_indicator",
                "legal_plat_indicator",
                "assessment_zone_codes",
            }
            assert a["owner_class"] == "other" and a["built_on"] is False
            assert a["url"] == (screen.DIAL if st == "OR" else screen.ELKO) + lot
            assert a.get("assessment_zone_codes", []) in ([], ["OS"])
            assert row["ski"]["mode"] == "osm_only"
            assert row["ski"]["distance_m"] > 5 and not row["ski"]["inside_or_touching"]
            assert row["ski"]["nearest_piste_line"]["distance_m"] > 5
            assert not row["community"]["osm_intersections"]
            s = row["subdivision"]
            assert s["under_2ha"] == 0 and s["within_500m"] >= s["adjoining"] > 0
            assert s["improved_share"] is None
            if st == "OR":
                assert (
                    s["plat_hits"] == row["community"]["destination_resort_hits"] == 0
                )
                assert "F1" in row["community"]["zone_codes"]
                assert row["community"]["black_butte_ranch_distance_m"] > 17000
            else:
                assert s["plat_hits"] is row["community"]["zone_codes"] is None
                assert "403" in str(row["unresolved"])


def test_affiliations_and_flags():
    import snowrecon_us34_follow as follow

    ref = {"entity": "Fixture A", "parent": "Fixture B", "addresses": ["Unit X Road"]}
    for owner, why in [
        ({"entity": "Fixture A"}, "entity"),
        ({"entity": "Fixture B"}, "parent"),
        ({"entity": "Fixture C", "addresses": ["UNIT X RD"]}, "address"),
        ({"entity": "Fixture D", "managers": ["Fixture A"]}, "manager"),
    ]:
        rule = follow.match(owner, ref)
        assert rule == why
        assert follow.decision(rule, None, None, None, True) == screen.BLOCK
    assert follow.match({"entity": "Fixture ABC"}, ref) is None
    assert follow.decision(None, 5, 0, False, False) == screen.BLOCK
    assert follow.decision(None, 5.01, 1, False, False) == screen.CLEAR
    assert follow.decision(None, 5.01, 1, True, False) == screen.BLOCK
    assert follow.decision(None, None, 0, False, True) == screen.UNKNOWN
    assert follow.flags(3, 1, 1 / follow.HA, 1, {})["high_assessed_value"]
    assert not follow.flags(2.99, 1, 1 / follow.HA, 0, {})["high_assessed_value"]


def test_existing_club_exclusion():
    import snowrecon_us34_follow as follow

    lots = "25033610101010000-25033611101010000-25033614101010000"
    national = (
        Path(__file__).parents[1] / screen.OUT.parent / "land-screen.js"
    ).read_text()
    fixture = next(
        line for line in national.splitlines() if '"MB-' + lots + '"' in line
    )
    status = json.loads(fixture.strip().rstrip(","))[1]
    # The public fixture supplies a confirmed exclusion, never raw names.
    assert status == screen.STATUS[screen.BLOCK]
    assert (
        follow.decision(status == screen.STATUS[screen.BLOCK], None, None, None, True)
        == screen.BLOCK
    )


def test_scoped_flags_and_privacy():
    for st, site in screen.SITES.items():
        rows = CARDS[site]["lots"]
        for lot, r in rows.items():
            aff = r["affiliation"]
            assert aff == {
                "status": "not_checked",
                "map_reference_count": 16 if st == "OR" else 3,
                "exact_map_name_match": False,
            }
            assert r["operating_boundary_m"] is None
            f = r["flags"]
            assert set(f) == {
                "value",
                "acres",
                "per_ha",
                "ratio",
                "high_assessed_value",
                "built_on",
                "positive_fields",
                "footprint_m2",
                "improvements",
                "assessment_review",
            } | ({"land_market_value"} if st == "OR" else set())
            assert set(f["improvements"]) <= {"RMV_Impr", "TotalBuildingValue"}
            assert f["positive_fields"] in ([], ["Microsoft footprint"])
            assert f["built_on"] == (
                "present" if lot in {"7070007", "7080092", "7080117"} else "none"
            )
            assert r["outcome"] == screen.UNKNOWN
            if st == "OR":
                assert (
                    f["ratio"]
                    == f["per_ha"]
                    / CARDS[site]["sources"]["follow_up"]["valuation"]["median_per_ha"]
                )
                assert f["high_assessed_value"] is False
            else:
                assert (
                    f["ratio"] is None
                    and f["high_assessed_value"] == "not_available (field missing)"
                )
    f = CARDS[screen.SITES["OR"]]["lots"]["1710000000101"]["flags"]
    assert (
        f["value"],
        f["land_market_value"],
        f["improvements"]["RMV_Impr"],
        f["footprint_m2"],
    ) == (1260988, 17464850, 0, 0)
