"""Use disposable shards, never the published checkout."""
import json
import shutil
import subprocess
import sys

import pytest

from scripts import shards, snowrecon_guard as guard
from scripts.check_snowrecon_fresh import check
from scripts.snowrecon_inputs import ROOT, PRODUCTS, FOREST


@pytest.fixture
def store(tmp_path, monkeypatch):
    monkeypatch.setenv("RUNNER_TEMP", str(tmp_path))
    monkeypatch.setenv("LAND_LISTINGS_MIRROR", "0")
    monkeypatch.setattr(guard, "LISTINGS", tmp_path / "listings.json")
    monkeypatch.setattr(guard, "DECKS", tmp_path / "decks.json")
    monkeypatch.setattr(guard.check_snowrecon_privacy, "main", lambda: None)
    store = shards.Store(tmp_path)
    row = dict(rb="src:snowrecon", name="Fixture", cf="Japan", lat=43, lon=141, r=75,
               u="https://example.org", a="test", desc="test", tp="land", code="JP-TEST")
    store.save([dict(row, snowrecon_id="A"), dict(cf="Japan", rb="other"),
                dict(row, snowrecon_id="B", deck="north44")])
    guard.save()
    guard.verify()
    return store


def test_restore_exact_rows(store, capsys):
    before = store.load()
    store.save(before[1:])
    with pytest.raises(ValueError):
        guard.verify()
    guard.restore()
    assert "::warning::" in capsys.readouterr().out
    assert list(map(shards.row_line, store.load())) == list(map(shards.row_line, before))
    guard.verify()


@pytest.mark.parametrize("change", [dict(snowrecon_id="B"), dict(snowrecon_id="C"),
                                   dict(rb="other"), dict(lat=91), dict(name=""),
                                   dict(owner="test"), dict(usd=1), dict(deck="honshu")])
def test_bad_row_preserves_other_refreshes(store, change):
    rows = store.load()
    original = shards.row_line(rows[0])
    rows[0].update(change)
    rows[1]["updated"] = True
    store.save(rows)
    with pytest.raises(ValueError):
        guard.verify()
    guard.restore()
    assert shards.row_line(store.load()[0]) == original
    assert store.load()[1]["updated"]


def test_privacy_failure_is_not_ignored(store, monkeypatch):
    def reject():
        raise ValueError("privacy check failed")

    monkeypatch.setattr(guard.check_snowrecon_privacy, "main", reject)
    with pytest.raises(ValueError, match="privacy check failed"):
        guard.verify()


def test_explicit_retirement(store):
    guard.DECKS.write_text('{"retire":["B"]}')
    store.save(store.load()[:-1])
    guard.verify()


def test_freshness(tmp_path, capsys):
    for path in set(PRODUCTS).union(*(paths for paths, _ in PRODUCTS.values())):
        (tmp_path / path).parent.mkdir(parents=True, exist_ok=True)
        copy = shutil.copytree if (ROOT / path).is_dir() else shutil.copy
        copy(ROOT / path, tmp_path / path)
    manifest = tmp_path / "docs/shards/manifest.json"
    shard = "docs/" + json.loads(manifest.read_bytes())["views"]["snowrecon"]["path"]
    shutil.copy(ROOT / shard, tmp_path / shard)
    assert not check(tmp_path)
    manifest.write_bytes(manifest.read_bytes() + b" ")
    assert not check(tmp_path)
    (tmp_path / shard).write_bytes(b"[]")
    assert check(tmp_path)
    assert "opportunity.py" in capsys.readouterr().out
    shutil.copy(ROOT / shard, tmp_path / shard)
    route = tmp_path / "docs/snowrecon_routes/RN-01.json"
    route.write_bytes(route.read_bytes() + b" ")
    assert check(tmp_path)
    assert "python scripts/snowrecon_tbar.py" in capsys.readouterr().out
    shutil.copy(ROOT / route.relative_to(tmp_path), route)
    forest = tmp_path / FOREST
    forest.write_bytes(forest.read_bytes() + b" ")
    assert check(tmp_path)
    output = capsys.readouterr().out
    assert FOREST in output and "python scripts/snowrecon_honshu.py" in output
    shutil.copy(ROOT / FOREST, forest)
    terminal = tmp_path / "docs/snowrecon_snowline.json"
    data = json.loads(terminal.read_bytes())
    data["_inputs"] = {}
    terminal.write_text(json.dumps(data))
    assert check(tmp_path)
    del data["_inputs"]
    terminal.write_text(json.dumps(data))
    # The opportunity grid consumes this public file byte for byte.
    assert check(tmp_path)
    messages = capsys.readouterr().out
    assert "::warning::" in messages and "opportunity.py" in messages


@pytest.fixture
def refresh(tmp_path, monkeypatch):
    monkeypatch.setenv("LAND_LISTINGS_MIRROR", "0")
    scripts = tmp_path / "scripts"
    scripts.mkdir()
    for module in ("shards", "snowrecon_merge", "snowrecon_guard", "snowrecon_shard",
                   "snowrecon_inputs", "snowrecon_permit_rules", "check_snowrecon_privacy"):
        shutil.copy(ROOT / f"scripts/{module}.py", scripts)
    data = tmp_path / "data"
    data.mkdir()
    plots = [dict(id=pid, name=pid, status="live", score=80, country="Japan",
                  region="Hokkaido", lat=43, lon=141) for pid in ("A", "B")]
    (data / "snowrecon_winners.json").write_text(json.dumps(dict(plots=plots)))
    forest = tmp_path / FOREST
    forest.write_text(json.dumps({p["id"]: dict(base_clear="unverified") for p in plots}))
    docs = tmp_path / "docs"
    docs.mkdir()
    shards.Store(docs).save([dict(cf="Japan", rb="other")])

    def run(module="merge", *args, ok=True):
        result = subprocess.run([sys.executable, "-S", scripts / f"snowrecon_{module}.py", *args],
                                text=True, capture_output=True, cwd=tmp_path)
        assert (result.returncode == 0) == ok, result.stderr
        return result.stderr

    run()
    forest.write_text(json.dumps({p["id"]: dict(base_clear=False, block_basis="hoan") for p in plots}))
    return run


def test_stale_forest_and_read_only_check(refresh, tmp_path):
    def snapshot():
        return {p.name: p.read_bytes() for p in (tmp_path / "docs/shards").glob("*.json")}

    stale = snapshot()
    for cmd in (("guard", "consistent"), ("guard", "consistent", "--repair"), ("merge", "--check")):
        error = refresh(*cmd, ok=False)
        for pid in ("A", "B"):
            assert f"{pid}: base_clear, block_basis, jp_bonus" in error
        assert snapshot() == stale
    refresh()
    repaired = snapshot()
    assert repaired != stale
    refresh("merge", "--check")
    refresh("guard", "consistent")
    assert snapshot() == repaired


def test_rebased_manifest_points_to_old_daily_shard(refresh, tmp_path):
    store = shards.Store(tmp_path / "docs")
    daily = store.load()
    daily[0]["updated"] = True
    daily[1]["rank_score"] = 75
    store.save(daily)
    old = {p: p.read_bytes() for p in store.dir.glob("*.json")}
    refresh()
    assert store.manifest()["shards"][0]["path"] != json.loads(
        old[store.manifest_path])["shards"][0]["path"]
    # Replay just the daily files over main, leaving main's forest input in place.
    for path, contents in old.items():
        path.write_bytes(contents)
    assert "block_basis" in refresh("guard", "consistent", ok=False)
    refresh()
    refresh("guard", "consistent")
    other, a, b = store.load()
    assert other["updated"] and a["rank_score"] == 75
    for row in (a, b):
        assert row["base_clear"] is False and row["block_basis"] == "hoan"


def test_planner_evidence_reports_ids_and_fields(refresh, tmp_path):
    refresh()
    data, docs = tmp_path / "data", tmp_path / "docs"
    snow = dict(region="test", floor_m=100, se_m=10, verdict="pass", base_basis="test")
    (data / "snowrecon_snowline.json").write_text(json.dumps(dict(plots={"A": snow})))
    (docs / "snowrecon_snowline.json").write_text('{"rows":{"A":{"floor_verdict":"fail"}}}')
    (data / "snowrecon_publicland.json").write_text('{"plots":{"B":null}}')
    (docs / "snowrecon_v2.json").write_text(
        '{"rows":[{"snowrecon_id":"B","track":"old","public_land":null}]}')
    view = docs / shards.Store(docs).manifest()["views"]["snowrecon"]["path"]
    view.unlink()
    error = refresh("guard", "consistent", "--repair", ok=False)
    assert not view.exists()
    assert "A:" in error and "floor_verdict" in error and "B: track" in error


def test_missing_source_tag_outside_japan_and_usa(store):
    rows = store.load()
    rows[0]["cf"] = "Canada"
    rows[0].pop("rb")
    store.save(rows)
    assert store.manifest()["views"]["snowrecon"]["rows"] == 1
    with pytest.raises(ValueError, match="missing the src:snowrecon rb tag"):
        guard.consistent()


def test_view_sources_follow_country_refresh(refresh, tmp_path):
    refresh()
    store = shards.Store(tmp_path / "docs")
    legacy = [e["path"] for e in store.manifest()["shards"]]
    old = store.manifest()["views"]["snowrecon"]
    rows = store.load()
    rows[0]["updated"] = True
    manifest = store.save(rows)
    current = manifest["views"]["snowrecon"]
    assert current == old
    refresh("guard", "consistent")
    manifest["views"]["snowrecon"]["sources"] = legacy
    store.manifest_path.write_text(json.dumps(manifest))
    refresh("guard", "consistent")
    refresh("guard", "consistent", "--repair")


def test_repair_only_view(refresh, tmp_path):
    store = shards.Store(tmp_path / "docs")
    stale = store.manifest()["views"]
    refresh()
    manifest = store.manifest()
    correct = manifest["views"]
    assert stale != correct
    manifest["views"] = stale
    store.manifest_path.write_text(json.dumps(manifest))
    assert "Stale SnowRecon listing view" in refresh("guard", "consistent", ok=False)
    refresh("guard", "consistent", "--repair")
    assert store.manifest()["views"] == correct
    path = store.docs / correct["snowrecon"]["path"]
    path.unlink()
    refresh("guard", "consistent", "--repair")
    refresh("guard", "consistent")
