"""Offline checks for the Crazies residue and its viewer destinations."""

import json, sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts"))
import shapely as sh
from report127 import D, P, read
from check_snowrecon_privacy import check_dossiers
from check_snowrecon_story import safe


def test_queue():
    assert len(read("inventory")) == 989
    assert [v["rank"] for v in read("selection") if v["reason"] == "selected"] == [
        257,
        268,
        290,
        319,
        321,
        335,
        343,
        350,
        356,
        395,
        397,
        399,
    ]
    banned = set(read("excluded"))
    assert {
        "49025917401010000",
        "40111708101010000",
        "40111705101010000",
        "40111707101010000",
    } <= banned
    assert len(read("roles")) == 57
    for tag, v in read("roles").items():
        assert not banned.intersection(v["lots"]) and len(v["lots"]) <= 5
        assert read("verification")[tag] and v["reason"]
        for i in v["parent"].split("+"):
            assert read("rings")[i]["complete"]
        union = sh.union_all(
            [sh.from_wkb(read("boundary")[i]["retained"]) for i in v["lots"]]
        )
        if union.geom_type != "Polygon":
            assert tag in ("290|base", "399|base")
            parts = sorted(sh.get_parts(union), key=lambda g: g.area)
            assert (
                abs(sum(p.area for p in parts[:-1]) - sum(v["omitted_m2"].values()))
                < 1e-5
            )
            outline = next(
                x["outline"]
                for x in json.load(open(P / "layouts.json"))
                if x["rank"] == v["rank"]
            )
            assert outline["type"] == "Polygon" and v["outside_m"] == 0
        assert v["fit"]["n"] >= 6 and v["fit"]["r2"] >= 0.4
        if v["reason"] == "road_reach_short":
            assert v["road_m"] > 1000


def test_native():
    native = read("native")
    assert len(native) == 11 and len(set(t.split("|")[0] for t in native)) == 8
    for tag, x in native.items():
        s = x["sweep"]
        assert (
            s["status"] == "road_gate_fails" and s["within"] == s["above_within"] == 0
        )
        assert not s["inside"] or s["inside"]["drop_m"] < 145
        assert s["sha256"] == x["grid"]["sha256"] and not x["grid"]["missing"]
        assert all(
            i["different"] == 0 and i["resolution_m"] == 1 for i in x["identity"]
        )
        assert len(s["travel"]) == 7 and x["route"]["exposure"]["flow"] == "D8"
        g = x["guard"]
        for i, sub in g["subsets"].items():
            assert sub["connected"] == ("fit" in sub)
        assert g["governing"].split("+") == [
            i for i, t in x["track_m"].items() if any(t.values())
        ]
    assert native["319|base"]["sweep"]["closest"]["road_m"] == 1578.0455671488214
    g = native["343|49025802101010000"]["guard"]
    assert g["subsets"][g["governing"]]["fit"]["floor_m"] == 2119.184588414473
    assert g["roles"]["49025802101010000"] == "centroid_only"
    assert (
        native["321|49070317101010000"]["sweep"]["longest"]["start_m"]
        < 2189.1775137133463
    )


def test_controls():
    assert read("control") == json.load(open("data/s2p90/control.json"))
    assert read("control")["modes"]["S2"] == read("control")["modes"]["S2-P"]
    assert read("rule10")["controls"][0]["lots"] == [
        "25033610101010000",
        "25033611101010000",
        "25033614101010000",
    ]
    assert len(read("rule10")["lots"]) == 31
    assert all("excluded" in control["land"] for control in read("rule10")["controls"])
    assert all(
        not x["operating_hits"]
        and not x["operating_name_hit"]
        and not x["plat_trigger"]
        and not any(map(any, x["control_hits"]))
        for x in read("rule10")["lots"].values()
    )


def test_privacy_and_publication():
    for p in [*D.glob("*.json"), P / "layouts.json"]:
        safe(json.load(open(p)))
    check_dossiers()
    assert all(x["events"] == ["fetched", "used", "deleted"] for x in read("disk"))
    assert min(x["free"] for x in read("requests")) >= 6 * 2**30
    assert sum(x["bytes"] for x in read("requests")) < 2**30
    page = (P / "index.html").read_text()
    assert "no right of passage" in page and "dossiers/links.js" in page
    targets = json.load(open("docs/dossiers/targets.json"))["targets"]
    for card in json.load(open("docs/dossiers/us-crazies127.json")):
        plot = "D-us-crazies127-" + card["id"]
        assert targets[plot] == "dossier-us-crazies127"
        assert "?plot=" + plot + "#snowrecon-" + targets[plot] in page
