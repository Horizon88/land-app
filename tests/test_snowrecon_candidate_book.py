"""Candidate book contracts, independent of network, model and XML caches."""

import sys
from pathlib import Path

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import snowrecon_candidate_book as book
from check_snowrecon_candidate_book import check, privacy


def test_transitive_alternatives():
    def site(*keys):
        return {"map": {"parcels": [{"hash": h} for h in keys]}}

    a, b, c, d = site("a"), site("b"), site("a", "b"), site("d")
    assert book.group_lots([a, b, c, d]) == [[a, b, c], [d]]


def test_canopy():
    # Synthetic heights along two recorded endpoints.
    doc = book.read(book.REPORT)
    start = doc["groups"][0]["view"]["gsi"]["observer"]
    end = doc["targets"]["yotei"]
    assert book.ray(start, end, lambda x, y: np.zeros_like(x))["clear"]

    def canopy(x, y):
        z = np.zeros_like(x)
        z[1] = max(start[2], end[2]) + 10
        return z

    hit = book.ray(start, end, canopy)
    assert not hit["clear"] and hit["at_m"] == 60
    with pytest.raises(ValueError):
        book.ray(start, end, lambda x, y: np.full_like(x, np.nan))


def test_winter_requires_explicit_service():
    for tags in (
        {},
        {"seasonal": "no"},
        {"highway": "primary"},
        {"winter_service": "no"},
    ):
        assert book.winter(tags) == "unverified"
    assert book.winter({"winter_service": "yes"}) == "winter_service=yes"


def test_packet_and_order():
    doc = book.read(book.REPORT)
    check(doc)
    rows = doc["groups"]
    assert len(rows) == 18 and sum(len(r["alternatives"]) for r in rows) == 16
    assert [s["id"] for s in rows if book.lookup(s)] == ["R93-1a6410910877"]
    s = rows[0]
    assert not book.lookup(dict(s, lane="verify-doyu"))
    assert book.ranking(s) < book.ranking(dict(s, needs=s["needs"] + ["discretion"]))
    assert doc["decision_only"] == book.control()
    assert doc["copernicus"] == book.PIN
    assert doc["source_stamps"] == {
        **book.inputs.stamp(book.DEPS),
    }


def test_source_equality():
    rows = book.read(book.REPORT)["groups"]
    for s in rows:
        source = book.read(s["source"])
        if s["source"] == book.inputs.WHOLELOT:
            for alt in [s] + s["alternatives"]:
                ref = next(
                    r for r in source["records"] if r["fingerprint"] == alt["id"]
                )
                assert ref["values"]["median"] == alt["median"]
                assert ref["snow"] == alt["snow"]
        else:
            ref = next(
                r
                for r in source.get("cards", source.get("sites"))
                if r["id"] == s["id"]
            )
            for k in [
                "median",
                "p25",
                "road_m",
                "relief",
                "steep",
                "view_clear_m",
                "km",
            ]:
                assert s[k] == ref[k]
        assert abs(s["road_m"] - s["access"]["straight_m"]) < 0.01
        for key, value in s["view_clear_m"].items():
            expected = (
                value if s["id"].startswith(("R96-", "R99-")) else round(value, 4)
            )
            assert s["view"]["gsi"]["view_clear_m"][key] == expected
        assert ("pending" in s["layers"]) == s["id"].startswith(("R96-", "R99-"))


def test_no_personal_keys():
    with pytest.raises(ValueError, match="personal"):
        privacy({"groups": [{"owner": None}]})


def test_source_lots_and_packet_membership():
    import csv

    doc = book.read(book.REPORT)
    packet = list(csv.DictReader(book.PACKET.read_text().splitlines()))
    assert len(packet) == len({r["lot_sha256"] for r in packet}) == 99
    assert {r["group"] for r in packet} == {s["id"] for s in doc["groups"]}
    for s in doc["groups"]:
        rows = [r for r in packet if r["group"] == s["id"]]
        primary = {r["lot_sha256"] for r in rows if r["in_primary"] == "yes"}
        assert primary == set(s.get("primary_hashes", s["audit"]["hashes"]))
        assert len(primary) == s["lot_count"]
        assert all(int(r["lot_count"]) == len(primary) for r in rows)
        if "reduced_from" in s:
            assert primary < set(s["audit"]["hashes"])
            assert all(r["evidence_scope"] == "original assembly" for r in rows)
        for c in [s, *s["alternatives"]]:
            selected = [r for r in rows if c["id"] in r["configurations"].split("|")]
            assert {r["lot_sha256"] for r in selected} == set(c["audit"]["hashes"])
            assert c["audit"]["status"] in book.inputs.PASSING
            assert not c["audit"]["errors"] and not c["audit"]["fixes"]
        assert all((r["lookup_now"] == "yes") == book.lookup(s) for r in rows)
    assert len([r for r in packet if r["lookup_now"] == "yes"]) == 2


def test_summit_and_best_are_distinct():
    doc = book.read(book.REPORT)
    for s in doc["groups"]:
        v = s["view"]
        assert set(doc["targets"]) == set(v["dsm"])
        if s["id"].startswith(("R96-", "R99-")):
            assert v["bare"] == {
                k: None if val is None else val >= book.inputs.MIN_VIEW_CLEARANCE_M
                for k, val in s["view_clear_m"].items()
            }
            assert "best" not in v
            continue
        assert set(v["bare"]) == set(doc["targets"])
        for k, margin in v["gsi"]["view_clear_m"].items():
            assert v["bare"][k] == (margin >= book.inputs.MIN_VIEW_CLEARANCE_M)
        assert len(v["best"]["dsm"]["clear"]) >= len(book.clear_targets(s))
        for best in v["best"].values():
            assert book.outline(s).covers(book.sh.Point(best["observer"][:2]))
        assert s["access"]["winter"] == book.winter(s["access"]["osm"])
        rd = s["access"]["rdcl"]
        if rd:
            assert len(doc["rdcl"][rd["tile"]]) == 64
    first = next(s for s in doc["groups"] if s["id"] == "R93-1a6410910877")["view"]
    assert first["bare"]["yotei"] and not first["dsm"]["yotei"]["clear"]
    assert "yotei" in first["best"]["dsm"]["clear"]


def test_switches():
    data = book.read(book.REPORT)
    groups = data["groups"]
    for scenario in data["decisions"]["scenarios"]:
        enabled = set(scenario["needs"])
        assert scenario["available"] == [
            s["id"] for s in groups if set(s["needs"]) <= enabled
        ]
    assert len(data["decisions"]["alone"][book.MESH]) == 1
    assert sum(s["lane"] == "verify-doyu" for s in groups) == 2


def test_network_and_disk_guard(monkeypatch, tmp_path):
    from urllib.parse import urlparse

    calls = []

    class Blocked(Exception):
        pass

    def guard(self, url, **kwargs):
        assert (
            urlparse(url).scheme == "https"
            and urlparse(url).netloc == "copernicus-dem-30m.s3.amazonaws.com"
        )
        calls.append(url)
        raise Blocked

    monkeypatch.setattr(book.urllib.request.OpenerDirector, "open", guard)
    monkeypatch.setattr(book, "CACHE", tmp_path)
    with pytest.raises(Blocked):
        book.build()
    assert len(calls) == 1 and not list(tmp_path.iterdir())
    with pytest.raises(ValueError, match="redirect"):
        book.NoRedirect().redirect_request(None)
    monkeypatch.setattr(
        book.shutil, "disk_usage", lambda path: type("Usage", (), dict(free=2**31 - 1))
    )
    with pytest.raises(ValueError, match="2 GiB"):
        book.build()
    assert len(calls) == 1


def test_guidance():
    data = book.read(book.REPORT)
    g = data["guidance"]
    assert len(g["questions"]) == 9
    text = book.sheet(data)
    for term in (
        "4.35 m",
        "0.58 m",
        "198.66 m",
        "198.32 m",
        "165 cm",
        "Motorway",
        "vertical reference",
        "京極町",
        "T2",
    ):
        assert term in text
    assert not data["decisions"]["alone"]["allow_skithrough"]


def test_cached_replay_needs_no_download_space(monkeypatch, tmp_path):
    monkeypatch.setattr(book, "CACHE", tmp_path)
    monkeypatch.setattr(book, "PIN", {"fixture": "invalid"})
    (tmp_path / "fixture.tif").touch()
    monkeypatch.setattr(
        book, "space", lambda: pytest.fail("download guard on cache hit")
    )
    with pytest.raises(ValueError, match="fixture"):
        book.mosaic(tmp_path)
