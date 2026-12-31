"""Offline checks for the staged review. No registry response or DEM downloads."""

import csv
from itertools import combinations
from pathlib import Path
import sys

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import snowrecon_sugawa as u
import snowrecon_honshu_closeout as report


@pytest.fixture(scope="module")
def belt():
    return u.s.inputs.cached_payload(u.b.OUT)


def test_all_expansions_and_original(belt):
    u.check_followup(belt)
    d = belt["sugawa"]
    original = next(r for r in belt["rows"] if r["site"] == u.CORE)
    assert original["tier"] == "discretion"
    assert d["control"]["misses"][0]["shortfall_m"] == 2.6617697998749463
    assert [d["control"][k] for k in ("relief_m", "return_m", "median_m", "p25_m")] == [
        567.1570580085016,
        162.71571664046058,
        159.36768470033894,
        137.33823020012505,
    ]
    assert set(d["neighbours"]) == {222846, 222848, 222856, 206404, 223712}
    groups = {tuple(ids): r for ids, r in d["combinations"]}
    assert len(groups) == len(d["combinations"]) == 262
    assert set(groups) == {
        a
        for n in range(1, 6)
        for a in combinations(sorted(map(int, d["lots"])), n)
        if 223712 in a or 222846 in a
    }
    for ids, r in groups.items():
        visited = {ids[0]}
        for _ in ids:
            for i, j, m in d["edges"]:
                if m >= 10 and i in ids and j in ids and visited.intersection((i, j)):
                    visited.update((i, j))
        assert (visited != set(ids)) == (r["first_stop"] == "not_connected_at_10m")
        if r.get("tier"):
            assert r["tier"] == "discretion" and r["site"] == u.CORE and r["registry"] == "hold"
            assert r["neighbours"] and r["routes"] and r["access"]
    assert d["lots"]["223712"]["地番"] == "40-1" and d["lots"]["223712"]["role"] == "ski_through"
    assert d["lots"]["222846"]["地番"] == "1087-1"
    assert groups[tuple(sorted(d["core"] + [223712]))]["low_on_base"] is False
    assert groups[tuple(sorted(d["core"] + [222846]))]["p25_m"] == original["p25_m"]


def test_band(belt):
    rows = belt["band_140_145"]
    assert len(rows) == len({r[2] for r in rows}) == 1350
    assert u.Counter(r["first_stop"] for *_, r in rows) == dict(
        relief=896, return_bound=154, low_outside_base=114, road=2, no_dem1a=184
    )
    pins = u.b.read(u.PINS)["tiles"]
    for *_, r in rows:
        assert "tier" not in r
        if r["first_stop"] == "no_dem1a":
            assert sum(r["coverage"]["share_pct"].values()) == pytest.approx(100)
            for key in r["coverage"]["tiles"]:
                assert u.a.NAME(tuple(map(int, key.split("/")))) in pins
        elif r["first_stop"] == "return_bound":
            assert len(r["grid_m"]) == 5 and max(r["grid_m"]) < 135


def test_advisory_cannot_promote(belt, monkeypatch):
    data = report.readiness(belt)
    assert data["status"] == "story_regen_pending" and data["registry"] == "hold"
    assert data["snow"]["active"] == "v1" and data["snow"]["shortfall_cm"] == "6.36210584218333"
    assert data["rule10"]["verdict"] == "former_resort_footprint_unmapped"
    assert data["warning"] == "field avalanche review required"
    assert data["operating_m"] == 3705.404890441545
    assert data["canopy"]["classification"] == "closed"
    read = report.inputs.cached_payload

    def opened(path):
        payload = read(path)
        if path == u.CANOPY:
            payload["ski_through_canopy"] = "open"
        return payload

    monkeypatch.setattr(report.inputs, "cached_payload", opened)
    other = report.readiness(belt)
    assert other["terrain_tier"] == data["terrain_tier"] == "discretion"
    assert other["verdict"] == data["verdict"]


@pytest.mark.parametrize("private", ["owner", "name", "address", "phone", "reply"])
def test_staged_privacy(belt, monkeypatch, tmp_path, private):
    site = belt["sugawa"]
    u.check_actions(site)
    rows = list(csv.reader(Path(u.ACTIONS).read_text().splitlines()))
    assert len(rows[-10:]) == 10 and all(r[-2] == "not_sent" for r in rows[-10:])
    rows[0].append(private)
    p = tmp_path / "bad.csv"
    with p.open("w") as f:
        csv.writer(f).writerows(rows)
    monkeypatch.setattr(u, "ACTIONS", p)
    with pytest.raises(ValueError):
        u.check_actions(site)
    access = u.s.inputs.cached_payload(u.ACCESS)
    u.check_access(access)
    access["distances"]["public"][0][private] = "injected"
    with pytest.raises(ValueError):
        u.check_access(access)


def test_inside_neighbour_goes_last(belt, monkeypatch):
    read = report.inputs.cached_payload

    def with_overlap(path):
        data = read(path)
        if path == u.HISTORY:
            next(r for r in data["lots"] if r["index"] == 222846)["verdict"] = "inside"
        return data

    monkeypatch.setattr(report.inputs, "cached_payload", with_overlap)
    staged = report.readiness(belt)
    last = staged["neighbours"][-1]
    assert last["index"] == 222846 and last["rule10"]["verdict"] == "not a lead: resort or club land"
    assert not staged["sort_last"] and staged["terrain_tier"] == "discretion"
