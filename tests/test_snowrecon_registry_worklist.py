import csv, json, socket, sys
from pathlib import Path
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import snowrecon_registry_worklist as w
import check_snowrecon_registry_worklist as check


def data():
    return json.loads(w.REPORT.read_bytes())


def test_published():
    check.check()


def test_missing_row():
    d = data()
    d["ledger"]["data/snowrecon_candidate_book.csv"].popitem()
    with pytest.raises(ValueError):
        check.reconcile(d)


def test_dedup():
    d = data()
    with w.CSV.open() as f:
        keys = [r["fingerprint"] for r in csv.DictReader(f)]
    assert len(keys) == len(set(keys)) == len(d["lots"])
    assert any(len(l["sites"]) > 1 for l in d["lots"].values())
    assert all(
        any(k.startswith(prefix) for k in d["sites"])
        for prefix in ("R93-1a64", "R96-9943", "7b3ac94bf2e4")
    )
    assert any(
        l["number"] == "7511-13" and l["town"] == "美瑛町" for l in d["lots"].values()
    )


def test_large_exclusions():
    assert not w.exclusion(9)
    assert w.exclusion(10).startswith("10+")
    d = data()
    assert any(
        item["reason"] == w.exclusion(10)
        and item["source"].endswith("handoff_discretion.csv")
        for item in d["excluded"]
    )
    assert max(s["lot_count"] for s in d["sites"].values()) <= 9


@pytest.mark.parametrize(
    "field,value,code",
    [
        ("forest", "forest_review", "Q-HOAN"),
        ("forest", "sliver_review", "Q-HOAN"),
        ("hoan", 0.01, "Q-HOAN"),
        ("doyu", True, "Q-DOYU"),
        ("ski", True, "Q-SKI-LEASE"),
        ("national", True, "Q-KOKUYU-LEASE"),
        ("adjacent", True, "Q-SAME-OWNER"),
    ],
)
def test_questions(field, value, code):
    flags = dict(
        forest="compared", hoan=0, doyu=False, ski=False, national=False, adjacent=False
    )
    assert code not in w.question_codes(**flags)
    flags[field] = value
    assert code in w.question_codes(**flags)


def test_private_outside():
    for p in [w.ROOT, w.ROOT / "docs", w.ROOT / "data/../private"]:
        with pytest.raises(ValueError):
            w.private_path(p)


def test_offline():
    with w.offline(), pytest.raises(RuntimeError, match="offline"):
        socket.create_connection(("localhost", 80))


def test_getting_there():
    hb = json.loads((w.ROOT / w.inputs.HB035_TOMAMU).read_bytes())
    d = data()
    for b in hb["blocks"]:
        if b["id"] in d["sites"]:
            assert d["sites"][b["id"]]["travel"] == b["getting_there_km"]
            assert set(d["sites"][b["id"]]["travel"]) == set(w.CATEGORIES)


def test_order():
    d = data()
    assert list(d["lots"]) == sorted(
        d["lots"],
        key=lambda k: (
            d["lots"][k]["priority"],
            w.priority(d["sites"][d["lots"][k]["best"]]),
            k,
        ),
    )


def test_offline_replay():
    expected = data()
    expected.pop("_inputs")
    with w.offline():
        actual = w.assemble((w.ROOT / w.FOREST_FILE).read_bytes(), False)
    assert json.loads(json.dumps(actual)) == expected
    assert w.packet(actual) == w.CSV.read_text()


def test_amx_audit_replacements():
    d = data()
    rows = d["ledger"]["data/snowrecon_discretion_sweep_pending_moj.csv"]
    assert len(rows) == 3
    assert len({r["lots"][0] for r in rows.values()}) == 3
    assert all(len(r["lots"]) == 1 for r in rows.values())
    assert not any(s["source_unmerged"] for s in d["sources"].values())


def test_tomamu_projected_neighbours():
    hb = json.loads((w.ROOT / w.inputs.HB035_TOMAMU).read_bytes())
    base = data()["lots"][hb["lots"][0]["hash"]]
    for p in hb["lots"]:
        if p["ring"] == 1 and p["shared_m"] > 0:
            assert p["hash"] in base["adjacent"]
