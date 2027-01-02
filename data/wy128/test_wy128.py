from lane128 import load, m, read, Path
from report128 import build, page, targets, OUT
from check_snowrecon_story import safe


def test_compare():
    assert (m.D / "calibration.json").read_bytes() == Path(
        "data/ut127/calibration.json"
    ).read_bytes()
    assert load("calibration")["hashes"] == 70
    controls = load("controls")["rows"]
    sg = controls["40111705101010000+40111707101010000+40111708101010000"]
    assert sg["role"] == "centroid_only" and sg["selected_west_m"] == [0, 0]
    assert (sg["floor_m"], sg["return_m"], sg["vertical_m"]) == (
        2236.420707153126,
        482.558837890625,
        804.4054647218741,
    )
    assert all(
        r["role"] == "centroid_only" and r["floor_m"] is None
        for k, r in controls.items()
        if k.startswith("180496")
    )


from collections import Counter


def test_roads_are_not_rights():
    c = load("carbon")
    assert (
        c["outcome"] == "report_ready_with_stated_unknowns"
        and c["terms"] == "terms_unknown"
    )
    rows = c["segments"]
    assert len(rows) == 7 and rows[0]["length_m"] == 213.84014163389713
    assert c["county_direct_m"] == 4986.568890823059
    assert c["earlier_distinct_approach"]["agency_m"]["SLB"] == 312.7524492248758
    assert c["labels"]["countyLines"] == "County Road"
    for r in rows:
        assert r["status"] == r["winter"] == r["jurisdiction"] == "unknown"
        assert r["layers"]["stateSurface"]["overlap_m"] == 0
        assert r["layers"]["cases"]["distance_m"] > 0


def test_inventory():
    ends = load("ends")
    assert Counter(r["region"] for r in ends.values()) == {
        "Absaroka": 6,
        "Wyoming and Salt River": 13,
    }
    batch = load("batch")
    assert len(batch) == 16 and sum(len(r["lots"]) for r in batch) == 23
    roots = {i for r in batch for i in r["lots"]} | {
        i for r in ends.values() for i in r["lots"]
    }
    assert roots == set(load("neighbors"))
    assert all("+".join(sorted(r["lots"])) in load("layouts") for r in batch)
    assert len(load("cuts")) == 47
    layouts = load("layouts")
    coarse = load("coarse")
    assert len(coarse) == 50 and set(coarse) == {
        k for k, r in layouts.items() if r["status"] == "qualified"
    }
    for k, r in layouts.items():
        assert not r["measured"]
        if r["status"] == "component review":
            assert "pre" not in r
        if k in coarse:
            assert r["pre"]["n"] >= 6
        if r.get("pre", {}).get("n") == 5:
            assert r["pre"]["sixth_km"] > 60 and k not in coarse
    selected = load("selection")
    assert len(selected) == 14
    native = load("native")
    assert len(native) == 12 and set(native) == {
        k for k, r in selected.items() if r["status"] == "native"
    }
    for k, r in native.items():
        assert min(selected[k]["lengths_m"].values()) > 0 and not r["lead"]
        if r["status"] != "measured":
            continue
        assert not r["grid"]["missing"] and all(
            w["identical"] for w in r["grid"]["windows"]
        )
        assert not r["stops"]["above_within"]
        assert all(s["margin_m"] < 0 for s in r["stops"]["near"])
    a = native["27191910001300"]["stops"]
    assert a["longest_m"] > 150 and a["within"] and len(a["near"]) == 38


def test_meter():
    d = load("disk")
    assert d["cleanup"][-1]["stage"] == "end"
    assert d["bytes"] == sum(x["bytes"] for x in d["requests"]) < 2**30
    assert all(x["free_kib"] >= 6 * 2**20 for x in d["requests"])
    tiles = load("tiles")
    for r in list(load("native").values()) + list(load("prior_attempt").values()):
        tiles.extend(r.get("tiles", []) + r.get("verification_tiles", []))
    for t in tiles:
        if t.get("error"):
            assert t["deleted"] and "used" not in t
        elif t.get("aborted"):
            assert t["absent_at"]
        else:
            assert t["fetched"]["utc"] <= t["used"]["utc"] <= t["deleted"]["utc"]


def test_publication():
    for p in m.D.glob("*.json"):
        safe(load(p.stem))
    assert read(OUT / "reports.json")["us-wy128"] == "us-wy128"
    assert read(OUT / "us-wy128.json") == list(dict(targets()).values())
    assert page.read_text() == build() and build().count(">Open on map</a>") == 48
