from pathlib import Path
import sys
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import snowrecon_honshu_cardlots as c


@pytest.fixture(scope="module")
def data():
    return c.inputs.cached_payload(c.OUT)


def test_no_footprint_presented_as_plot(data):
    c.check(data)
    cards = data["cards"]
    original = {
        r["snowrecon_id"]: r
        for r in c.read("data/snowrecon_decks.json")["cards"]
        if r["deck"] == "honshu"
    }
    assert cards.keys() == original.keys()
    for pid, r in cards.items():
        if original[pid]["t"] == "OSM footprint, not a parcel" or r["shares"]["numbered"] < 0.99:
            assert r["label"].startswith("Search area") and "not a plot" in r["label"]
        assert sum(r["shares"].values()) == pytest.approx(1, abs=1e-7)
    assert "44.06%" in cards["HON-033"]["label"]
    assert sum(not r["lots"] for r in cards.values()) == 21
    order = c.read(c.inputs.HONSHU_ORDER)["cards"]
    assert order["HON-010"]["order"] == 37
    assert order["HON-020"]["operating_resort"]["status"] == "operating"


def test_counts_and_identity(data):
    expected = {
        1: (416, 523),
        2: (153, 260),
        3: (15, 56),
        5: (5, 17),
        9: (2, 18),
        10: (1, 1),
        11: (20, 44),
        16: (1, 5),
        18: (4, 14),
        20: (43, 116),
        24: (109, 146),
        26: (1, 5),
        29: (24, 31),
        33: (20, 56),
        34: (53, 66),
    }
    for n, pair in expected.items():
        lots = data["cards"][f"HON-{n:03}"]["lots"]
        assert (sum(lot["outline"] for lot in lots), len(lots)) == pair
    for pid in c.read(c.FIXTURE):
        t = data["cards"][pid]["terrain"]
        assert t["above30_m2"] >= 0 and t["above30_run_m"] >= 0


def test_display_only_and_privacy(data):
    assert all(not r["amx"] and "tier" not in r and "registry" not in r for r in data["cards"].values())
    card = data["cards"]["HON-003"]
    for key in ["owner", "amx_id"]:
        card["lots"][0][key] = "injected"
        try:
            with pytest.raises(ValueError):
                c.check(data)
        finally:
            del card["lots"][0][key]
    d = data["nishiwaga"]
    assert len(d["rows"]) == 788 and d["additional"] == 6852 and d["stop"] == "screened"
    assert d["remaining"] == 0 and sum(d["stops"].values()) == 788


def test_xml_replay_differences(data):
    cards = data["cards"]
    assert {k for k, v in cards.items() if not v["xml"]} == {"HON-007", "HON-018"}
    expected = {
        "HON-003": (45, "鳥海町猿倉字奥山前", "12-3 5-2 5-20 5-3 5-4 8-24 8-25 8-26 8-27 8-28 8-29"),
        "HON-005": (16, "安比高原", "117-35"),
        "HON-009": (
            7,
            "安曇",
            "4307-19 4307-20 4307-21 4307-22 4307-23 4307-27 4307-28 4307-30 4307-31 4307-6 4307-7",
        ),
    }
    assert {k for k, v in cards.items() if v["previous"] != len(v["lots"])} == set(expected)
    for pid, (before, place, nums) in expected.items():
        card = cards[pid]
        assert card["previous"] == before
        extra = card["lots"][before:]
        assert [(l["所在"], l["地番"]) for l in extra] == [(place, n) for n in nums.split()]
        features = c.read(c.OVERLAY / (pid + ".geojson"))["features"]
        direct = [c.shape(f) for f, l in zip(features, card["lots"]) if l["outline"]]
        window = c.old_window(c.swarm.CODES[pid])
        for lot, f in zip(extra, features[before:]):
            g = c.shape(f)
            assert not lot["outline"] and g.disjoint(window)
            assert lot["area_m2"] == pytest.approx(c.metres(g).area)
            shared = sum(c.metres(g.boundary.intersection(x.boundary)).length for x in direct)
            assert shared > 0 and lot["shared_edge_m"] == pytest.approx(shared)
