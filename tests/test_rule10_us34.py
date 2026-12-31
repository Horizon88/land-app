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
            assert set(row) == {
                "outcome",
                "triggers",
                "unresolved",
                "assessor",
                "ski",
                "community",
                "subdivision",
            }
            assert any("USFS special-use" in item for item in row["unresolved"])
            assert (
                "high assessed value, review improvements" in row["unresolved"]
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
