from lane126 import connector, fallback, load, m, read, Path
from report126 import build, page, sites, targets, OUT
from check_snowrecon_story import safe


def test_compare():
    assert (m.D / "calibration.json").read_bytes() == Path(
        "data/ut124/calibration.json"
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


def test_endpoint():
    x = connector()
    assert x == load("iron") and x["result"] == "none"
    assert len(x["lots"]) == 6 and x["endpoint_gap_m"] == 156.27159620750564
    assert abs(x["outside_m"] + x["inside_m"] - x["road_m"]) < 1e-8
    assert x["right"] == x["winter"] == "unknown"
    rows = read("data/ut125/evaluation.json")
    assert len(rows) == 14 and all(
        abs(r["outside_m"] - x["outside_m"]) < 1e-6 for r in rows.values()
    )


def test_timeout_no_label():
    row = fallback()
    assert row == load("wasatch") and row["ownership"] == "ownership_unverified"
    assert row["label"] is None and not row["lead"] and not row["layouts"]
    assert not row["native_tiles"] and not row["replayed"]
    disk = load("disk")
    (r,) = disk["requests"]
    assert r["status"] == "network error" and r["bytes"] == disk["bytes"] == 0
    assert r["free_kib"] >= 6 * 2**20 and disk["cleanup"][-1]["stage"] == "end"


def test_publication():
    for p in m.D.glob("*.json"):
        safe(load(p.stem))
    assert load("sites") == sites()
    assert read(OUT / "reports.json")["us-ut126"] == "us-ut126"
    assert read(OUT / "us-ut126.json") == list(dict(targets()).values())
    assert page.read_text() == build() and build().count(">Open on map</a>") == 2
    assert "Earlier 1 m return 149.646240234375 m" in build()
