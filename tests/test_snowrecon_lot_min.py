import socket
import sys
from pathlib import Path
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import snowrecon_lot_min as m
import snowrecon_candidate_book as book
from check_snowrecon_lot_min import validate


def report():
    return m.inputs.cached_payload(m.inputs.LOT_MIN)


def test_offline():
    with m.offline(), pytest.raises(RuntimeError, match="offline"):
        socket.create_connection(("example.invalid", 443))


def test_no_fetch_for_missing_tile(tmp_path, monkeypatch):
    monkeypatch.setattr(m.growth, "native_path", lambda key: tmp_path / key)
    budget = m.CachedBudget({})
    with m.offline():
        assert not budget.reserve({(1, 2)})
    assert budget.missing == {"17/1/2"}
    assert not list(tmp_path.iterdir())


def test_reconcile():
    data = report()
    validate(data)
    assert len(data["rows"]) == 11
    assert all(len(row["trials"]) <= 60 for row in data["rows"])
    assert (m.ROOT / m.PACKET).read_text() == m.packet(data)


def test_no_extra_decision():
    data = report()
    site = next(r["site"] for r in data["rows"] if "site" in r)
    site["needs"].append("new decision")
    with pytest.raises(ValueError):
        validate(data)


def test_no_skipped_size():
    data = report()
    row = next(r for r in data["rows"] if len(r["sizes"]) >= 2)
    row["sizes"].pop(0)
    with pytest.raises(ValueError):
        validate(data)


def test_cap(monkeypatch):
    monkeypatch.setattr(m, "candidates", lambda *args: [(1, [(i,) for i in range(61)])])
    monkeypatch.setattr(m, "trial", lambda *args: ({"gate": "road"}, None))
    seed = m.seeds()[0]
    row = m.search(seed, list(range(62)), [None], None, None)
    assert row["status"] == "cap" and row["sizes"][0]["gates"] == {"road": 60}


def test_pitch_boundary():
    assert not m.label(9) and "not pitched" in m.label(10)
    sample = {"lane": "base", "needs": [book.MESH], "map": {"parcels": [{}] * 9}}
    assert book.lookup(sample)
    sample["map"]["parcels"].append({})
    assert not book.lookup(sample)


def test_evidence_unchanged():
    book.snapshot()
    current = m.inputs.cached_payload(m.inputs.CANDIDATE_BOOK)
    assert len(current["groups"]) == 18
    assert [(r["original"], r["count"]) for r in current["reductions"]] == [
        (6, 1), (4, 2), (8, 3), (4, 3), (17, 4), (12, 4), (7, 5)
    ]
    assert [r["lot_count"] for r in current["groups"]] == sorted(
        r["lot_count"] for r in current["groups"]
    )
    for s in current["groups"]:
        assert s["pitch"] == m.label(s["lot_count"])
        if s["pitch"]:
            assert not s["lookup_now"]
        if "reduced_from" in s:
            assert s["reduced_from"] > s["lot_count"] == len(s["primary_hashes"])


def test_shared_lots_replayed():
    data = report()
    row = next(r for r in data["rows"] if r.get("site", {}).get("shares_lots_with"))
    row["site"]["shares_lots_with"].clear()
    with pytest.raises(ValueError, match="shared lot"):
        validate(data)
