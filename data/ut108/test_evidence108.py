import json, re, math, sys
from pathlib import Path
from check_snowrecon_story import safe

D = Path(__file__).parent
sys.path.insert(0, str(D.parent / "ut101"))
from gate101 import outcome


def get(k):
    return json.loads((D / (k + ".json")).read_text())


def test_distinct_gaps():
    d = get("review")
    assert d["native"]["inputs"]["road_m"] == 0
    assert d["native"]["inputs"]["return_15_25_m"] == 189.287109375
    assert get("route")["native_grid_identical"]
    assert get("endpoints")["reachable"] == 0
    assert get("endpoints")["qualified"] == 1475
    assert math.isclose(get("endpoints")["longest"]["road_m"], d["endpoint_m"])
    w = get("winter")
    assert (
        w["legal"] == "unknown"
        and w["segments"][0]["length_m"] == d["endpoint_m"] > 1000
    )
    for i, s in enumerate(w["segments"]):
        assert math.isclose(
            sum(r["length_m"] for r in w["crossings"] if r["segment"] == i),
            s["length_m"],
        )
    assert len(d["travel"]) == 7
    assert d["controls"] == get("../id105/diff")["controls"]
    assert (
        get("title")["title"]["sales"]["hits"] == 1
        and max(r["pct"] for r in get("title")["ce"].values()) == 0
    )


def test_control():
    d = get("review")
    assert not d["claims"] and not d["candidate"] and d["rule10"] == "unresolved"
    assert d["excluded"] == get("../ut101/review")["excluded"]
    assert get("summit")["same_complete"] and not get("summit")["irs_hits"]
    assert len(get("../ut101/comparisons")) == 24
    assert d["lots"]["CD-729"]["flags"]["building"] == "conflicting"
    assert d["lots"]["CD-739"]["flags"]["high_assessed_value"]
    assert all(
        not r["recorded_subdivision"] and not r["resort_link"]
        for r in d["lots"].values()
    )
    for plat in (True, False):
        for linked in (True, False):
            assert (outcome([], plat, linked, agent=True) == "unresolved") == (
                not (plat and linked)
            )
    for k in ("SOS", "EDGAR", "Recorder"):
        assert get("sources")[k]["status"].startswith("not_checked")
    assert all(
        m["count"] and min(m["distance_m"].values()) > 5 for m in d["maps"].values()
    )


def test_nv():
    nv = get("nv")["rows"]
    assert set(nv) == {
        k
        for k, v in get("../snowrecon_us_wy103/strip").items()
        if v.get("reason") == "edge of source envelope"
    }
    assert len(nv) == 11 and all(r["trim"] == ["pad", "sma"] for r in nv.values())
    for c in ["Lemhi", "Butte"]:
        assert get("gaps")["regions"][c]["state_count"] == 0


def test_privacy():
    def unique(items):
        assert len(dict(items)) == len(items)
        return dict(items)

    for f in D.glob("*.json"):
        safe(json.loads(f.read_text(), object_pairs_hook=unique))
        assert not re.search(
            r'"(?:owner|address|serial|postal|full_name|agent|email|registry|zip)"\s*:',
            f.read_text(),
            re.I,
        )
    a = get("disk")
    assert len(a["before"]) == len(a["root"]) == a["checks"]
    assert min(map(int, a["before"])) >= 6 * 2**20 and a["acquired_bytes"] < 2**30
