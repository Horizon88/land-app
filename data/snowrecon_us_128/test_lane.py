"""Offline checks for the two dated reviews."""

import json
import sys
from collections import Counter
from pathlib import Path

D = Path(__file__).resolve().parent
DOC = D.parents[1] / "docs"
US = DOC / "snowrecon_us"
sys.path.insert(0, str(D))
sys.path.insert(0, str(DOC.parent / "scripts"))
from check_snowrecon_story import safe
from decision import disposition, eligible


def get(name, folder=D):
    return json.loads((folder / (name + ".json")).read_bytes())


def test_rights():
    x = get("baker")
    p = get("report-ready/baker-186/evidence", US)
    assert (
        p["road_review"] == x
        and p["outcome"] == x["outcome"] == "report_ready_with_stated_unknowns"
    )
    assert x["ormap"]["error"] == 403 and x["ormap"]["utc"]
    sections = x["ormap"]["sections"]
    assert len(sections) == 15 and all(
        s["notation"] == s["title"] == "unknown" for s in sections.values()
    )
    assert {i for s in sections.values() for i in s["lots"]} == set(
        p["options"][0]["id"].split("-")
    )
    chain = x["segments"]
    assert len(chain) == 12 and chain[0]["from_m"] == chain[1]["from_m"] == 0
    assert all(a["to_m"] == b["from_m"] for a, b in zip(chain[1:], chain[2:]))
    assert Counter(s["jurisdiction"] for s in chain) == {
        "federal": 4,
        "county": 3,
        "unknown": 5,
    }
    assert all(
        not v["public_right_found"] and v["winter"] == v["mvum"] == "unknown"
        for v in chain
    )
    assert x["unit"]["UNIT"] == "5301" and "401" in x["glo"]


def test_coverage():
    d = get("bottoms")
    rows = d["ranked"]
    assert (
        len(rows) == 259
        and len(rows) + d["blocked"]["count"]
        == d["unselected"]
        == d["distinct"] - 40
        == 1332
    )
    assert len({tuple(r["bottom"]) for r in rows}) == len(rows)
    assert [r["rank"] for r in rows] == list(range(1, 260))
    assert all(
        r["median_estimate_m"] >= s["median_estimate_m"] for r, s in zip(rows, rows[1:])
    )
    assert sum("layouts" in r for r in rows) == 27
    assert all(r.get("layouts") or r["upper_margin_m"] < 0 for r in rows)
    assert Counter(x["replay"] for x in get("covered").values()) == {
        651: 1,
        691: 1,
        700: 17,
    }
    assert all(not x["bottom_ranks"] for x in get("covered").values())
    assert "A021-202" in get("excluded")
    b = get("blocks")
    assert len(b) == 99 and "Bannock-9015+Bannock-9477" not in b
    assert {k for k, r in b.items() if r["status"] == "native review"} == set(
        get("native")
    )
    for r in b.values():
        if r.get("n") == 5:
            assert r["status"] == "floor_near_miss" and r["sixth_km"] > 60
        if r["status"] in ["ownership_unverified", "empty or multipart"]:
            assert "n" not in r
        if "floor_m" in r:
            assert min(r["roles"].values()) > 0 and r["n"] >= 6
        if "centroid_only" in r["status"]:
            assert "floor_m" not in r
    assert len(get("neighbors")["Bear Lake-5702"]) == 13
    assert b["Bear Lake-2142+Bear Lake-5702"]["roles"]["Bear Lake-2142"] == 0


def test_native():
    rows = get("native")
    for k, r in rows.items():
        m = r["measurement"]
        assert not r["grid"]["missing"] and m["sha256"] == r["grid"]["sha256"]
        assert m["fit"]["floor_m"] == get("blocks")[k]["floor_m"]
        assert all(r["route"]["clear"].values()) and len(r["travel"]) == 7
        assert m["longest"]["drop_m"] != get("blocks")[k]["return_estimate_m"]
    car = rows["Caribou-3659"]["measurement"]
    assert (
        car["longest"]["drop_m"] == 124.4189453125
        and car["inside"]["drop_m"] == 48.631591796875
    )
    b = rows["Bear Lake-5702"]
    a = b["measurement"]["best"]
    f = b["measurement"]["fit"]["floor_m"]
    assert eligible(a, f) and not eligible(dict(a, start_m=f - 0.01), f)
    assert a["drop_m"] == 185.268798828125 and a["road_m"] == 75.39362443231177
    assert (
        b["components"][0]["endpoints"] == 467
        and b["terrain"]["days"] == 3.0431896959796303
    )
    assert (
        b["route"]["exposure"]["area_m2"] == 132
        and b["terrain"]["vertical_m"] == 152.37787785793898
    )
    d = get("ends128/review", US)
    assert (
        d["evidence"] == get("review")
        and disposition(d["evidence"]) == d["resort_or_club"] == "unresolved"
    )
    assert (
        disposition(dict(d["evidence"], operating_match=True))
        == "not a lead: resort or club land"
    )
    assert set(d["unknowns"].values()) == {"unknown"}
    assert get("prepared_peaks")["Bear Lake-5702"]["photo"] == "unknown"


def test_publication():
    assert (
        get("control") == get("control", D.parent / "s2p90")
        and get("control")["hashes"] == 70
    )
    for p in [D, US / "ends128"]:
        for file in p.glob("*.json"):
            safe(json.loads(file.read_bytes()))
    for t in get("native-tiles") + get("terrain"):
        marks = [t[k] for k in ["before", "fetched", "used", "deleted"]]
        assert (
            marks == sorted(marks, key=lambda x: x["utc"])
            and min(x["free"] for x in marks) > 6 * 2**30
        )
    nav = DOC / "dossiers"
    assert get("reports", nav)["us-ends128"] == "us-ends128"
    html = (US / "ends128/index.html").read_text()
    for r in get("us-ends128", nav):
        key = "D-us-ends128-" + r["id"]
        assert get("targets", nav)["parcels"][key] == ["dossier-us-ends128", key]
        assert "?plot=" + key + "#snowrecon-dossier-us-ends128" in html
