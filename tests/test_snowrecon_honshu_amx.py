"""The 2024 range screen cannot certify a parcel or change the 2026 packet."""

import base64
from collections import Counter
from pathlib import Path
import sys
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import snowrecon_honshu_amx as a

s = a.s
PICKS = s.read("tests/fixtures/honshu_picks.json")


@pytest.fixture(scope="module")
def data():
    return s.inputs.cached_payload(a.OUT)


def test_completion():
    ledger = s.read(a.LOG)
    assert len(ledger["sha256"]) == 7100 and ledger["cleanup"]["files"] == 6852
    assert min(kib for _, kib in ledger["df_kib"]) >= 5.5 * 2**20
    assert not ledger["remaining"]
    rows = ledger["result"]["rows"]
    assert [i for i, _, _ in rows] == list(range(11732, 12520))
    assert (
        Counter(r["first_stop"] for _, _, r in rows)
        == ledger["stops"]
        == dict(no_dem=670, disconnected_relief=69, relief=49)
    )
    for _, _, row in rows:
        for tile, count in row.get("missing", {}).items():
            assert count > 0 and a.NAME(tuple(map(int, tile.split("/")))) in ledger["sha256"]
    first = rows[0][2]
    assert first["span_m"] == 572.96 and max(first["connected_m"]) < 10
    assert ledger["result"]["first_gap_m"] > 67000
    summary = s.inputs.cached_payload(s.OUT)["resume"]["towns"]["03366"]
    assert summary["dem5a"]["span_m"] == 572.46 and summary["dem1a_span_m"] == 572.96
    assert ledger["town_tile_count"] == 1075 + 6852
    assert summary["after"] == 0 and summary["stops"] == ledger["stops"]


def test_census(data):
    a.check(data)
    towns = data["towns"]
    assert len(towns) == 102 and len(s.CODES) == 31
    assert sum("rank" in t for t in towns.values()) == 40
    assert sum(t["cells"] for t in towns.values()) == 34491
    assert sum(t["stops"].get("qualified", 0) for t in towns.values()) == 1616
    pins = s.read(a.PINS)
    assert len(set(pins["new_dem1a"])) == len(pins["new_dem1a"]) <= 6000
    assert set(pins["new_dem1a"]) <= pins["dem"].keys()
    assert pins["source"] == s.inputs.PARCEL_SOURCES["amx2024"]
    assert pins["amx"] and all(k.startswith("14/") and len(v) == 64 for k, v in pins["amx"].items())


def test_mvt_lots(data, tmp_path, monkeypatch):
    # Each portable extract retains one feature's original geometry commands and
    # only its three cadastral tags. Also check the unmodified cache when mounted.
    samples = PICKS["amx"]["samples"]
    assert len({(v["x"], v["y"]) for v in samples}) == 3
    pins = s.read(a.PINS)["amx"]
    for v in samples:
        x, y = v["x"], v["y"]
        name = f"{x}-{y}.mvt"
        (tmp_path / name).write_bytes(base64.b64decode(v["mvt"]))
        with monkeypatch.context() as mp:
            mp.setattr(a, "AMX", tmp_path)
            a.features.cache_clear()
            ((key, g),) = a.features(x, y).items()
        a.features.cache_clear()
        row = data["towns"][v["code"]]["lot_table"][v["index"]]
        assert a.numbered(key) and row[:3] == list(key[:3])
        assert s.core.to_metres(g, 32654).area == row[3]
        pin = pins[f"14/{x}/{y}"]
        if (a.AMX / name).exists():
            assert s.sha(a.AMX / name) == pin
            assert a.features(x, y)[key].wkb == g.wkb


def test_control(data):
    assert data["control"] == PICKS["amx"]["control"]
    assert [r["地番"] for r in data["control"]] == PICKS["HON-EDGE-01"]["lots"]
    assert all(abs(r["delta_m2"]) > 1 for r in data["control"])
    if all((a.AMX / f"14565-{y}.mvt").exists() for y in (6293, 6294)):
        assert a.control()[0] == data["control"]


def test_screen_only_and_nested_privacy(data, monkeypatch):
    t = next(t for t in data["towns"].values() if t.get("assemblies"))
    for obj in [t["lot_table"][0][-1], next(iter(t["lot_checks"].values())), t["assemblies"][0][1]]:
        with monkeypatch.context() as patch:
            patch.setitem(obj, "unexpected", True)
            with pytest.raises(ValueError):
                a.check(data)
    with monkeypatch.context() as patch:
        patch.setitem(t["assemblies"][0][1], "tier", "pass")
        with pytest.raises((ValueError, KeyError)):
            a.check(data)
    for path in [
        s.inputs.HONSHU_ORDER,
        s.PACKET,
        s.EDGE,
        "docs/snowrecon_honshu_tsukioka_actions.csv",
        "docs/snowrecon_story.json",
        "docs/snowrecon_access.json",
        "docs/snowrecon_plots.geojson",
    ]:
        text = Path(path).read_bytes()
        assert all(token not in text for token in (b"amx_screen_", b"needs_moj2026", b"AMX 2024-04-18"))
        assert a.OUT not in s.inputs.PRODUCTS.get(path, ([],))[0]


def test_single_pixel_drainage_seed():
    import numpy as np

    z = np.arange(9, dtype=float).reshape(3, 3)
    ret = np.zeros_like(z, dtype=bool)
    ret[0, 0] = True
    assert a.resume.exposure(z, ret, ret, np.zeros_like(z)) == (0, 0)


def test_queue_is_not_a_promotion(data):
    # No row may imply a registry check or an available acquisition.
    for entry in data["queue"]:
        town = data["towns"][entry["code"]]
        ids, row = town["assemblies"][entry["best"]]
        assert row["tier"] in ("amx_screen_pass", "amx_screen_discretion")
        assert row["first_stop"] == "needs_moj2026"
        assert 1 <= len(ids) <= 5 and row["vintage"] == a.VINTAGE
        assert row["needs_moj2026"] == entry["needs_moj2026"]
