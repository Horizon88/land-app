"""Check persisted evidence without network access."""

import sys
from pathlib import Path
from unittest.mock import patch
from urllib.parse import urlsplit

import pytest
from affine import Affine

with patch.object(sys, "path", [str(Path("scripts").resolve()), *sys.path]):
    import snowrecon_publish120 as publish
    import snowrecon_sources120 as sources
    from check_snowrecon_story import safe
    from snowrecon_cells120 import geo, project, us


def test_origins_and_registry():
    d = us("peaks120/peaks")
    ledger = us("peaks120/summits")
    prior = us("peaks118/peaks")
    assert len(d["plots"]) == len(prior) == len(ledger) == 41
    assert [r["label"] for r in prior[:21]] == [
        r["site"] for r in us("provenance115/ledger")
    ]
    assert [r["label"] for r in prior if r["status"] == "no_public_photo_found"] == [
        "MT-O19 pair"
    ]
    assert all(
        r["status"] != "no_public_photo_found"
        for r in prior
        if "error" in r["source_result"]
    )
    for i, (pid, r) in enumerate(d["plots"].items(), 1):
        assert r["record"] == prior[i - 1]["id"]
        assert r["inventory"] in ("reported", "picked") and r["excluded"] == (i == 41)
        assert [tuple(ref) for ref in r["viewer"]] == publish.references(i)
        for tab, key in r["viewer"]:
            assert d["aliases"].get(key, key) == pid
            if tab.startswith("dossier-"):
                slug = tab[len("dossier-") :]
                ids = sources.read("docs/dossiers/" + slug + ".json")
                assert key in {"D-" + slug + "-" + str(x["id"]) for x in ids}
        h = r["origin"]
        assert h == ledger[pid]["origin"]
        if "centre only" in prior[i - 1]["basis"]:
            assert h["point"] != prior[i - 1]["centroid"]
        y, x = h["cell"]
        assert project(h["epsg"], 4326)(
            *(Affine(*h["affine"]) * (x + 0.5, y + 0.5))
        ) == pytest.approx(h["point"], abs=1e-8)
        n = r["peak"]
        az, _, dist = geo.inv(*h["point"], *n["point"])
        assert n["distance_m"] == pytest.approx(dist) and dist <= 10000
        assert n["bearing_deg"] == pytest.approx(az % 360)
        if r["association"] == "possible":
            assert (
                n["profile"]["ground_m"] > h["z"] and n["profile"]["obstruction_m"] == 0
            )
        elif r["association"] == "coincident":
            assert dist <= 30
        else:
            assert r["association"] == "unresolved"
    assert d["plots"][d["aliases"]["MT-4794AFC2C63919B1"]]["peak"]["gnis"] == "783272"


def test_photo_evidence():
    clean = dict.fromkeys(
        ["commons", "peakbagger", "summitpost", "flickr", "agency", "nps"],
        "no verified match",
    )
    assert publish.photo_status([], clean) == "no_public_photo_found"
    for value in ["HTTP 429", "timeout", "service error", None]:
        assert publish.photo_status([], dict(clean, nps=value)) == "unknown"
    for r in us("peaks120/peaks")["plots"].values():
        assert r["status"] == publish.photo_status(r["photos"], r["search"])
        assert len(r["photos"]) <= 3
        for p in r["photos"]:
            assert (
                p["credit"] == "Doc Searls"
                and p["title"] == "Elk Mountain (Wyoming) oblique aerial"
            )
            assert p["licence"] == "https://creativecommons.org/licenses/by/2.0/"
            assert (
                p["url"] == "https://commons.wikimedia.org/w/index.php?curid=23442550"
            )
            assert urlsplit(p["thumbnail"]).hostname == "thumb.wikimedia.org"
            assert "Elk_Mountain_%28Wyoming%29_oblique_aerial.jpg" in p["thumbnail"]
            assert r["peak"]["gnis"] == "1588237"


def test_controls_and_io(tmp_path, monkeypatch):
    sites = us("peaks120/checks")["sites"]
    assert sites["9"]["outcome"] == sites["42"]["outcome"] == "unresolved"
    assert sites["41"]["outcome"] == "not a lead: resort or club land"
    assert sites["41"]["operating_25km"]["runs"]["nearest_m"] == 0
    log = us("peaks120/requests")
    assert sum(r["bytes"] for r in log) < 2**30
    hosts = {}
    for row in log:
        assert row["free"] >= 6 * 2**30
        h = hosts.setdefault(row["host"], [])
        assert not any(r["code"] in (401, 403) for r in h)
        assert sum(r["code"] == 429 for r in h) < 2
        if h:
            assert row["epoch"] >= max(h[-1]["epoch"] + 5, h[-1]["next"])
        h.append(row)
    for p in publish.D.iterdir():
        assert p.suffix in [".json", ".js", ".md"]
        if p.suffix == ".json":
            safe(sources.read(p))
    monkeypatch.setattr(sources, "W", tmp_path)
    with pytest.raises(ValueError):
        sources.clean(tmp_path / "test")
    (tmp_path / ".lane-usac").touch()
    with pytest.raises(ValueError):
        sources.clean(tmp_path.parent)
