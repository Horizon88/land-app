import json, subprocess, re
from pathlib import Path
import pytest
from blocks import fit, sh
import report
from report import read, D, P
from check_snowrecon_story import safe
from check_snowrecon_privacy import check_dossiers


def test_replay():
    old = json.load(open("docs/snowrecon_us/carbon116/carbon.json"))
    rows = read("native")
    assert len(rows) == 4
    for r, o in zip(rows, old["replays"]):
        for field in ["terrain", "routes", "margin_m", "sha256", "start_m"]:
            assert r[field] == o[field]
    for r in rows:
        assert r["fit"]["n"] == 6 and r["fit"]["floor_m"] == 2538.4987230043735
        assert all(r["routes"]["clear"].values())
        for line in r["lines"].values():
            assert line["length_m"] == line["covered_m"] == line["in_A_m"]
    assert rows[0]["terrain"]["days"] > 5
    assert sum(s["cells"] for s in read("exposure")["segments"]) == 584


def test_extensions():
    with pytest.raises(ValueError):
        fit(sh.MultiPolygon([sh.box(0, 0, 1, 1), sh.box(2, 0, 3, 1)]))
    x = read("extensions")
    assert len([r for r in x if "n" in r]) == 8
    for r in x:
        if "n" not in r:
            assert r["reason"] and r["m2"] > 0
        elif r["n"] == 5:
            assert (
                r["sixth_km"] > 60
                and r["floor"] is None
                and r["requested"] not in read("avoidance")
            )
        else:
            assert r["sixth_km"] <= 60 and r["requested"] in read("avoidance")
    assert len(read("contacts")) == 34
    assert sum(c["anchor"] in ["A", "B"] for c in read("contacts")) == 9
    b = read("avoidance")["A+B"]["outside"]["best"][0]
    assert (
        b["start_m"] > read("without_A")["floor"]
        and 150 - b["drop_m"] == 2.734619140625
    )
    assert b["on_B_m"] == b["length_m"] and b["gap_on_B_m"] == b["road_m"]
    assert b["covered_m"] == b["gap_covered_m"] == 0


def test_controls():
    for pin, suffix in [("0105f964", ""), ("a8a61903", "_private")]:
        subprocess.run(
            [
                "git",
                "diff",
                "--exit-code",
                pin,
                "--",
                "scripts/snowrecon_search_gate2" + suffix + ".py",
            ],
            check=True,
        )
    control = json.load(open("data/s2p90/control.json"))["modes"]
    assert control["S2"] == control["S2-P"]
    g = json.loads(
        subprocess.check_output(
            ["git", "show", "4010d424:docs/snowrecon_us/baker122/guard.json"]
        )
    )
    for t in g["triples"].values():
        assert t["classification"] == "centroid_only" and t["remaining_fit"]["n"] == 5
    sg = g["sweet_grass"]
    assert sg["classification"] == "centroid_only" and not any(
        sg["west_track_m"].values()
    )
    assert sg["pair"]["floor_m"] == sg["trio"]["floor_m"] == 2236.420707153126
    assert sg["return_m"] == 482.558837890625 and sg["vertical_m"] == 804.4054647218741


def test_public(tmp_path, monkeypatch):
    page = (P / "index.html").read_text()
    monkeypatch.setattr(report, "P", tmp_path)
    report.build()
    assert page == (tmp_path / "index.html").read_text()
    assert not re.search(r"\ble" + "ad" + r"\b", page, re.I)
    assert report.verdict(False, "terms_unknown") == "report_ready_with_stated_unknowns"
    assert report.verdict(True, "terms_unknown").startswith("ruled_out")
    assert report.verdict(False, "terms_published_restricts").startswith("ruled_out")
    assert (
        report.road_status(False) == "no_record_found" and read("access")["track_m"] > 0
    )
    assert report.photo_status(False, False) == "unknown"
    assert "terms_unknown" in page and "avalanche review: unresolved" in page
    assert "prepared (not yet reported)" in page and "23442550" in page
    registry = json.load(open("docs/dossiers/targets.json"))
    for card in json.load(open("docs/dossiers/us-discretion-wy.json")):
        plot = "D-us-discretion-wy-" + card["id"]
        assert (
            plot in str(registry)
            and "?plot=" + plot + "#snowrecon-dossier-us-discretion-wy" in page
        )
    for file in D.glob("*.json"):
        safe(json.loads(file.read_text()))
    check_dossiers()
    assert not any(
        f.suffix in [".png", ".jpg", ".tif", ".npy"]
        for root in [D, P]
        for f in root.iterdir()
    )
    assert all(x["events"] == ["fetched", "used", "deleted"] for x in read("tiles"))
    logs = [
        x
        for k in ["requests", "ranges", "checks", "more", "roadlog", "tree"]
        for x in read(k)
    ]
    assert (
        min(x["free"] for x in logs) >= 6 * 2**30
        and sum(x["bytes"] for x in logs) < 2**30
    )
