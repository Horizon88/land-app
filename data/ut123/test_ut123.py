from collections import Counter
import json
from lane123 import m, read, f
from report123 import page, build, sites, targets, OUT
from check_snowrecon_story import safe


def test_archive():
    assert m.load("prior") == dict(
        rings=dict(B04="no_untried_neighbour", B05="no_untried_neighbour"),
        uintas=781064,
        qualified=0,
    )
    for name in ("controls", "calibration"):
        assert (m.D / (name + ".json")).read_bytes() == (
            m.D.parent / "ut122" / (name + ".json")
        ).read_bytes()
    a = m.load("iron")
    assert len(a["layouts"]) == 4 and sum(k.count("+") == 1 for k in a["layouts"]) == 2
    old = read("docs/snowrecon_us/weber-capacity/UT-IRON-D-0316-0319-0000.json")
    for k in a["layouts"]:
        assert (
            old["layouts"][k]["return_m"]
            == a["drop_m"]
            == a["heights"][0] - a["heights"][1]
            == 149.181396484375
        )
    assert a["heights"][0] - old["fit"]["floor_m"] == a["margin_m"] == 57.71627731602075
    assert a["identity"] == a["brian_head"] == "unresolved"
    assert a["start"]["utc"] < a["used"]["utc"] < a["deleted"]["utc"]


def test_corners():
    a = m.load("inventory")
    assert len(a) == 438 and Counter(x["fit"]["n"] for x in a if "fit" in x) == {
        2: 352,
        3: 47,
        4: 6,
    }
    b = m.load("station-bounds")
    assert len(b) == 76 and max(x["upper_n"] for x in b) == 4
    assert Counter((x["county"], i) for x in b for i in x["lots"]) == Counter(
        (x["county"], x["lot"]) for x in a if x["gap_m"] <= 5
    )
    g = m.load("groups")
    assert len(g) == 16 and sum(len(x["ring"]) for x in g) == 46
    for v in g:
        shape = f.transform(f.grid.inv, f.sh.geometry.shape(v["geometry"]))
        assert f.n.nw.snow(shape) == v["fit"]
        assert v["fit"]["n"] < 6 and v["fit"]["floor_m"] is None
        assert (
            v["identity"] == "ownership_unverified"
            and v["rule10"]["status"] == "unresolved"
        )
        assert len(v["travel"]) == 7 and v["status"] == "insufficient stations"
    assert m.load("measurements") == []


def test_rank():
    w = m.load("windows")
    assert len({x["index"] for x in w}) == 466
    assert Counter(x["reason"] for x in w if x["status"] == "empty private input") == {
        "no state or SMA private area": 215,
        "no parcel hit": 17,
        "zero retained intersection with private layers": 6,
    }
    p = m.load("proxies")
    assert Counter(x["source"] for x in p) == {"S2": 1263, "S2-P": 17}
    assert p == sorted(p, key=lambda x: -x["median_m"])
    for g in m.load("groups"):
        assert g["proxy_median_m"] == max(
            (r["median_m"] for r in p if [g["county"], g["anchor"]] in r["hits"]),
            default=None,
        )


def test_publish():
    for p in m.D.glob("*.json"):
        safe(m.load(p.stem))
    assert m.load("sites") == json.loads(json.dumps(sites()))
    assert read(OUT / "reports.json")["us-ut123"] == "us-ut123"
    assert read(OUT / "us-ut123.json") == list(dict(targets()).values())
    assert build() == page.read_text() and build().count(">Open on map</a>") == 20
    d = m.load("disk")
    assert d["bytes"] == sum(x["bytes"] for x in d["requests"]) < 2**30
    assert (
        min(x["free_kib"] for x in d["requests"]) >= 6 * 2**20
        and d["cleanup"][-1]["stage"] == "end"
    )
