from recovery119 import fit, gates, local, wy, ut, patch, disk, read
from layouts119 import build, classify
import report119
from report114 import eligibility
from check_snowrecon_story import safe
import pytest


def test_wy_first_and_original_replay():
    w = disk.load("wy")
    u = disk.load("ut")
    assert (len(w), len(u)) == (260, 39)
    for f in w.values():
        assert 61.8 < f["stations"][5]["km"] < 62.03
        assert f["n"] == 5 and f["floor_m"] is None
    with patch.object(gates.sl, "fetch", local):
        for r in [wy["prior_near_miss"]] + wy["rows"]:
            assert fit(r["centroid"], r) == w[r["key"]]
        for r in ut:
            assert (
                fit(r["origin"][::-1], r["fit"]) == u[r["county"] + "|" + r["parcel"]]
            )


def test_extension():
    p, e = build()
    assert p == disk.load("population") and e == disk.load("extensions")
    assert len(p) == 299 and all(not r["candidate"] for r in p.values())
    assert (
        max(v["p90_m"] for k, v in p.items() if k.startswith("UT|"))
        == 44.33742990320957
    )
    assert len(e) == 4 and sum(v["status"] == "no_layout" for v in e.values()) == 3
    k = "WY|41171510003100"
    a = e[k]
    assert a["status"] == "centroid_only" and a["edge_m"] == 184.61670663619242
    assert (
        a["before"] == p[k]["station_fit"]
        and a["after"] == p[a["extended"]]["station_fit"]
    )
    assert a["before"]["stations"][5]["km"] > a["after"]["stations"][5]["km"] > 60
    assert (
        a["best_return_m"]
        == a["combined"]["return_m"]
        == a["original"]["return_m"]
        == 95.8763427734375
    )
    assert all("native" not in r for r in p.values() if not r["kept"])
    assert eligibility(-0.01, {"return": 1}, "unresolved", True) == "floor failure"
    assert disk.load("calibration") == read("data/ut117/calibration.json")
    assert disk.load("calibration")["hashes"] == 70


def test_role_required():
    edge = dict(same=True, edge_m=1)
    f = dict(n=6, r2=0.4, floor_m=2000)
    old = dict(return_m=150)
    new = dict(return_m=151)
    assert classify(edge, old, old, f) == ("centroid_only", [])
    assert classify(edge, old, new, f) == ("floor_via_extension", ["return_lot"])
    for bad in [dict(edge, same=False), dict(edge, edge_m=0)]:
        assert classify(bad, old, new, f)[0] == "no_layout"
    for bad in [dict(f, n=5), dict(f, r2=0.399), dict(f, floor_m=None)]:
        assert classify(edge, old, new, bad)[0] == "floor_near_miss"


def test_privacy_and_targets():
    for p in disk.D.glob("*.json"):
        safe(disk.load(p.stem))
    assert report119.build() == report119.page.read_text()
    a = read("docs/dossiers/us-ut119.json")
    assert a == list(dict(report119.targets()).values())
    assert len({r["id"] for r in a}) == 299
    assert read("docs/dossiers/reports.json")["us-ut119"] == "us-ut119"
    for row, r in zip(a, disk.load("population").values()):
        assert row["geometry"]["coordinates"] == r["station_fit"]["centroid"][::-1]


def test_cache_and_guard(tmp_path):
    c = disk.load("coverage")
    assert {
        k for k, v in c.items() if not v["in_d74"] and v["raw_cached_m2"] is None
    } == {"160010004", "170910027"}
    assert c["160040001"]["raw_cached_m2"] < c["160040001"]["prior_retained_m2"]
    log = disk.load("disk")
    assert not log["requests"] and not log["bytes"]
    assert all(
        r[x]["free_kib"] >= 5 * 1024**2
        for r in log["cleanup"]
        for x in ("before", "after")
    )
    with pytest.raises(ValueError):
        disk.validate(tmp_path, [])
    (tmp_path / disk.marker).touch()
    with pytest.raises(ValueError):
        disk.validate(tmp_path, [tmp_path])
