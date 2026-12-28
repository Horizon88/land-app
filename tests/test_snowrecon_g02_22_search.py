import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import snowrecon_inputs as inputs
import snowrecon_g02_22_search as search


def test_objective():
    obj = inputs.policy(preview=True, source="G02-22")
    assert obj["mesh_src"] == "G02-22"
    with pytest.raises(TypeError):
        inputs.encode_policy(obj)
    assert inputs.policy()["mesh_src"] == "G02-12"


def test_current_resume_only_skipped_snow():
    names = sum(search.GROUPS.values(), [])
    before = (inputs.ROOT / inputs.GRID).read_bytes()
    selected = search.grid.snow_queue(names)
    cells = inputs.cached_payload(inputs.FLOOR_CURRENCY)["cells"]
    expected = {k for r in json.loads(before)["cells"] if r["screen"] == "snow" and r["town"] in names
                for k in r["codes"] if cells[k][5] == "pass" or
                (cells[k][1] == "Kamikawa" and cells[k][8] == "pass")}
    assert expected == selected.keys() and expected
    assert (inputs.ROOT / inputs.GRID).read_bytes() == before


def test_floor_propagation_and_minimal_switches(monkeypatch):
    # Use a published complete outline and its measured snow point.
    row = search.b.read(inputs.BATCH)["plots"]["HB-001"]
    point, name = row["run"][-1], row["municipality"]
    sha = row["chiban_source"].split()[-1]
    base = [(search.sh.geometry.shape(g), ref, sha)
            for g, ref in zip(row["parcel_geometries"], inputs.parcel_refs(row))]
    geom = search.sh.union_all([g for g, _, _ in base])
    result = dict(metrics=row, evidence={}, low=point, distance=row["road_m"],
                  cat={"feasible": row["cat"]}, lift=row["tbar"])
    monkeypatch.setattr(search.preview.audit, "audit", lambda *args, **kwargs: inputs.load_audit()["HB-001"])
    monkeypatch.setattr(search.b.japan, "screen_towns", lambda query: dict.fromkeys(query, ((None, name), None)))
    monkeypatch.setattr(search.b.permits, "features", lambda *args: [(geom, None)])
    called = []
    def record(*args, **kwargs):
        called.append(kwargs)
        return "pass"
    monkeypatch.setattr(search.b, "floor", record)
    site = search.preview.audit_site(name, base, geom, result, "Shiribeshi", source=search.SOURCE)
    assert called == [dict(region="Shiribeshi", version="v1", source="G02-22")]
    assert site["needs"] == []
    assert search.preview.needs(dict(site, fits=False)) == ["tbar_flag"]
    assert search.preview.needs(dict(site, v1=False, v2=True)) is None
    assert search.preview.needs(dict(site, region="Kamikawa", v1=False, v2=True)) == ["Kamikawa"]


def test_packet_labels():
    import csv
    sites = inputs.snow_labels()
    sites.update({c["id"]:c["G02-22"] for c in inputs.cached_payload(inputs.CURRENT_CARDS)["cards"]
                  if c["lane"] == "conditional"})
    seen = set()
    for name in ("batch", "preview", "conditional"):
        path = inputs.ROOT / ("data/snowrecon_handoff_" + name + ".csv")
        for row in csv.DictReader(path.read_text().splitlines()):
            seen.add(row["id"])
            site = sites[row["id"]]
            if name == "batch" and site["verdict"] == "fail":
                assert row["check"] == "unverified (snow hold)"
            assert int(row["g02_22_cm"]) == site["cm"]
            assert row["g02_22_verdict"] == site["verdict"]
            assert row["hold"] == ("snow: fails 1991–2020 normals (G02-22)" if site["verdict"] == "fail" else "")
            assert row["snow_current_note"].endswith("/docs/snowrecon_handoff_note.md")
    assert seen == sites.keys()


def test_distance_then_relief_and_dedup():
    nodes = search.b.read(inputs.DECISION_PROOF)["lifts"]
    areas = dict(search.deck.lift_areas())
    km = search.deck.proximity(nodes["furano"]["point"], nodes, areas)
    assert km["furano"] == 0
    assert search.priority(km, 2, "a") < search.priority(km, 1, "b")
    assert search.priority(km, 1, "a") < search.priority({"furano":km["niseko"]}, 2, "b")
    used = search.Search({}).used
    for c in inputs.cached_payload(inputs.DECISIONS)["cards"]:
        assert search.bst.parcel_keys(c["municipality"], c["map"]["parcels"]) <= used


def test_group_budgets_and_controls():
    report = inputs.cached_payload(inputs.CURRENT_SEARCH)
    assert list(report["groups"]) == list(search.GROUPS)
    for g in report["groups"].values():
        assert g["slots"] <= search.c.LIMITS["components"]
        assert g["tiles"] <= search.c.LIMITS["tiles"]
    controls = report["groups"]["niseko-rusutsu"]["towns"]["赤井川村"]["trials"]
    held, short = [r for r in controls if r["stage"].startswith("akaigawa_")]
    assert held["gate"] == "ski_through_policy" and held["floor"] == "pass"
    assert inputs.natural_pass(held) and held["needs"] is None
    assert short["gate"] == "return" and not inputs.natural_pass(short)
    held["base_cm"] = None
    with pytest.raises(ValueError, match="trial label"):
        search.annotate(report, check=True)


def test_current_cards_and_admission():
    import snowrecon_current_cards as cards
    report = inputs.cached_payload(inputs.CURRENT_SEARCH)
    review = inputs.cached_payload(inputs.CURRENT_CARDS)["cards"]
    cards.validate(report, review)
    assert review and not set(inputs.cached_payload(inputs.BATCH)["plots"]).intersection(c["id"] for c in review)
    for site in report["sites"]:
        assert site["needs"] == ["mesh_src=G02-22", *search.preview.needs(site)]
        assert site["cat"] and site["audit"] in inputs.PASSING
        assert all(set(p) == {"所在", "地番"} for p in site["lots"])
    assert all(c["floor_src"] == "G02-22" and c["G02-22"]["verdict"] == "pass" for c in review)
    context = review[0]["neighbors"]
    digest = context["sha256"]
    context["sha256"] = ""
    with pytest.raises(ValueError, match="surrounding parcel"):
        cards.validate(report, review)
    context["sha256"] = digest
    review[0]["needs"] = []
    with pytest.raises(ValueError, match="card evidence"):
        cards.validate(report, review)


def test_registry_only_sites_never_enter_conditional_export():
    cards = inputs.cached_payload(inputs.CURRENT_CARDS)["cards"]
    assert not list(search.deck.current_rows([dict(c, lane="verify-doyu") for c in cards]))


def test_registry_parcels_still_have_closed_keys():
    from check_snowrecon_privacy import decision_refs
    card = inputs.cached_payload(inputs.CURRENT_CARDS)["cards"][0]
    card["lane"] = "verify-doyu"
    assert not decision_refs([], [card])
    card["map"]["parcels"][0]["unexpected"] = True
    with pytest.raises(ValueError, match="conditional parcel"):
        decision_refs([], [card])
