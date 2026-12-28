import json
import sys
from pathlib import Path
from unittest.mock import patch

import pytest

with patch.object(sys, "path", [str(Path(__file__).resolve().parents[1]/"scripts"), *sys.path]):
    import snowrecon_preview_search as s


def test_isolated_objective():
    i = s.inputs
    original = (i.ROOT / i.POLICY).read_bytes()
    p = i.policy(preview=True)
    assert p["return_graded"] and p["regions"] == {"Kamikawa": "v2"}
    assert i.lift_pass(False, p) and not i.lift_pass(False, i.policy())
    for encode in (json.dumps, i.encode_policy, lambda obj: i.stamped(i.BATCH, {"plots": obj})):
        with pytest.raises((TypeError, ValueError)):
            encode(p)
    assert i.encode_policy(i.policy()) == original
    with pytest.raises(TypeError):
        p["regions"]["Tohoku"] = "v2"
    with pytest.raises(ValueError):
        i.ready({}, p)


def test_regate_every_subset():
    for subset in s.SUBSETS:
        r = dict(town=s.FURANO[0], fixed=True, natural="return_graded" not in subset,
                 fits="tbar_flag" not in subset, v1="Kamikawa" not in subset, v2=True,
                 graded=[s.inputs.RETURN_MIN]*2)
        assert s.needs(r) == list(subset)
        assert all(s.gates(r, keys) == (set(subset) <= set(keys)) for keys in s.SUBSETS)
        assert s.needs(dict(r, fixed=False)) is None
    assert s.needs(dict(r, graded=[s.inputs.RETURN_MIN, None])) is None
    assert s.needs(dict(r, town=s.AREAS["date-sobetsu"][0])) is None


def test_every_downhill_prefix(monkeypatch):
    # Synthetic metric rectangles. Both prefixes have enough area and relief.
    import shapely as sh
    b = s.b
    lots = [(sh.box(i*200, 0, (i+1)*200, 200), {}, True) for i in range(3)]
    empty = sh.STRtree([])
    monkeypatch.setattr(b, "read", lambda path: {"features": []})
    monkeypatch.setattr(b, "status", lambda *args: "none")
    monkeypatch.setattr(b.core, "to_metres", lambda shape, crs: shape)
    monkeypatch.setattr(b.core, "local_crs", lambda g: None)
    monkeypatch.setattr(b, "graph", lambda *a, **k: [(0, 1), (1, 2)])
    monkeypatch.setattr(b, "heights_for", lambda g: {0:(100,200), 1:(40,100), 2:(0,40)})
    def paths(**kw):
        return list(s.bst.assemblies(lots, (empty, empty, None, None, None, empty),
                                     empty, s.Counter(), name=s.FURANO[0], **kw))
    assert paths(outside=True) == [([0,1], [])]
    assert paths(preview=True) == [([0,1], []), ([0,1,2], [])]


def test_trim_grading_and_lift(monkeypatch):
    import shapely as sh
    name = s.FURANO[0]
    search = s.Search()
    calls = []
    def evaluate(town, base, upper, indices, pistes, stats, **options):
        calls.append((options["component"]["graded"], s.inputs.lift_pass(False, options["policy"])))
        stats["coverage"] = stats["road"] = stats["floor"] = stats["relief"] = 1
    monkeypatch.setattr(s.bst, "evaluate", evaluate)
    monkeypatch.setattr(s.c, "tiles", lambda g: set())
    for i in (1,2):
        assert search.trial(name, "component_trim", [(sh.box(0,0,i,i),{},True)], None, None)["gate"] == "return"
    assert calls == [(True,True)]*2
    assert not s.inputs.lift_pass(False, s.inputs.policy())


def test_occupied_lots_and_evidence():
    i = s.inputs
    held = s.claimed()
    batch = s.b.read(i.BATCH)["plots"]
    policy = i.cached_payload(i.POLICY_REPORT)
    for pid in policy["verified_ids"]+list(policy["plots"]):
        r = batch[pid]
        assert s.bst.parcel_keys(r["municipality"], i.parcel_refs(r)) <= held
    data = i.cached_payload(i.PREVIEW_SEARCH)
    s.validate(data)
    assert sum(t.get("run76",0) for t in data["towns"].values()) == 126
    assert len(data["scenarios"]) == 8
    assert not any(term in json.dumps(data, ensure_ascii=False).lower()
                   for term in ("owner", "氏名", "住所", "所有者", "登記名義"))
    data["towns"][s.FURANO[0]]["cells"] += 1
    with pytest.raises(ValueError):
        s.validate(data)


def test_no_dedup_on_municipality_alone(monkeypatch):
    import shapely as sh
    search = s.Search()
    name, place, number = sorted(search.used)[0]
    ref = dict(所在=place, 地番=number)
    assert s.bst.parcel_keys(name, [ref]) & search.used
    other = next(k for k in search.towns if not s.bst.parcel_keys(k, [ref]) & search.used)
    assert not s.bst.parcel_keys(other, [ref]) & search.used

    def passing(*args, **kw):
        args[5].update(s.bst.GATES)
        return dict(eligible=True)
    monkeypatch.setattr(s.bst, "evaluate", passing)
    monkeypatch.setattr(s.c, "tiles", lambda g: set())
    search.towns.setdefault(name, dict(trials=[]))
    with patch.object(s, "audit_site", side_effect=AssertionError("existing group")):
        assert search.trial(name, "bst", [(sh.box(0,0,1,1),ref,True)], None, None)["gate"] == "shared_lot"
    assert not search.sites


def test_preview_cannot_leak_into_batch_or_csv():
    i = s.inputs
    p = i.policy(preview=True)
    with pytest.raises(ValueError):
        i.ready({}, dict(p))
    with pytest.raises(TypeError):
        i.encode_policy(dict(p))
    assert s.b.handoff(s.b.read(i.BATCH)["plots"]) == (i.ROOT / "data/snowrecon_handoff_batch.csv").read_bytes().decode()


def test_shiribeshi_audit_uses_only_eligible_floor(monkeypatch):
    # Replay an audited Date base, bypassing the search's existing-lot exclusion.
    row = s.b.read(s.inputs.BATCH)["plots"]["HB-001"]
    name = row["municipality"]
    sha = row["chiban_source"].split()[-1]
    base = [(s.sh.geometry.shape(g), ref, sha)
            for g, ref in zip(row["parcel_geometries"], s.inputs.parcel_refs(row))]
    geom = s.sh.union_all([g for g, _, _ in base])
    outcome = dict(metrics=row, evidence={}, low=row["run"][-1], distance=row["road_m"],
                   cat={"feasible": row["cat"]}, lift=row["tbar"])
    report = s.inputs.load_audit()["HB-001"]
    monkeypatch.setattr(s.audit, "audit", lambda *args, **kwargs: report)
    monkeypatch.setattr(s.b.japan, "screen_towns", lambda query: dict.fromkeys(query, ((None, name), None)))
    monkeypatch.setattr(s.b.permits, "features", lambda *args: [(geom, None)])
    with patch.object(s.b, "floor", return_value=row["floor"]) as floor:
        site = s.audit_site(name, base, geom, outcome, "Shiribeshi")
    floor.assert_called_once_with(name, outcome["low"], region="Shiribeshi", version="v1")
    assert site["v1"] is site["v2"] is True
    assert site["needs"] == s.needs(site) == []
    assert s.needs(dict(site, fits=False)) == ["tbar_flag"]


def test_cat_budget_hold_is_retryable(monkeypatch):
    search = s.Search()
    name = s.FURANO[0]
    row = s.b.read(s.inputs.BATCH)["plots"]["HB-001"]
    base = [(s.sh.geometry.shape(row["parcel_geometries"][0]), {}, None)]
    monkeypatch.setattr(s.c, "tiles", lambda geom: set())

    def evaluate(town, lots, upper, indices, pistes, stats, **kwargs):
        stats.update(("coverage", "road", "floor", "relief", "return", "steep"))
        if search.budget.used == 1:
            stats["limit"] += 1

    monkeypatch.setattr(s.bst, "evaluate", evaluate)
    assert [search.trial(name, "bst", base, None, None)["gate"] for _ in range(3)] == [
        "limit", "cat", "repeat"]
