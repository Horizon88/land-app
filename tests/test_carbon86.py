import sys, re
import pytest

sys.path.insert(0, "scripts")
from check_snowrecon_story import safe
import snowrecon_carbon86 as a
from snowrecon_carbon86 import read, OUT, DOC, LOTS, PAIR, base


def test_no_public_instrument():
    d = read(OUT / "classes.json")
    assert d["program"] == "unknown" and d["template"] is None
    assert d["nced"]["pubaccess"] == "XA" and d["nced"]["duration"] == "PERM"
    assert {(x["Des_Tp"], x["GAP_Sts"], x["Pub_Access"]) for x in d["pad"]} == {
        ("CONE", "2", "XA"),
        ("CONE", "2", "UK"),
    }
    terms = read(OUT / "terms.json")
    assert terms["definition"] == "XA = Closed. Closed to public access."
    assert terms["instrument_required"] and not terms["sent"] and len(terms["questions"]) == 4
    for item in terms["questions"].values():
        assert item == dict(
            result="unknown",
            recorded_deed="not_available_public",
            template_terms="none",
            holder_summary="unknown",
        )
    text = (DOC / "carbon-19820210000500.md").read_text()
    assert text.startswith("# terrain clears; review: easement terms pending (template: none)")
    assert not re.search("lead|pass", text, re.I)
    assert "draft only, unsent" in text and text.count("not_available_public | none | unknown") == 4
    assert "A template would describe program requirements only" in text


def test_public_requests_and_privacy():
    meter = read(OUT / "meter.json")
    log = meter["requests"]
    assert sum(r["bytes"] for r in log) == meter["bytes"] <= 2**31
    assert min(min(r["before"], r["after"]) for r in log) == meter["minimum_free"] >= 5 * 2**30
    assert [r["http"] for r in log if r["key"] == "sos"] == [503]
    for r in log:
        assert r["method"] == "GET"
        if r["key"].startswith("holder "):
            assert r["url"] is None
        else:
            assert r["url"].startswith("https://")
            assert not re.search(r"login|signup|token=|payment|nrcs|checkout", r["url"], re.I)
    assert len(meter["tiles"]) == 9
    for t in meter["tiles"]:
        assert t["verified"] == t["native"]
        assert sum(r["bytes"] for r in log if r["url"] == t["url"]) == t["bytes"] + 1
    for path in OUT.glob("*.json"):
        safe(read(path))
        assert not re.search(
            r'"(?:name|esmthldr|holder|ownername\d*|mailaddres|address|zip|ein|grantee|bookpage|unique_id|registry_id)"\s*:',
            path.read_text(),
            re.I,
        )


def test_both_layouts():
    d = read(OUT / "screen.json")
    assert d["county_complete"] and d["county_same_record"] and d["same_tuple"]
    assert d["status"] == "unresolved" and not d["official_clearance"]
    assert d["codes"] == dict(ski_or_club=41, non_club_exempt=5237)
    assert len(d["areas"]) == 7 and sum(x["lines"] for x in d["areas"]) == 109
    assert sum(x["snowy_range"] for x in d["areas"]) == 1
    assert not any(
        s["both"] or "error" in s or x["county_matches"] for x in d["areas"] for s in x["sources"]
    )
    access = read(OUT / "access.json")
    assert len(access["reports"]) == 4
    assert sum("Seasonal Closure" in v for v in access["reports"].values()) == 2
    for r in d["lots"].values():
        assert not any(
            r[k]
            for k in [
                "irs",
                "operating_match",
                "county_operating_match",
                "positive_improvement",
                "absolute",
                "relative_flag",
                "building_m2",
            ]
        )
        assert r["zoning"] == ["RAM"]
    for k in (LOTS[0], PAIR):
        assert read(OUT / "sale.json")[k]["sale"] == "unknown"
        assert access["travel_km"][k] == read(DOC / "cards.json")[k]["getting_there_km"]
    road = read(OUT / "road.json")
    assert sum(s["length_m"] for s in road["chain"]) == pytest.approx(road["length_m"])
    assert road["agency_m"]["SLB"] == 312.7524492248758


def test_survey():
    d = read(OUT / "holds.json")
    assert len(d["checks"]) == 9 and len(d["layouts"]) == 12
    assert set(d["layouts"]) == {
        k for k, v in read(base.OUT / "land.json")["layouts"].items() if v["status"] == "boundary review"
    }
    for lot, r in d["checks"].items():
        assert r["hold"] == any(
            a.prev.hold(layer)
            for layer in (r["state"], r["county"], {"difference": r["county_difference"]})
        )
    ctx = read(OUT / "context.json")
    native = read(OUT / "native.json")
    assert len(ctx) == 16 and len(native) == 2
    for k, r in d["layouts"].items():
        assert r["held"] == [lot for lot in k.split("+") if d["checks"][lot]["hold"]]
        assert r["drop"]["id"] == "drop-" + "+".join(i for i in k.split("+") if i not in r["held"])
        for label in ["trim", "drop"]:
            key = r[label]["id"]
            m = (ctx if key in ctx else native)[key]["measurement"]
            fit = r[label]["fit"]
            assert not m["missing"]
            assert all(m["fit"][field] == fit[field] for field in ("n", "floor_m", "r2"))
            assert m["fit"]["stations"] == [s["id"] for s in fit["stations"]]
            if key in ctx:
                assert ctx[key]["survey_only"] == (label == "trim")
                assert (
                    m["fit"]["n"] == 5 and m["fit"]["floor_m"] is None and m["status"] == "pending_floor"
                )
            else:
                assert label == "drop" and native[key]["status"] == "review"
                assert native[key]["grid"] == read(base.OUT / "native.json")[key[5:]]["grid"]
                assert m["return_m"] == 172.336669921875
    pair = read(OUT / "pair_control.json")
    assert pair["grid"] == native["drop-" + PAIR]["grid"]
    assert not native["drop-" + PAIR]["measurement"]["routes"]["cat"]["clear"]
    assert len(pair["union_parts"]) == 1 and pair["seam_removed_m2"] == 1868.1628600563267
    assert all(r["clear"] for r in pair["measurement"]["routes"].values())
    assert pair["measurement"]["days"] == 9.723814224345665


@pytest.mark.parametrize(
    "fixture",
    [
        "16-014-0002",
        "UT-WEBER-230120211--231280034",
        "Powder Mountain",
        "RP38N14E270010A",
        "25042620101010000",
        "Yellowstone Club",
    ],
)
def test_excluded_stay_last(fixture):
    # Replay the adjudicated exclusion class, without importing private matching inputs.
    controls = read(OUT / "controls.json")
    assert controls == read(a.prev.OUT / "controls.json")
    sg, yc = controls["ranking"]
    assert yc["land"] == base.gate.EXCLUDED
    reason = "inside" if fixture == "Yellowstone Club" else "affiliated"
    land = base.gate.land_status(**{reason: True})
    assert land == yc["land"]
    excluded = dict(fixture=fixture, land=land, rank_m=controls["inputs"]["return_15_25_m"])
    assert sorted([excluded, sg], key=base.gate.sort_key) == [sg, excluded]
