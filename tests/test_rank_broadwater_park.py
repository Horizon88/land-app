from pathlib import Path
import sys
from unittest.mock import patch

with patch.object(
    sys, "path", [str(Path(__file__).resolve().parents[1] / "scripts"), *sys.path]
):
    import snowrecon_rank_broadwater_park as m
    from check_snowrecon_story import safe


def data():
    return m.read(m.OUT / "comparison.json")


def test_selection():
    r = m.read(m.OUT / "ranking.json")
    assert r["sha"] == "b9b95575b187de49da99604a61e1e814f9c156b5"
    assert [(s["rank"], s["score"]) for s in r["sites"]] == [
        (7, 60.4),
        (8, 59.7),
        (9, 59.2),
        (24, 57.6),
    ]
    assert all(str(s["rank"]) not in r["excluded"] for s in r["sites"])
    assert [s["id"] for s in r["sites"]] == [s["id"] for s in data()["sites"]]


def test_exact_reuse():
    old = m.read(m.n.OUT / "layouts.json")
    bw = m.read(m.b.OUT / "comparison.json")
    seen = set()
    for site in data()["sites"]:
        assert site["parent"] == m.n.key(site["lots"])
        assert site["best"] == m.choose(site["layouts"], site["parent"])
        for k, r in site["layouts"].items():
            assert len(k.split("+")) <= 5
            f = old[k]["fits"][str(site["floor_m"])]
            assert f["status"] == "measured"
            assert m.figures(r) == m.figures(f) and r["gates"] == f["gates"]
            if k in bw["layouts"] and bw["layouts"][k]["status"] == "measured":
                assert m.figures(r["common_window_466"]) == m.figures(bw["layouts"][k])
                seen.add(k)
        assert site["best"] == site["published_pair"]["snowrecon_id"][3:].replace(
            "-", "+"
        )
        for k in (site["parent"], site["best"]):
            assert site["layouts"][k]["published_exposure"]["status"] == "computed"
    assert "43169519101010000" in seen
    assert "49025807301010000+49025808401010000+49025809301010000" in m.read(
        m.OUT / "park-variants.json"
    )


def test_edges_and_no_erasure():
    p = m.sh.box(0, 0, 100, 100)
    assert not m.contact(p, m.sh.box(100, 100, 200, 200))["connected"]
    strip = m.contact(p, m.sh.box(96, 0, 196, 100))
    assert strip["connected"] and 0 < strip["depth_m"] <= 5
    rows = data()["sites"]
    assert [len(r["layouts"]) for r in rows] == [31, 8, 17, 8]
    for r in rows:
        for lot, entries in m.dd(r)["table"].items():
            for item in entries:
                assert lot in r["ledger"][item["lot"]]["contacts"]
        high = r["layouts"][r["best"]]["high"]
        assert (
            0 <= high["distance_m"] <= 5 and high == data()["lots"][high["lot"]]["high"]
        )
        assert r["layouts"][r["best"]]["road_link"]["connected"]
        for k, row in r["layouts"].items():
            if k != r["parent"]:
                row["assessment"] = "fail"
        assert m.choose(r["layouts"], r["parent"]) == r["parent"]
    assert rows[0]["prior_return_m"] == 225.44384765625
    assert rows[0]["layouts"][rows[0]["parent"]]["return_m"] == 224.048095703125


def test_guard_and_privacy():
    d = m.read(m.OUT / "sources.json")
    assert 0 < d["reserved"] <= d["limit"] == 2**31
    assert min(d["df_free_bytes"]) >= 5 * 2**30
    assert len(d["windows"]) == 6 and all(
        v["missing"] == 0 for v in d["windows"].values()
    )
    for path in [m.CARD, *m.OUT.glob("*.json")]:
        safe(m.read(path))
    for site in data()["sites"]:
        assert site["owner_type"] == dict(
            value="private", classification="ranch_entity"
        )
        assert all(
            set(r) == {"contacts", "reason", "block"} for r in site["ledger"].values()
        )
