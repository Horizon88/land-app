"""Public snowbelt scope, routing and cadastral checks, without network access."""

import base64, gzip, json
from pathlib import Path
import sys

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import snowrecon_honshu_amx_belt as screen
import snowrecon_honshu_reopen as reopen


@pytest.fixture(scope="module")
def data():
    return screen.s.inputs.cached_payload(screen.OUT)


def test_sources_and_counts(data):
    screen.public_check()
    assert len(data["windows"]) == 19
    assert len(data["towns"]) == 152
    assert sum(t["scope"] == "municipality" for t in data["towns"].values()) == 145
    assert len({k for t in data["towns"].values() for k in t["detail"]}) == 31220
    for w in data["windows"].values():
        assert set(w["by_code"]) == set(w["missing"])
        assert all(w["by_code"].values())
        assert sum(w["stops"].values()) == len(w["cells"])
    assert data["control"] == screen.read("tests/fixtures/honshu_picks.json")["amx"]["control"]


def test_merged_queue(data):
    q = screen.read(reopen.QUEUE)
    assert len(q["entries"]) == 49 and len(q["resources"]) == 29
    assert [r["code"] for r in q["ranked_additions"]] == [r["code"] for r in screen.rank(data["towns"])]
    for row in q["ranked_additions"]:
        assert row["source"] == (
            q["resources"].get(row["code"], {}).get("url") or "resolve_after_reopen"
        )
    assert screen.read(reopen.OUT)["census"]["amx_belt_requests"] == {
        code: t["funnel"]["stops"]["no_dem1a"]
        for code, t in data["towns"].items()
        if "no_dem1a" in t["funnel"]["stops"]
    }


def test_screen_only_and_privacy(data, tmp_path):
    code = "05434"
    evidence = data["towns"][code]
    town = screen.shard(code, evidence)
    row = town["assemblies"][0]
    for key, value in [
        ("owner", None),
        ("tier", "pass"),
        ("card", True),
        ("story", {}),
        ("access", {}),
        ("packet", {}),
        ("order", []),
    ]:
        path = tmp_path / evidence["evidence"]
        path.write_bytes(gzip.compress(json.dumps(dict(row, **{key: value})).encode()))
        with pytest.raises(ValueError, match="unexpected town evidence"):
            screen.shard(code, evidence, tmp_path)
    assert not any(
        {"site", "id", "card", "access", "story", "order", "packet"} & r.keys()
        for t in data["towns"].values()
        for r in t.get("screens", {}).values()
    )
    assert not [
        out
        for out, (deps, _) in screen.s.inputs.PRODUCTS.items()
        if screen.OUT in deps and out not in (reopen.OUT, "docs/snowrecon_honshu_amx_nearmiss.json")
    ]


def test_three_tile_redecode(data, tmp_path, monkeypatch):
    a = screen.a
    samples = screen.read("tests/fixtures/honshu_amx_belt.json")
    assert len({(r["x"], r["y"]) for r in samples}) == 3
    hashes = screen.read(screen.PINS)["amx"]
    for sample in samples:
        x, y = sample["x"], sample["y"]
        name = f"{x}-{y}.mvt"
        (tmp_path / name).write_bytes(base64.b64decode(sample["mvt"]))
        with monkeypatch.context() as mp:
            mp.setattr(a, "AMX", tmp_path)
            a.features.cache_clear()
            ((key, g),) = a.features(x, y).items()
        a.features.cache_clear()
        lot = screen.shard(sample["code"], data["towns"][sample["code"]])["lots"][sample["index"]]
        assert a.numbered(key) and list(key[:3]) == lot[:3]
        assert screen.s.core.to_metres(g, 32654).area == lot[3]
        if (a.AMX / name).exists():
            assert screen.s.sha(a.AMX / name) == hashes[f"14/{x}/{y}"]
            assert a.features(x, y)[key].wkb == g.wkb


def test_centroid_distance_compatibility():
    import snowrecon_access as access

    if not screen.ACCESS.is_dir():
        pytest.skip("local access POI snapshot unavailable")
    samples = screen.read("tests/fixtures/honshu_picks.json")["amx"]["samples"]
    geometries = [
        screen.s.climate.mesh_cell(k) for k in screen.read(screen.OUT)["towns"]["05434"]["detail"]
    ][: len(samples)]
    rows = [(str(i), None, None, screen.sh.geometry.mapping(g)) for i, g in enumerate(geometries)]
    result = access.build(screen.ACCESS, [("honshu", rows)])
    assert screen.travel([g.centroid.coords[0] for g in geometries]) == [
        [v / 10 for v in result["plots"][str(i)][1::2]] for i in range(len(rows))
    ]


def test_unresolved_band(data):
    spans = [139.99, 140, 144.99]
    town = dict(roots={i: dict(stop="relief_prescreen", span_m=m) for i, m in enumerate(spans)},
                assemblies=[dict(first_stop="relief_prescreen", span_m=m) for m in spans])
    screen.classify_band(town)
    key = "unresolved_near_miss"
    expected = ["relief_prescreen", key, key]
    assert [r["stop"] for r in town["roots"].values()] == expected
    assert [r["first_stop"] for r in town["assemblies"]] == expected
    assert data["scope"]["root_stops"][key] == 532
    assert data["scope"]["assembly_stops"][key] == 5643
    census = screen.read(reopen.OUT)["census"]["amx_belt_unresolved"]
    assert sum(v["roots"] for v in census.values()) == 532
    assert sum(v["assemblies"] for v in census.values()) == 5643
    assert all(r["priority"] == key for r in data["queue"] if r["code"] in census)
