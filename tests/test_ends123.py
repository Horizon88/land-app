"""Replay the archive and verify the private gate without live requests."""

import json
import subprocess
import sys
from collections import Counter
from pathlib import Path
from unittest.mock import patch

with patch.object(sys, "path", [str(Path("scripts").resolve()), *sys.path]):
    import snowrecon_ends123 as lane
    from check_snowrecon_story import safe


def data(k):
    return lane.read(lane.D / (k + ".json"))


def test_complete_ranking():
    paths = lane.paths()
    ends = data("ends")
    assert list(ends) == list(paths)
    assert Counter(x["range"] for x in ends.values()) == lane.RANGES
    for k, (x, g) in paths.items():
        r = ends[k]
        assert x["rank"] == r["rank"] > 40
        assert x["drop_m"] * lane.ratio["median"] == r["median_m"]
        assert x["drop_m"] * lane.ratio["p90"] == r["p90_m"]
        assert r["reason"] and not r["measured"]
        if r["reason"] == "covered":
            assert r["citation"] and set(r["crossed_m"]) <= set(r["prior_lots"])
        if lane.COMPARE.intersection(set(r["endpoint_lots"]) | set(r["crossed_m"])):
            assert r["reason"].startswith("compare only") and "block" not in r
    assert sum(r["reason"].startswith("compare only") for r in ends.values()) == 51
    assert all(not lane.exclude(k.split("+")) for k in data("blocks"))
    assert all(not lane.exclude(x["lots"]) for x in data("roles").values())
    assert data("control") == lane.read("data/s2p90/control.json")


def test_blocks():
    rings = data("rings")
    for k, b in data("blocks").items():
        f = b["pre"]
        assert len(k.split("+")) <= 5 and b["complete"]
        assert f["status"] == lane.gate.floor_status(f)
        if f["n"] == 5:
            assert f["status"] == "floor_near_miss" and f["sixth_km"] > 60
        for pid in k.split("+"):
            assert rings[pid]["complete"]
            for x in rings[pid]["contacts"].values():
                if x["eligible"]:
                    assert (
                        x["same"]
                        and x["private"]
                        and x["shared_m"] > 0
                        and x["connected"]
                    )
    for v in data("roles").values():
        assert v["reason"] and v["roles"]
        if v["extra"]:
            assert v["roles"][v["extra"]] == ["centroid_only"]
            assert v["governing_fit"] == data("roles")[v["parent"] + "|base"]["fit"]


def test_native_and_guard():
    rows = data("layouts")
    assert Counter(v["status"] for v in rows) == {"held": 1, "pending": 1, "short": 10}
    for v in rows:
        assert len(v["travel"]) == 7 and not v["lead"] and not v["discretion"]
        info = data("native")[v["grid"]]
        if v["status"] == "pending":
            assert info["info"]["missing"] == 1986326 and "native" not in v
            continue
        assert (
            not info["info"]["missing"]
            and sum(t["valid"] for t in info["identity"]) > 0
        )
        assert all(
            t["resolution_m"] == 1 and not t["different"] for t in info["identity"]
        )
        sw = v["native"]["sweep"]
        assert sw["sha256"] == info["info"]["sha256"]
        assert v["governing_fit"]["status"] == "qualified"
        if v["status"] == "short":
            assert sw["above_within"] == 0 and sw["inside"]["drop_m"] < 145
        if v["start_margin_m"] < 0:
            assert v["status"] == "short" and not v["discretion"]
    assert rows[5]["guard"]["at_combined_fit"]["days"] < 3 <= rows[5]["terrain"]["days"]
    assert rows[8]["guard"]["role"] == "centroid_only"
    assert (
        rows[8]["governing_fit"]["floor_m"]
        == 2159.2799002961187
        != rows[8]["fit"]["floor_m"]
    )


def test_hold():
    x = data("layouts")[0]
    assert x["parcels"] == ["49025917401010000"] and x["land"] == "unresolved"
    assert x["native"]["sweep"]["above_within"] == 29 and x["start_margin_m"] >= 0
    assert x["terrain"]["return_m"] == 153.733154296875 and all(
        x["native"]["route"]["clear"].values()
    )
    assert x["terrain"]["days"] >= 3 and x["terrain"]["peak_reachable"]
    assert all(v["envelope_count"] == 0 for v in x["diligence"]["sources"].values())
    assert len(data("rings")[x["parcels"][0]]["contacts"]) == 8
    flags = data("rule10")
    assert (
        len(flags["areas"]) == 15
        and flags["areas"]["Big Sky Resort"]["complete_pairs"] == 831
    )
    assert flags["controls"][0]["land"] == lane.gate.EXCLUDED
    assert not flags["lots"][x["parcels"][0]]["operating_hits"]


def test_budget_and_registration():
    for p in lane.D.glob("*.json"):
        safe(lane.read(p))
    disk = data("disk")
    assert (
        sum(v["bytes"] for v in data("requests")) + data("ranges")["reserved"]
        == disk["bytes"]
        < 2**30
    )
    assert all(v["free"] >= 6 * 2**30 for v in data("requests"))
    assert all(v["free_bytes"] >= 6 * 2**30 for v in data("ranges")["requests"])
    assert all(v["events"] == ["fetched", "used", "deleted"] for v in disk["tiles"])
    for name in ["reports", "targets"]:
        path = "docs/dossiers/" + name + ".json"
        old = json.loads(
            subprocess.check_output(
                ["git", "show", "8657757bc842d890eaf54411fd3e6c0edaa34a70:" + path]
            )
        )
        new = lane.read(path)
        if name == "targets":
            for group, entries in old.items():
                assert entries.keys() <= new[group].keys()
                if group == "parcels":
                    # A shortcut may move. Its former plot must still be reachable.
                    destinations = {tuple(v) for v in new[group].values()}
                    for source, plot in {tuple(v) for v in entries.values()} - destinations:
                        assert source.startswith("dossier-")
                        slug = source[len("dossier-"):]
                        rows = lane.read("docs/dossiers/" + slug + ".json")
                        assert any("D-" + slug + "-" + r["id"] == plot for r in rows)
                else:
                    assert entries.items() <= new[group].items()
        else:
            assert all(new[k] == v for k, v in old.items())
    assert len(lane.read("docs/dossiers/us-ends123.json")) == 12
