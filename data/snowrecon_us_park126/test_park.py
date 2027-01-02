from pathlib import Path
from unittest.mock import patch
import sys, subprocess, json, re
from pyproj import Transformer, Geod
import shapely as sh
import pytest

D = Path(__file__).parent
E = Path("docs/snowrecon_us/ends123")
page = E.parent / "report-ready/park-49025917/index.html"


def read(path):
    return json.loads(path.read_bytes())


def load(k):
    return read(D / (k + ".json"))


def test_origin_and_terrain():
    obs = load("reproduction")
    r = read(E / "layouts.json")[0]
    assert obs["reproduced"] and obs["grid"]["sha256"] == r["native"]["sweep"]["sha256"]
    assert (
        obs["pick"] == r["native"]["sweep"]["best"] and obs["terrain"] == r["terrain"]
    )
    assert obs["qualified"] == 29 and obs["stops"] == 94062
    h = obs["high"]
    x, _, _, y = obs["grid"]["bounds"]
    pt = Transformer.from_crs(obs["grid"]["epsg"], 4326, always_xy=True).transform(
        x + h["col"] + 0.5, y - h["row"] - 0.5
    )
    assert pt == pytest.approx(h["point"], abs=1e-9)
    poly = sh.geometry.shape(r["outline"])
    assert poly.geom_type == "Polygon" and poly.contains(sh.Point(pt))
    assert len(obs["travel_km"]) == 7
    assert (
        obs["fit"]["n"] >= 6 and obs["fit"]["r2"] >= 0.4 and obs["start_margin_m"] > 0
    )
    assert obs["clear"] == {"cat": True, "descent": True}
    assert obs["terrain"]["days"] > 3 and obs["terrain"]["road_m"] < 1000


def test_primary_and_controls():
    n = load("neighbors")
    assert n["primary"] == ["49025917401010000"] and not n["additions"]
    hits = list(n["directed"].values())
    assert len(hits) == 8 and sum(r["shared_m"] > 0 for r in hits) == 4
    assert all(not r["same_now"] and not r["eligible"] for r in hits)
    id = load("identity")
    assert not any(
        any(x["entity_mail"]) for x in [*id["controls"], id["clubs"], id["IRS"]]
    )
    assert all(
        x["within_25km"] == 0 and x["nearest_m"] > 25000
        for x in load("operating").values()
    )
    body = page.read_text()
    assert body.count("report_ready_with_stated_unknowns") == 1 and not re.search(
        r"lead", body, re.I
    )
    assert "Open on map" in body
    assert all(v["passage"] == "no_record_found" for v in load("winter")["chain"])
    assert (
        "not maintained for winter travel"
        in load("winter")["chain"][2]["winter_service"]
    )
    assert load("diligence")["sale_status"] == "unknown"


def test_hazards_peak():
    av = load("avalanche")
    assert len(av["cells"]) == sum(x["area_m2"] for x in av["segments"]) == 500
    assert len({(c["row"], c["col"]) for c in av["cells"]}) == 500
    assert all(
        0 <= c["canopy_pct"] <= 100
        and 30 <= c["slope_deg"] <= 50
        and c["route_drop_m"] > 0
        for c in av["cells"]
    )
    peak = load("peak")
    assert peak["status"] == "unknown" and not peak["photos"]
    assert Geod(ellps="WGS84").inv(*peak["origin"]["point"], *peak["peak"]["point"])[
        2
    ] == pytest.approx(peak["peak"]["distance_m"])


def test_residue_and_privacy():
    from check_snowrecon_story import safe

    for f in [*D.glob("*.json"), D.parent / "snowrecon_us_ak126/status.json"]:
        safe(read(f))
    a = load("rank78")
    assert (
        a["capacity_before"] < 3 < a["capacity_after"]
        and min(a["short_m"], a["road_excess_m"]) > 5
    )
    v = load("front176")
    assert (
        v["urls"] == v["prior"]["products"]
        and v["valid"] == 0
        and v["missing"] == 1986326
    )
    log = list(map(json.loads, (D / "disk.jsonl").read_text().splitlines()))
    safe(log)
    assert sum(v.get("kind") == "Front176" for v in log) == 1
    assert all(v["free"] >= 6 * 2**30 for v in log if "free" in v)
    assert log[-1]["removed_bytes"] > 0 and log[-1]["after"]["free"] >= 5 * 2**30


def test_registration_union():
    path = "docs/dossiers/targets.json"
    data = read(Path(path))
    for rev in ("5d16cd2c", "192e39812"):
        prev = json.loads(subprocess.check_output(["git", "show", rev + ":" + path]))
        for group in data:
            assert prev[group].keys() <= data[group].keys()
            if group != "parcels" or rev == "192e39812":
                assert all(data[group][k] == v for k, v in prev[group].items())
    assert load("peak")["viewer"] in page.read_text()


def test_update_controls_and_restrictions():
    a = load("evidence127")
    assert a["travel_km"] == load("reproduction")["travel_km"]
    assert a["rechecked"] == ["operating.json", "identity.json", "neighbors.json"]
    assert set(a["trust_ring"]) == set(load("neighbors")["directed"])
    assert [x["count"] for x in a["exchange_envelope"] if x["id"] in (162, 163)] == [
        0,
        0,
    ]
    assert len(a["chain"]) == 9
    for v, old in zip(a["chain"], load("winter")["chain"]):
        assert v["segment"] == old["segment"] and v["length_m"] == old["length_m"]
        assert v["passage"] == "no_record_found" and v["parcel_classes_m"]
    assert a["chain"][0]["parcel_classes_m"]["ranch_entity"] == pytest.approx(
        386.126213
    )
    assert [
        i for i, v in enumerate(a["chain"]) if v["winter"] == "not_winter_maintained"
    ] == [2, 3]
    assert sum(v["row_intersection_m"] for v in a["chain"]) == pytest.approx(770.241970)
    assert not a["union"]["ROW"]["lot_m2"]
    assert any(
        x["CSE_DISP"] == "Authorized" and x["lot_m2"] > 2572200
        for x in a["withdrawals"]
    )
    ira = next(v for v in a["managed"] if v["Des_Tp"] == "IRA")
    assert ira["lot_m2"] == pytest.approx(3200.414239) and not any(
        ira["route_m"].values()
    )
    assert a["sale_pages"]["hall"]["exact_identifier_matches"] == 0
    assert "sale" in a["unknowns"]


def test_update_peak_and_hazard():
    (p,) = load("prepared_peaks")
    assert p["origin"] == load("reproduction")["high"]
    assert p["viewer"] in page.read_text() and len(p["candidates"]) == 8
    assert p["candidates"][0]["gnis"] == "806040"
    assert all(x["rise_m"] <= 0 or not x["visible"] for x in p["candidates"])
    assert p["status"] == "unknown" and p["photos"] == []
    assert p["photo_log"]["commons"]["status"] == 403
    assert p["viewer"] not in (E.parent / "peaks120/peaks.json").read_text()
    av = load("avalanche")
    for i, seg in enumerate(load("evidence127")["avalanche_segments"]):
        cells = [v for v in av["cells"] if v["segment"] == i]
        assert len(cells) == seg["area_m2"]
        for k in (
            "slope_deg",
            "aspect_deg",
            "canopy_pct",
            "entry_drop_m",
            "route_drop_m",
        ):
            values = [v[k] for v in cells]
            assert seg[k] == ([min(values), max(values)] if values else None)


def test_request_limits():
    from check_snowrecon_story import safe
    from datetime import datetime

    a = list(map(json.loads, (D / "requests127.jsonl").read_text().splitlines()))
    safe(a)
    assert sum(e["bytes"] for e in a) < 2**30
    prior = {}
    for e in a:
        assert e["free"] >= 6 * 2**30
        if e["host"] in prior:
            old = prior[e["host"]]
            assert old["status"] not in (401, 403, 499)
            assert datetime.fromisoformat(e["utc"]).timestamp() - old["end"] >= (
                120 if old["status"] == "ReadTimeout" else 10
            )
        prior[e["host"]] = e


def test_front_opr():
    from snowrecon_ak124 import controls_ok

    v = load("front127")
    assert (
        v["required_with_buffer"] == v["prior_missing"] == 1986326
        and v["opr_missing"] == 0
    )
    assert v["msl_crop_missing"] == 102 and v["required"] == v["covered"] == 1953969
    assert sum(c["common"] for c in v["controls"]) == v["covered"]
    assert len({x["id"] for x in v["controls"]}) == 4 and controls_ok(
        False, v["controls"]
    )
    assert [x["id"] for x in v["controls"] if not x["within_tolerance"]] == ["358290"]
    for c in v["controls"]:
        assert c["within_tolerance"] == (
            abs(c["return_delta_m"]) <= 0.5
            and abs(c["vertical_delta_m"]) <= 0.5
            and c["steep_unchanged"]
        )
        assert (
            c["events"]
            == c["mosaic_events"]
            == v["msl_events"]
            == v["phase6_events"]
            == ["fetched", "used", "deleted"]
        )
    s = v["stops"]
    assert s["endpoints"] == 50511 and s["qualifying"] == s["above_within"] == 0
    assert (
        s["fit"]["n"] == 6
        and v["margin_m"] == s["longest"]["start_m"] - s["fit"]["floor_m"] > 0
    )
    assert (
        v["short_m"] == 150 - s["longest"]["drop_m"] > 5
        and v["short_days"] == 3 - v["terrain"]["days"] > 0
    )
    assert v["contacts"]["complete"] and len(v["additions"]) == 2
    assert all(
        x["track10_m"] == 0 and x["role"] == "centroid_only"
        for x in v["additions"].values()
    )
