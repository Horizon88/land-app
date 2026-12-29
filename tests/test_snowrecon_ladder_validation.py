import json
import sys
from copy import deepcopy
from pathlib import Path
from unittest.mock import patch

with patch.object(sys, "path", [str(Path(__file__).resolve().parents[1] / "scripts"), *sys.path]):
    import snowrecon_ladder_validation as validation

PUBLISHED = json.loads(validation.OUT.read_bytes())
DATA = {k: v for k, v in PUBLISHED.items() if k != "_inputs"}
SITES = DATA["controls"]
DECK = validation.us.ROOT / "docs/bitterroot/index.json"


def test_exact_calibration_replay():
    reference = json.loads((validation.OUT.parent / "snowrecon_us_calibration.json").read_bytes())
    for name, old in reference["controls"].items():
        site = SITES[name]
        for k in ("lat", "lon", "base_m", "top_m"):
            assert site[k] == old[k]
        assert str(site["osm_way"]) == str(old["osm_way"])
        for k in (
            "n",
            "r2",
            "se_m",
            "floor_m",
            "floor_tier",
            "vert_above_floor_m",
            "ski_ac_above_floor",
            "ski_share",
        ):
            assert site["rungs"]["R0"][k] == old[k]
    assert SITES["Lost Trail"]["rungs"]["R0"]["floor_tier"] == "unverified"


def test_diagnostics_do_not_reclassify_deck(tmp_path):
    before = DECK.read_bytes()
    rows = json.loads(before)["rows"]
    untouched = deepcopy(rows)

    def cached(lat, lon, state, crest):
        section = DATA["bitterroot"]
        return deepcopy(
            next(
                c["rungs"]
                for c in [section["ward"], *section["cards"].values()]
                if (c["lat"], c["lon"]) == (lat, lon)
            )
        )

    out = tmp_path / "report.json"
    with patch.object(validation, "ladder", cached), patch.object(
        validation, "controls", return_value=SITES
    ), patch.object(validation, "OUT", out):
        assert validation.report(SITES, rows) == DATA
        validation.main()
    assert json.loads(out.read_bytes()) == PUBLISHED
    assert DATA["diagnostic"] is True
    assert rows == untouched  # includes every nested calibration tier and passed field
    assert DECK.read_bytes() == before


def test_coverage_and_spreads():
    assert (
        len({s["osm_way"] for s in SITES.values()})
        == len(validation.SITES) + len(validation.EXTRA)
        == len(SITES)
    )
    for site in SITES.values():
        assert site["dem_source"]
        for rung in validation.RUNGS:
            fit = site["rungs"][rung]
            if site["dem_source"] == "no_dem":
                assert site["base_m"] is site["top_m"] is None
                assert fit["floor_tier"] == "no_dem"
            else:
                assert 0 < site["base_m"] < site["top_m"]
                assert validation.us.floor_test(fit)[1] == fit["floor_tier"]
    block = DATA["bitterroot"]
    assert set(block["cards"]) == set(validation.CARDS)
    for point in [*SITES.values(), block["ward"], *block["cards"].values()]:
        for fit in point["rungs"].values():
            loo = fit["leave_one_out"]
            assert len(loo["by_omitted_station_m"]) == fit["n"]
            valid = [h for h in loo["by_omitted_station_m"].values() if h is not None]
            assert len(valid) == loo["qualified"]
            assert loo["spread_m"] == (max(valid) - min(valid) if len(valid) > 1 else None)


def test_missing_dem_and_false_negatives_separate():
    sites = {
        i: {"rungs": {r: {"floor_tier": tier, "floor_m": None} for r in validation.RUNGS}}
        for i, tier in enumerate(("no_dem", "fail", "unverified", "pass"))
    }
    for counts in validation.summarize(sites).values():
        assert (
            counts["false_negatives"] == counts["no_dem"] == counts["unverified"] == counts["passes"] == 1
        )


def test_refits_omit_each_station_once():
    stations = [{"id": str(i), "elev_m": i * 100, "snow_days": i * 8} for i in range(7)]
    assert validation.leave_out(stations)["qualified"] == 7
    assert validation.leave_out(stations[:6])["qualified"] == 0
