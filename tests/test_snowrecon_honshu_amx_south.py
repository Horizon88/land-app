"""Offline evidence checks for southern Tohoku."""

import base64
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import snowrecon_honshu_amx_south as south
import snowrecon_honshu_reopen as reopen


@pytest.fixture(scope="module")
def data():
    return south.s.inputs.cached_payload(south.OUT)


def test_inventory(data):
    south.public_check()
    assert len(data["towns"]) == 99
    assert data["towns"]["06201"]["funnel"]["cells"]["qualified"] == 30
    assert data["control"] == south.read("tests/fixtures/honshu_picks.json")["amx"]["control"]
    assert len(data["windows"]) == 9
    for key, w in data["windows"].items():
        assert w["coverage"] and w["reason"]
        assert sum(w["cell_stops"].values()) == sum(len(v["cells"]) for v in w["coverage"].values())
        assert sum(w["assembly_stops"].values()) == sum(
            len(v["assembly_indexes"]) for v in w["coverage"].values()
        )


def test_queue(data):
    q = south.read(reopen.QUEUE)
    assert [r["code"] for r in q["south_additions"]] == [r["code"] for r in data["queue"]]
    assert len({r["code"] for r in q["south_additions"]}) == 99
    assert not [
        p for p, (deps, _) in south.s.inputs.PRODUCTS.items() if south.OUT in deps and p not in (reopen.OUT, "docs/snowrecon_honshu_amx_nearmiss.json")
    ]


def test_screen_guard(data):
    for code, t in data["towns"].items():
        t = south.m.shard(code, t, south.SHARDS)
        for r in t.get("assemblies", []):
            assert r["kokuyu2025"] == "pending_reopen"
            assert r.get("tier") in (None, "amx_screen_discretion", "amx_screen_pass")
            assert not set(r) & {
                "site",
                "owner",
                "name",
                "order",
                "story",
                "packet",
                "card",
                "id",
                "access",
            }
            if 140 <= (r.get("span_m") or 0) < 145:
                assert r["first_stop"] != "relief_prescreen"
            for i in r["lots"]:
                assert t["lots"][i][4]["resort"] == 0


def test_injected_field(data):
    row = data["towns"]["07364"]["detail"][next(iter(data["towns"]["07364"]["detail"]))]
    row["owner"] = None
    try:
        with pytest.raises(ValueError, match="unexpected south evidence"):
            south.check(data, south.read(south.PINS))
    finally:
        del row["owner"]


def test_three_tiles(data, tmp_path, monkeypatch):
    a = south.a
    samples = south.read("tests/fixtures/honshu_amx_south.json")
    assert len({(r["x"], r["y"]) for r in samples}) == 3
    hashes = south.read(south.PINS)["amx"]
    for r in samples:
        x, y = r["x"], r["y"]
        name = f"{x}-{y}.mvt"
        (tmp_path / name).write_bytes(base64.b64decode(r["mvt"]))
        with monkeypatch.context() as mp:
            mp.setattr(a, "AMX", tmp_path)
            a.features.cache_clear()
            ((key, g),) = a.features(x, y).items()
        a.features.cache_clear()
        lot = south.m.shard(r["code"], data["towns"][r["code"]], south.SHARDS)["lots"][r["index"]]
        assert a.numbered(key) and list(key[:3]) == lot[:3]
        assert south.s.core.to_metres(g, 32654).area == lot[3]
        if (a.AMX / name).exists():
            assert south.s.sha(a.AMX / name) == hashes[f"14/{x}/{y}"]
            assert a.features(x, y)[key].wkb == g.wkb


def test_pending_boundary():
    assert set(south.pending_forest().values()) == {None}
    assert south.a13_only(5, None, None, 0) is None
    assert south.a13_only(5.00001, None, None, 0) == "national_depth"
    assert south.a13_only(None, None, None, 0) == "boundary_unknown"


def test_any_resort_overlap(monkeypatch):
    t = south.SouthTown("06201", {"rows": []})

    def fake(self, index):
        self.info[index] = dict(resort=0.001, role="base")
        return self.info[index]

    monkeypatch.setattr(south.m.ScreenTown, "lot", fake)
    assert t.lot(0)["role"] == "resort_land"
    assert t.lot(0)["kokuyu2025"] == "pending_reopen"


def test_preserved_band_and_windows(data):
    scope = data["scope"]
    assert scope["unique_qualified"] == 1295
    assert scope["numbered_unique"] == 79445
    assert scope["assemblies"] == sum(scope["stops"].values()) == 52604
    assert scope["root_stops"]["unresolved_near_miss"] == 31
    assert scope["stops"]["unresolved_near_miss"] == 418
    assert scope["stops"]["no_dem1a"] == 14131
    assert not data["screen_groups"]
    assert sorted(
        (w["cell_stops"].get("qualified"), w["root_stops"])
        for w in data["windows"].values()
        if w["cell_stops"].get("qualified")
    ) == [(3, {"land": 1}), (8, {})]
