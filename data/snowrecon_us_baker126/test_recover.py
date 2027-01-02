"""Offline checks against the archived native summaries and public evidence."""

import json
import sys
from datetime import datetime
from pathlib import Path

import numpy as np
from pyproj import Geod, Transformer
from shapely.geometry import Point, shape

sys.path.insert(0, str(Path("scripts").resolve()))
from check_snowrecon_story import safe

D = Path(__file__).parent
R = Path("docs/snowrecon_us/report-ready/baker-186")
E = Path("docs/snowrecon_us/eor123")


def get(key, base=D):
    return json.loads((base / (key + ".json")).read_bytes())


def test_samples():
    assert get("control") == get("control", Path("data/s2p90"))
    h = get("high")
    assert h["equal_maxima"] == 1 and h["inside"]
    assert np.allclose(
        Transformer.from_crs(26911, 4326, always_xy=True).transform(*h["xy"]),
        h["lonlat"],
        rtol=0,
        atol=1e-8,
    )
    log = get("verification")
    assert len(log["tiles"]) == 3
    last = ""
    for t in log["tiles"]:
        for k in ("before", "fetched", "used", "deleted"):
            assert t[k]["utc"] >= last and t[k]["free"] >= 5 * 2**30
            last = t[k]["utc"]
    assert list(log["checks"]) == get("ranking", E)
    for k, c in log["checks"].items():
        native = get(k, E)
        assert (
            c["match"]
            and c["sha256"] == native["sha256"] == c["expected"]
            and c["cells"] == native["valid"]
        )
        assert get("maxima")[k] == {
            "xy": h["xy"],
            "inside": True,
            "elevation_m": native["max_m"],
        }
        assert h["elevation_m"] == native["max_m"]
        assert any(
            shape(g).contains(Point(h["lonlat"]))
            for g in get("locations", E)[k]["outlines"].values()
        )


def test_flow():
    a = np.array(get("cells"))
    assert a.shape == (1820, 12) and len(set(map(tuple, a[:, :2]))) == 1820
    assert np.allclose(a[:, 7] - a[:, 9], a[:, 10]) and (a[:, 10] > 0).all()
    assert (a[:, 7] >= a[:, 8]).all()
    assert np.all((a[:, 11] >= 0) & (a[:, 11] <= 100))
    assert max(a[:, 5]) == 49.64936447143555
    assert a[a[:, 7].argmax(), 10] == 16.914794921875
    assert get("segments") == get("evidence", R)["sourceSegments"]
    assert sum(v["area_m2"] for v in get("segments")) == 1820
    for v in get("segments"):
        z = a[(a[:, 4] >= v["start_m"]) & (a[:, 4] <= v["end_m"])]
        assert len(z) == v["area_m2"]
        for k, vals in [
            ("slope_deg", z[:, 5]),
            ("canopy_pct", z[:, 11]),
            ("source_to_entry_m", z[:, 7] - z[:, 8]),
            ("source_to_descent_m", z[:, 10]),
        ]:
            assert np.allclose(v[k], [vals.min(), vals.mean(), vals.max()])
        assert np.isclose(
            v["aspect_mean_deg"],
            np.angle(np.exp(1j * np.deg2rad(z[:, 6])).mean(), deg=True) % 360,
        )


def test_peak():
    r = get("peak", R)
    assert (
        r == get("evidence", R)["peak"] and r["stage"] == "prepared (not yet reported)"
    )
    assert r["status"] == "unknown" and not r["photos"]
    n = r["peak"]
    assert n["summit"] == "Mount Ruth" and n["gnis"] == "1126378"
    g = Geod(ellps="WGS84")
    az, _, d = g.inv(*get("high")["lonlat"], *n["point"])
    assert (d, az % 360) == (n["distance_m"], n["bearing_deg"])
    (match,) = [v for v in get("osm") if v["id"] == n["osm"]]
    assert (
        match["name"] == n["summit"] and float(match["elevation"]) == n["elevation_m"]
    )
    assert g.inv(*n["point"], *match["point"])[2] < 100
    assert d == min(
        v["distance_m"]
        for v in get("profiles")["alternatives"]
        if v["profile"]["ground_m"] > get("high")["elevation_m"]
        and v["profile"]["obstruction_m"] == 0
    )
    assert get("photo-Mount-Ruth")["Openverse"] == "unknown"


def test_rights():
    a = get("winter")
    assert (
        len(a["tiger"]) == 11
        and a["odot"]["m"] == get("evidence", R)["inventory"]["nearest_m"]
    )
    assert a["tiger"][0]["line"][0] == a["odot"]["line"][0]
    assert all(
        i["line"][-1] == j["line"][0] for i, j in zip(a["tiger"], a["tiger"][1:])
    )
    for v in [a["odot"], *a["tiger"]]:
        assert not v["public_right_found"] and v["right"] == "no_record_found"
        assert v["winter"] == v["road_of_record"] == "unknown"
        assert v["district"][0]["attributes"]["DISTRICT"] == "13"
    assert a["tiger"][-1]["maintenance"][0]["UNIT"] == "5301"
    assert get("glo")["search"]["sections"] == "28" and get("glo")["status"] == 401
    assert get("evidence", R)["outcome"] == "report_ready_with_stated_unknowns"


def test_provenance():
    for p in D.glob("*.json"):
        safe(json.loads(p.read_bytes()))
    log = get("requests")
    assert len([v for v in log if v["tag"] == "GLO corrected"]) == 1
    assert log == get("evidence", R)["followup"]["requests"]
    assert sum(v["bytes"] for v in log) < 2**30
    last = {}
    stopped = set()
    for v in log:
        host = v["host"]
        assert host not in stopped and v["free"] >= 6 * 2**30
        if v["status"] in (401, 403, 429, 499, 503):
            stopped.add(host)
        if v["span"]:
            continue
        t = datetime.fromisoformat(v["utc"])
        if host in last:
            assert (t - last[host]).total_seconds() >= 5
        last[host] = t
