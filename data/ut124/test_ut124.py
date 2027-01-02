from decision124 import *
from fit124 import fit
from report124 import sites, build, page, targets, OUT
from check_snowrecon_story import safe


def test_controls():
    for name in ("calibration", "controls"):
        assert (m.D / (name + ".json")).read_bytes() == (
            m.D.parent / "ut123" / (name + ".json")
        ).read_bytes()
    assert m.load("calibration")["hashes"] == 70


def test_floors():
    lots = m.load("lots")
    floors = m.load("floors")
    assert set(floors) == set(iron["layouts"])
    for k, a in floors.items():
        g = f.sh.union_all(
            [f.sh.geometry.shape(lots[i]["geometry"]) for i in k.split("+")]
        )
        assert json.loads(json.dumps(fit(g))) == a["raw"]
        assert a["fit"]["floor_m"] == 2914.5051582308542 and a["fit"]["n"] == 13
        assert a["margin_m"] == 57.71627731602075
        assert a["short_m"] == 0.818603515625
        if ids[1] in k:
            assert a["role"] == "centroid_only" and a["route_m"][ids[1]] == [0, 0]
            assert a["fit"] == floors[k.replace("+" + ids[1], "")]["fit"]


def test_review():
    t = dict(n=6, floor_m=3000)
    assert hold("ownership_unverified", "clear", t, 3100) == "ownership_unverified"
    assert hold("same_block_verified", "clear", t, 2999) == "no qualifying start"
    assert (
        hold("same_block_verified", "clear", dict(t, n=5), 3100)
        == "no qualifying start"
    )
    a = m.load("originals")
    assert [v["label"] for v in a.values()] == ["ownership_unverified"] * 2 + [
        EXCLUDED
    ] * 2
    assert all((ids[-1] in k) == (x["label"] == EXCLUDED) for k, x in a.items())
    assert len({m.load("ownership")["lots"][i]["block"] for i in ids}) == 3
    assert (
        sum(
            x["inside_m2"] > 0 and x["full_zip"]
            for x in m.load("mail-check")["comparisons"]
        )
        == 11
    )
    assert (
        m.load("adams")["same_tuple"]
        and m.load("rule10")["Adams"]["result"] == "unresolved"
    )


def test_native():
    assert m.load("union")["missing"] == 0
    rows = m.load("results")
    assert len(rows) == 8 and len(m.load("blocks")) == 14
    assert (
        len(
            [
                q
                for q in m.load("extensions")[ids[0]]
                if q["edge_m"] and q["comparison"] == "same"
            ]
        )
        == 3
    )
    for k, r in rows.items():
        assert not r["grid"]["missing"] and r["endpoints"]["supported"] is None
        assert m.load("blocks")[k]["label"] == "discretion · 0.827 m short · Rule 10 unresolved"
        assert not m.load("blocks")[k]["lead"]
        assert build().count("discretion · 0.827 m short · Rule 10 unresolved") == 8
        assert r["endpoints"]["longest"]["return_m"] == 149.173095703125
        assert m.load("roles")[k]["guarded"]["n"] == 13
    assert not any(x["measured"] for k, x in m.load("blocks").items() if k not in rows)


def test_meter():
    d = m.load("disk")
    assert d["bytes"] == sum(x["bytes"] for x in d["requests"]) < 2**30
    assert min(x["free_kib"] for x in d["requests"]) >= 6 * 2**20
    assert d["cleanup"][-1]["stage"] == "end"
    for j, x in enumerate(d["requests"]):
        assert "retry_after" in x
        if x["status"] in [429, 503, 401, 403, 499]:
            assert not any(y["host"] == x["host"] for y in d["requests"][j + 1 :])
    for a in m.load("tiles"):
        assert (
            a["start"]["utc"]
            <= a["fetched"]["utc"]
            <= a["used"]["utc"]
            <= a["deleted"]["utc"]
        )


def test_publish():
    for p in m.D.glob("*.json"):
        safe(m.load(p.stem))
    assert m.load("sites") == json.loads(json.dumps(sites()))
    assert read(OUT / "reports.json")["us-ut124"] == "us-ut124"
    assert read(OUT / "us-ut124.json") == list(dict(targets()).values())
    assert build() == page.read_text() and build().count(">Open on map</a>") == 20
    assert all(EXCLUDED in a for a in build().split("<article ")[-2:])


def test_full_postal_and_extensions():
    postal = m.load("postal")
    assert all(not postal[i] for i in ids[-2:])
    for r in m.load("layouts"):
        assert all(postal[i] for i in r["lots"])
    assert all(
        all(role == "centroid_only" for role in a["roles"].values())
        for a in m.load("roles").values()
    )
    assert all(len(x) == 7 for x in m.load("travel").values())
