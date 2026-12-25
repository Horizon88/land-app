"""Use disposable shards, never the published checkout."""
import json
import shutil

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
        (tmp_path / path).parent.mkdir(exist_ok=True)
        copy = shutil.copytree if (ROOT / path).is_dir() else shutil.copy
        copy(ROOT / path, tmp_path / path)
    assert not check(tmp_path)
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
    assert check(tmp_path)  # v2 is now an input to the lift screen
    assert "::warning::" in capsys.readouterr().out
