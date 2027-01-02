from lane127 import load, m, read, Path
from report127 import build, page, sites, targets, OUT
from check_snowrecon_story import safe


def test_compare():
    assert (m.D / "calibration.json").read_bytes() == Path(
        "data/ut126/calibration.json"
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


from residue127 import single, sh
from sources127 import outcome
from collections import Counter


def test_source_stop():
    d = load("wasatch")
    assert d == outcome() and d["status"] == "ownership_unverified"
    assert d["label"] is None and not d["lead"] and d["reopen_if"]
    assert d["parcel_requests"] == 0 and d["sources_exhausted"]


def test_block_guard():
    assert single(sh.MultiPolygon([sh.box(0, 0, 1, 1), sh.box(2, 0, 3, 1)])) == dict(
        status="component review"
    )
    ends = load("ends")
    assert Counter(x["range"] for x in ends.values()) == {"Front": 146, "Castles": 32}
    blocks = load("blocks")
    assert len(blocks) == 58
    reserved = {
        i
        for e in ends.values()
        if e["range"] == "Front" and e["rank"] in (78, 176)
        for i in e["crossed_m"]
    }
    rings = load("neighbors")
    layouts = load("layouts")
    assert len(layouts) == 12
    counts = Counter()
    for key, row in layouts.items():
        b = blocks[row["block"]]
        assert b["status"] == "selected" and b["complete"]
        assert not row["measured"] and not row["lead"] and row["label"] is None
        assert row["right"] == "unknown" and len(load("travel")[key]) == 7
        base = row["block"].split("+")
        assert all(rings[i]["complete"] for i in base)
        assert set(b["adjacent"]) == {
            j
            for i in base
            for j, c in rings[i]["contacts"].items()
            if c["eligible"] and j not in base
        }
        assert len(row["variants"]) == 2 ** len(b["adjacent"])
        for v in row["variants"]:
            assert len(v["lots"]) <= 5 and reserved.isdisjoint(v["lots"])
            assert v["parts"] == 1 and v["outside_m"] == 0
            assert v["governing"] == b["pre"] and v["pre"]["floor_m"] is None
            assert v["pre"]["sixth_km"] > 60 and all(v["roles"].values())
            counts[v["pre"]["n"]] += 1
    assert counts == {4: 6, 5: 29}


def test_meter():
    d = load("disk")
    assert d["cleanup"][-1]["stage"] == "end"
    assert d["bytes"] == sum(x["bytes"] for x in d["requests"]) < 2**30
    assert all(
        x["free_kib"] >= 6 * 2**20 and x["kind"] != "native" for x in d["requests"]
    )


def test_publication():
    for p in m.D.glob("*.json"):
        safe(load(p.stem))
    assert load("sites") == sites()
    assert read(OUT / "reports.json")["us-ut127"] == "us-ut127"
    assert read(OUT / "us-ut127.json") == list(dict(targets()).values())
    assert page.read_text() == build() and build().count(">Open on map</a>") == 13
